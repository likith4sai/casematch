"""Only synthetic prose, fake approvals and mocked acquisition in these tests."""
import copy
from pathlib import Path
import tempfile
import unittest

from pipelines.acquisition import checkpoints as cp, live_checkpoints, live_runner, live_state, state
from pipelines.corpus import eligibility as gate
from pipelines.extraction import clinical_sections as ext
from test_clinical_sections import article, batch, fingerprint, section
import test_f1c_2 as acquisition_fixtures


def make_cohort(ids=(101, 102), *, hold=False):
    raws = [article(i, body=section("Case report", "<p>Artificial source A.</p><p>Artificial source B.</p>"),
                    title="Synthetic case series" if hold else "Synthetic case report") for i in ids]
    hashes = {f"PMC{i}": fingerprint(raw) for i, raw in zip(ids, raws)}
    return {
        "run_id": "synthetic-only",
        "acquisition_sha256": "a"*64,
        "extraction_sha256": "b"*64,
        "extractor_sha256": state.file_digest(Path(ext.__file__)),
        "records": [r.metadata() for r in ext.extract_batch(batch(*raws), hashes)],
    }


ATTR = {
    "title": "Synthetic publication",
    "authors": ["Fixture Author"],
    "doi": "10.1234/synthetic-fixture",
    "citation": "Fixture Author. Synthetic publication. Fixture journal.",
    "notices": ["Synthetic rights notice"],
}


def draft_for(cohort, index=0, text=None):
    row = cohort["records"][index]
    return gate.make_draft(
        cohort, row["pmcid"], ATTR,
        [{"text": text or f"Invented minimized fixture {index}.",
          "source_paths": [row["paragraphs"][0]["path"]]}])


def fake_review(draft):
    # Only test fixtures: never use this for an actual article.
    review = gate.review_template(draft)
    review.update(decision="APPROVED_FOR_CORPUS", reviewer_id="fixture",
                  reviewed_on="2026-12-19")
    review["checks"] = {key: True for key in gate.CHECKS}
    review["evidence"] = {key: "https://example.org/synthetic" for key in gate.EVIDENCE_KEYS}
    return review


class DraftTests(unittest.TestCase):
    def setUp(self):
        self.cohort = make_cohort()
        self.row = self.cohort["records"][0]
        self.path = self.row["paragraphs"][0]["path"]

    def draft(self, segments, attr=ATTR):
        return gate.make_draft(self.cohort, self.row["pmcid"], attr, segments)

    def test_review_template_never_approves(self):
        d = draft_for(self.cohort)
        r = gate.review_template(d)
        self.assertEqual(r["decision"], "PENDING")
        self.assertTrue(all(v is False for v in r["checks"].values()))
        self.assertEqual(r["draft_sha256"], gate.draft_sha256(d))
        self.assertNotIn("APPROVED_FOR_CORPUS", str(r))

    def test_hold_cannot_be_drafted(self):
        c = make_cohort((101,), hold=True)
        self.assertNotEqual(c["records"][0]["status"], "STRUCTURED_CANDIDATE")
        with self.assertRaisesRegex(gate.EligibilityError, "source_not_candidate"):
            gate.make_draft(c, "PMC101", ATTR, [])

    def test_unsupported_license(self):
        self.row["license_uri"] = "https://creativecommons.org/licenses/by-nc/4.0/"
        with self.assertRaisesRegex(gate.EligibilityError, "invalid_structured_candidate"):
            draft_for(self.cohort)

    def test_non_english_candidate(self):
        self.row["language"] = "zh"
        with self.assertRaisesRegex(gate.EligibilityError, "invalid_structured_candidate"):
            draft_for(self.cohort)

    def test_review_signal_cannot_be_upgraded(self):
        self.row["release_approved"] = True
        with self.assertRaisesRegex(gate.EligibilityError, "unexpected_extraction_approval"):
            draft_for(self.cohort)

    def test_wrong_extractor_fingerprint(self):
        self.cohort["extractor_sha256"] = "0"*64
        with self.assertRaisesRegex(gate.EligibilityError, "extractor_version_mismatch"):
            draft_for(self.cohort)

    def test_public_attribution_fields_required(self):
        for bad in (dict(ATTR, doi="not a DOI"), dict(ATTR, authors=[]), dict(ATTR, title="")):
            with self.subTest(bad=bad), self.assertRaises(gate.EligibilityError):
                self.draft([{"text": "Invented summary.", "source_paths": [self.path]}], bad)

    def test_unsupported_paragraph_locator(self):
        with self.assertRaisesRegex(gate.EligibilityError, "unknown_source_paragraph"):
            self.draft([{"text": "Invented summary.", "source_paths": ["body/sec[99]/p[1]"]}])

    def test_duplicate_or_unordered_paragraph(self):
        path2 = self.row["paragraphs"][1]["path"]
        for paths in ([self.path, self.path], [path2, self.path]):
            with self.subTest(paths=paths), self.assertRaisesRegex(gate.EligibilityError, "duplicate_or_unordered_source_path"):
                self.draft([{"text": "Invented summary.", "source_paths": paths}])

    def test_verbatim_original_rejected(self):
        with self.assertRaisesRegex(gate.EligibilityError, "verbatim_source_paragraph"):
            self.draft([{"text": "Artificial source A.", "source_paths": [self.path]}])

    def test_obvious_contact_signals_rejected(self):
        for text in ("Email fixture@example.org", "https://example.org", "MRN: X123"):
            with self.subTest(text=text), self.assertRaisesRegex(gate.EligibilityError, "obvious_identifier_signal"):
                self.draft([{"text": text, "source_paths": [self.path]}])

    def test_no_truncation_empty_and_bounds(self):
        for text in ("", "x"*2001, " trailing ", "line\nbreak"):
            with self.subTest(size=len(text)), self.assertRaisesRegex(gate.EligibilityError, "invalid_minimized_text"):
                self.draft([{"text": text, "source_paths": [self.path]}])

    def test_duplicate_passage_text(self):
        path2 = self.row["paragraphs"][1]["path"]
        with self.assertRaisesRegex(gate.EligibilityError, "duplicate_passage_text"):
            self.draft([{"text": "Same fixture.", "source_paths": [p]} for p in (self.path, path2)])

    def test_valid_privacy_minimized_provenance(self):
        draft = draft_for(self.cohort)
        self.assertEqual(draft["passages"][0]["source_paragraphs"], [
            {"path": self.path, "text_sha256": self.row["paragraphs"][0]["text_sha256"]}])
        self.assertIn("paraphrase", draft["change_notice"])
        self.assertEqual(draft["license_uri"], self.row["license_uri"])
        self.assertNotIn("Artificial source A.", str(draft))


class CorpusTests(unittest.TestCase):
    def setUp(self):
        self.cohort = make_cohort()
        self.draft = draft_for(self.cohort)
        self.review = fake_review(self.draft)

    def build(self, draft=None, review=None):
        return gate.build_corpus([self.cohort], [self.draft if draft is None else draft],
                                 [self.review if review is None else review])

    def test_pending_and_incomplete_checks(self):
        for r in (gate.review_template(self.draft), dict(self.review, checks={}),
                  dict(self.review, checks={**self.review["checks"], gate.CHECKS[0]: False}),
                  dict(self.review, checks={**self.review["checks"], gate.CHECKS[0]: 1})):
            with self.subTest(r=r), self.assertRaises(gate.EligibilityError):
                self.build(review=r)

    def test_edited_text_requires_review_again(self):
        d = copy.deepcopy(self.draft)
        d["passages"][0]["text"] = "Edited synthetic summary."
        with self.assertRaisesRegex(gate.EligibilityError, "review_draft_mismatch"):
            self.build(draft=d)

    def test_edited_attribution_requires_review_again(self):
        d = copy.deepcopy(self.draft)
        d["attribution"]["title"] = "Modified synthetic title"
        with self.assertRaisesRegex(gate.EligibilityError, "review_draft_mismatch"):
            self.build(draft=d)

    def test_forged_provenance_even_rehashed_review(self):
        d = copy.deepcopy(self.draft)
        d["passages"][0]["source_paragraphs"][0]["text_sha256"] = "0"*64
        with self.assertRaisesRegex(gate.EligibilityError, "draft_provenance_mismatch"):
            self.build(draft=d, review=fake_review(d))

    def test_unknown_extra_draft_field(self):
        with self.assertRaisesRegex(gate.EligibilityError, "invalid_draft_fields"):
            self.build(draft=dict(self.draft, raw_xml="fake"))

    def test_evidence_and_reviewer_required(self):
        for r in (dict(self.review, evidence={}), dict(self.review, evidence={k:"http://example.org" for k in gate.EVIDENCE_KEYS}),
                  dict(self.review, reviewer_id=""), dict(self.review, reviewer_id="person@example.org"),
                  dict(self.review, reviewed_on="not-a-date")):
            with self.subTest(r=r), self.assertRaises(gate.EligibilityError):
                self.build(review=r)

    def test_no_empty_corpus_or_unmatched_review(self):
        for drafts, reviews in (([], []), ([self.draft], []),
                                ([self.draft], [fake_review(draft_for(self.cohort, 1))])):
            with self.subTest(drafts=len(drafts), reviews=len(reviews)), self.assertRaises(gate.EligibilityError):
                gate.build_corpus([self.cohort], drafts, reviews)

    def test_duplicate_cohort_ids(self):
        with self.assertRaisesRegex(gate.EligibilityError, "duplicate_cohort_pmcid"):
            gate.build_corpus([self.cohort, self.cohort], [self.draft], [self.review])

    def test_duplicate_review_or_case(self):
        with self.assertRaisesRegex(gate.EligibilityError, "duplicate_review"):
            gate.build_corpus([self.cohort], [self.draft, self.draft], [self.review, self.review])
        other = fake_review(draft_for(self.cohort, 1))
        with self.assertRaisesRegex(gate.EligibilityError, "duplicate_or_unknown_case"):
            gate.build_corpus([self.cohort], [self.draft, self.draft], [self.review, other])

    def test_duplicate_body_across_cases(self):
        other = draft_for(self.cohort, 1, self.draft["passages"][0]["text"])
        with self.assertRaisesRegex(gate.EligibilityError, "duplicate_case_text"):
            gate.build_corpus([self.cohort], [self.draft, other], [self.review, fake_review(other)])

    def test_deterministic_manifest_and_private_review_metadata(self):
        other = draft_for(self.cohort, 1)
        r2 = fake_review(other)
        files = gate.build_corpus([self.cohort], [other, self.draft], [self.review, r2])
        self.assertEqual(files, gate.build_corpus([self.cohort], [self.draft, other], [r2, self.review]))
        manifest = cp.strict_json(files["corpus.json"])
        self.assertEqual(manifest["case_count"], 2)
        self.assertEqual(manifest["passage_count"], 2)
        self.assertEqual(manifest["corpus_sha256"], state.digest(files["cases.jsonl"]))
        self.assertFalse(manifest["publication_authorized"])
        self.assertNotIn(b"reviewer_id", files["corpus.json"])
        self.assertNotIn(b"https://example.org/synthetic", files["cases.jsonl"])
        self.assertNotIn(b"Artificial source", files["cases.jsonl"])

    def test_atomic_export_and_restore(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"private.zip"
            result = gate.export_private_corpus(path, [self.cohort], [self.draft], [self.review])
            self.assertEqual(cp.verified_payload(path, result["archive_sha256"], {"cases.jsonl", "corpus.json"}), self.build())
            with self.assertRaisesRegex(gate.EligibilityError, "corpus_target_exists"):
                gate.export_private_corpus(path, [self.cohort], [self.draft], [self.review])
            self.assertEqual(state.file_digest(path), result["archive_sha256"])

    def test_failed_export_does_not_create_target(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/"missing"/"private.zip"
            with self.assertRaises(gate.EligibilityError):
                gate.export_private_corpus(target, [self.cohort], [self.draft],
                                           [gate.review_template(self.draft)])
            self.assertFalse(target.parent.exists())


class CohortTests(unittest.TestCase):
    """Actual checkpoint machinery exercised with artificial XML only."""
    @classmethod
    def setUpClass(cls):
        fixture = acquisition_fixtures.LedgerTests()
        fixture.setUp()
        cls.addClassCleanup(fixture.doCleanups)
        root = fixture.root
        cls.root = root
        db = root/"ten.sqlite3"
        seed = fixture.seed
        seed_cfg = cp.strict_json(cp.verified_payload(seed, fixture.seed_info["archive_sha256"],
                                                      cp.FILES)["config.json"])
        live_state.initialize(db, seed, fixture.seed_info["archive_sha256"], seed_cfg["run_id"], count=10)
        ids = ["PMC"+str(i) for i in range(3,13)]
        class Adapter:
            def search(self,*args): return acquisition_fixtures.search_response(ids)
            def fetch(self, selected): return batch(*(article(int(i[3:])) for i in selected))
        adapter, clock = Adapter(), acquisition_fixtures.Clock()
        for kind in ("SEARCH","FETCH","FETCH"):
            live_runner.run_once(db, kind, adapter, clock=clock)
            clock.advance()
        cls.acquisition = root/"acq.zip"
        cls.parent = "9"*64
        info = live_checkpoints.checkpoint(db, cls.acquisition, parent_sha256=cls.parent)
        cls.acq_hash, cls.run_id = info["archive_sha256"], info["run_id"]
        with state.database(db, readonly=True) as conn:
            view = live_state.validate(conn)
        reports = []
        for n in (1,2):
            selected = ids[(n-1)*5:n*5]
            raw = adapter.fetch(selected)
            hashes = {i:view["articles"][i]["article_xml_sha256"] for i in selected}
            reports.append({
                "schema_version":1, "batch":n, "run_id":cls.run_id,
                "acquisition_archive_sha256":cls.acq_hash, "extractor_version":ext.VERSION,
                "extractor_sha256":state.file_digest(Path(ext.__file__)),
                "outcome":"SUCCESS","reason":None,"retry_after_ms":None,"release_approved":0,
                "frozen_ids":ids,"requested_ids":selected,"expected_article_hashes":hashes,
                "raw_response_sha256":state.digest(raw),"started_ms":10000+n*5000,
                "finished_ms":11000+n*5000,
                "records":[r.metadata() for r in ext.extract_batch(raw,hashes)]
            })
        cls.first = root/"first.zip"
        cls.first_bytes = state.canonical(reports[0])
        cp.write_archive(cls.first, {"report.json":cls.first_bytes})
        cls.first_hash = state.file_digest(cls.first)
        reports[1]["parent_extraction_sha256"] = cls.first_hash
        cls.second_report = reports[1]
        cls.final = root/"final.zip"
        cp.write_archive(cls.final, {"batch-01.json":cls.first_bytes,"report.json":state.canonical(reports[1])})
        cls.final_hash = state.file_digest(cls.final)

    def load(self, final=None, final_hash=None):
        return gate.load_review_cohort(self.acquisition,self.first,final or self.final,
                                       acquisition_sha256=self.acq_hash,
                                       acquisition_parent_sha256=self.parent,run_id=self.run_id,
                                       first_sha256=self.first_hash,
                                       final_sha256=final_hash or self.final_hash)

    def test_valid_chain(self):
        result = self.load()
        self.assertEqual(len(result["records"]),10)
        self.assertEqual([r["pmcid"] for r in result["records"]],["PMC"+str(i) for i in range(3,13)])
        self.assertEqual(result["extraction_sha256"],self.final_hash)

    def test_wrong_expected_digest(self):
        with self.assertRaises(state.StateError):
            self.load(final_hash="0"*64)

    def test_changed_first_report(self):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t)/"bad.zip"
            cp.write_archive(path,{"batch-01.json":self.first_bytes+b" ","report.json":state.canonical(self.second_report)})
            with self.assertRaisesRegex(gate.EligibilityError,"first_report_changed"):
                self.load(path,state.file_digest(path))

    def test_wrong_parent_or_fingerprint_or_order(self):
        for key,value in (("parent_extraction_sha256","0"*64),
                          ("extractor_sha256","0"*64),
                          ("requested_ids",list(reversed(self.second_report["requested_ids"]))),
                          ("outcome","FAILED")):
            with self.subTest(key=key), tempfile.TemporaryDirectory() as t:
                path=Path(t)/"bad.zip"
                cp.write_archive(path,{"batch-01.json":self.first_bytes,
                    "report.json":state.canonical({**self.second_report,key:value})})
                with self.assertRaises(gate.EligibilityError):
                    self.load(path,state.file_digest(path))
