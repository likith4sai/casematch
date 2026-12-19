"""Build a private corpus only from exact, explicitly reviewed minimized drafts.

Trusted inputs are independently pinned acquisition/extraction archives and
operator review records. This is not a de-identification model, medical
validation, a legal determination, an authentication system, or deployment.
No network access; no original narrative input or persistence.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
import re
import tempfile
from urllib.parse import urlsplit

from pipelines.acquisition import checkpoints as cp, live_checkpoints, live_state, state
from pipelines.extraction import clinical_sections as ext

VERSION = "0.5.0"
CHECKS = (
    "source_and_current_publication_status",
    "license_and_third_party_rights",
    "publication_consent_and_reuse_appropriate",
    "single_patient",
    "clinical_facts_supported_and_sufficient",
    "privacy_and_residual_identifiability_reviewed",
    "attribution_and_change_notice_complete",
    "exact_draft_reviewed",
)
EVIDENCE_KEYS = {"license", "publication_consent", "publication_status"}
ROW_KEYS = {
    "extractor_version", "pmcid", "source_url", "article_xml_sha256",
    "language", "license_uri", "license_screen_reason", "status", "reason",
    "patient_structure", "section_path", "section_rule", "paragraph_count",
    "paragraphs", "review_status", "release_approved",
}
PARA_KEYS = {"path", "text_sha256", "character_count"}
REPORT_KEYS = {
    "schema_version", "batch", "run_id", "acquisition_archive_sha256",
    "extractor_version", "extractor_sha256", "outcome", "reason",
    "retry_after_ms", "release_approved", "frozen_ids", "requested_ids",
    "expected_article_hashes", "raw_response_sha256", "started_ms",
    "finished_ms", "records",
}
ATTR_KEYS = {"title", "authors", "doi", "citation", "notices"}
DRAFT_KEYS = {
    "schema_version", "builder_version", "case_id", "pmcid", "source_url",
    "article_xml_sha256", "extractor_version", "extractor_sha256",
    "acquisition_sha256", "extraction_sha256", "license_uri", "attribution",
    "change_notice", "passages",
}
REVIEW_KEYS = {
    "schema_version", "case_id", "draft_sha256", "decision", "reviewer_id",
    "reviewed_on", "checks", "evidence",
}
LOCATOR = re.compile(r"body(?:/sec\[[1-9][0-9]*\])+/p\[[1-9][0-9]*\]")
DOI = re.compile(r"10\.[0-9]{4,9}/[-._;()/:%a-zA-Z0-9]+")
CONTACT = re.compile(
    r"(?i)https?://|www\.|[\w.+-]+@[\w.-]+\.[a-z]{2,}|"
    r"\b(?:mrn|medical record number|patient id)\s*[:#=]\s*\S+"
)
CHANGE_NOTICE = "CaseMatch privacy-minimized paraphrase of the cited published case; details may be omitted or generalized."
DISPOSITIONS = {"STRUCTURED_CANDIDATE", "MULTI_CASE_HOLD", "MANUAL_REVIEW_HOLD", "OUT_OF_SCOPE"}


class EligibilityError(ValueError):
    """Fixed reason code; exception does not contain case text."""


def _require(condition, code):
    if not condition:
        raise EligibilityError(code)


def _keys(value, fields, code):
    _require(isinstance(value, dict) and set(value) == fields, code)


def _hash(value):
    return state.digest(state.canonical(value))


def _text(value, limit, code):
    _require(isinstance(value, str) and 0 < len(value) <= limit, code)
    _require(value == " ".join(value.split()), code)
    _require(all(c.isprintable() for c in value), code)
    return value


def _url(value):
    _text(value, 1000, "invalid_evidence_url")
    try:
        parsed = urlsplit(value)
        _require(parsed.scheme == "https" and bool(parsed.hostname)
                 and parsed.username is None and parsed.password is None,
                 "invalid_evidence_url")
    except ValueError:
        raise EligibilityError("invalid_evidence_url") from None


def _validate_row(row, pmcid, digest):
    _keys(row, ROW_KEYS, "invalid_extraction_row")
    _require(row["pmcid"] == pmcid and row["article_xml_sha256"] == digest
             and state.is_hash(digest)
             and row["source_url"] == f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"
             and row["extractor_version"] == ext.VERSION,
             "extraction_source_mismatch")
    _require(row["review_status"] == "PENDING" and row["release_approved"] is False,
             "unexpected_extraction_approval")
    _require(isinstance(row["status"], str) and row["status"] in DISPOSITIONS,
             "invalid_extraction_status")
    paragraphs = row["paragraphs"]
    _require(isinstance(paragraphs, list) and type(row["paragraph_count"]) is int
             and row["paragraph_count"] == len(paragraphs), "invalid_paragraph_count")
    paths = []
    for p in paragraphs:
        _keys(p, PARA_KEYS, "invalid_paragraph_metadata")
        _require(isinstance(p["path"], str) and LOCATOR.fullmatch(p["path"])
                 and state.is_hash(p["text_sha256"])
                 and type(p["character_count"]) is int and p["character_count"] > 0,
                 "invalid_paragraph_metadata")
        paths.append(p["path"])
    _require(len(set(paths)) == len(paths), "duplicate_paragraph_path")
    if row["status"] == "STRUCTURED_CANDIDATE":
        _require(bool(paragraphs) and row["patient_structure"] == "SINGLE_CASE_UNVERIFIED"
                 and row["reason"] == "manual_review_required"
                 and isinstance(row["language"], str) and ext._english(row["language"])
                 and row["license_uri"] in ext.ALLOWED_LICENSES
                 and row["license_screen_reason"] is None,
                 "invalid_structured_candidate")
    else:
        _require(not paragraphs, "held_record_contains_paragraphs")


def load_review_cohort(acquisition_archive, first_archive, final_archive, *,
                       acquisition_sha256, acquisition_parent_sha256, run_id,
                       first_sha256, final_sha256):
    """Verify the completed F1D-3 two-batch pilot; return metadata only.

    Expected digests must be from independently recorded backups, not computed
    from the files being accepted. This loader is specific to the current
    two-batch protocol. Review/build below do not assume a ten-case count.
    """
    _require(state.is_hash(acquisition_parent_sha256), "acquisition_parent_required")
    first_bytes = cp.verified_payload(first_archive, first_sha256,
                                      {"report.json"})["report.json"]
    second = cp.verified_payload(final_archive, final_sha256,
                                 {"batch-01.json", "report.json"})
    _require(second["batch-01.json"] == first_bytes, "first_report_changed")
    reports = [cp.strict_json(first_bytes), cp.strict_json(second["report.json"])]
    _keys(reports[0], REPORT_KEYS, "invalid_first_report_fields")
    _keys(reports[1], REPORT_KEYS | {"parent_extraction_sha256"}, "invalid_second_report_fields")
    _require(reports[1].get("parent_extraction_sha256") == first_sha256,
             "extraction_parent_mismatch")
    with tempfile.TemporaryDirectory() as folder:
        db_path = Path(folder) / "verified.sqlite3"
        live_checkpoints.restore(acquisition_archive, db_path,
                                 expected_sha256=acquisition_sha256,
                                 expected_run_id=run_id,
                                 expected_parent_sha256=acquisition_parent_sha256)
        with state.database(db_path, readonly=True) as db:
            view = live_state.validate(db)
            summary = live_state.summary(view)
    ids = view["discovered"]
    _require(isinstance(ids, list) and len(ids) == 10 and len(set(ids)) == 10
             and set(view["articles"]) == set(ids)
             and summary["release_approved"] == 0 and not view["blocked"]
             and view["inflight"] is None, "incomplete_acquisition_cohort")
    hashes = {i: view["articles"][i]["article_xml_sha256"] for i in ids}
    extractor_hash = state.file_digest(Path(ext.__file__))
    rows = []
    previous_finish = None
    for n, report in enumerate(reports, 1):
        selected = ids[(n - 1)*5:n*5]
        _require(report.get("schema_version") == 1 and report.get("batch") == n
                 and report.get("outcome") == "SUCCESS" and report.get("reason") is None
                 and report.get("retry_after_ms") is None
                 and report.get("run_id") == run_id
                 and report.get("acquisition_archive_sha256") == acquisition_sha256
                 and report.get("extractor_version") == ext.VERSION
                 and report.get("extractor_sha256") == extractor_hash
                 and type(report.get("release_approved")) is int and report["release_approved"] == 0
                 and report.get("frozen_ids") == ids and report.get("requested_ids") == selected
                 and report.get("expected_article_hashes") == {i: hashes[i] for i in selected}
                 and state.is_hash(report.get("raw_response_sha256")),
                 "invalid_extraction_report")
        start, finish = report.get("started_ms"), report.get("finished_ms")
        _require(type(start) is int and type(finish) is int and 0 < start <= finish
                 and (previous_finish is None or start >= previous_finish + 1100),
                 "invalid_extraction_timing")
        previous_finish = finish
        group = report.get("records")
        _require(isinstance(group, list) and len(group) == len(selected),
                 "invalid_report_records")
        for record, pmcid in zip(group, selected):
            _validate_row(record, pmcid, hashes[pmcid])
            rows.append(record)
    return {
        "acquisition_sha256": acquisition_sha256,
        "extraction_sha256": final_sha256,
        "extractor_sha256": extractor_hash,
        "run_id": run_id,
        "records": rows,
    }


def _candidate(cohort, pmcid):
    """Only callers who have loaded trusted cohorts may use this offline API."""
    _require(isinstance(pmcid, str) and state.PMCID.fullmatch(pmcid), "invalid_pmcid")
    for key in ("acquisition_sha256", "extraction_sha256", "extractor_sha256"):
        _require(state.is_hash(cohort.get(key)), "unverified_cohort_digest")
    _require(cohort["extractor_sha256"] == state.file_digest(Path(ext.__file__)),
             "extractor_version_mismatch")
    matches = [r for r in cohort["records"] if r["pmcid"] == pmcid]
    _require(len(matches) == 1, "source_missing_or_duplicate")
    row = matches[0]
    _validate_row(row, pmcid, row["article_xml_sha256"])
    _require(row["status"] == "STRUCTURED_CANDIDATE", "source_not_candidate")
    return row


def _attribution(attribution):
    _keys(attribution, ATTR_KEYS, "invalid_attribution_fields")
    for key, limit in (("title", 600), ("citation", 2000), ("doi", 300)):
        _text(attribution[key], limit, "invalid_attribution_text")
    _require(bool(DOI.fullmatch(attribution["doi"])), "invalid_doi")
    authors = attribution["authors"]
    _require(isinstance(authors, list) and 0 < len(authors) <= 100,
             "invalid_authors")
    for author in authors:
        _text(author, 200, "invalid_author")
    notices = attribution["notices"]
    _require(isinstance(notices, list) and len(notices) <= 20, "invalid_notices")
    for notice in notices:
        _text(notice, 1000, "invalid_notice")
    return {k: list(v) if isinstance(v, list) else v for k, v in attribution.items()}


def make_draft(cohort, pmcid, attribution, segments):
    """Create exact reviewable JSON from OPERATOR-WRITTEN minimized passages.

    segments: [{"text": paraphrase, "source_paths": [trusted locator, ...]}, ...].
    Do not pass raw source paragraphs or patient-identifying text. There is
    deliberately no automatic consent, privacy or factual review.
    """
    row = _candidate(cohort, pmcid)
    attribution = _attribution(attribution)
    originals = {p["path"]: p for p in row["paragraphs"]}
    order = {p: i for i, p in enumerate(originals)}
    _require(isinstance(segments, list) and 0 < len(segments) <= 32,
             "invalid_segment_count")
    passages, used, texts = [], set(), set()
    last = -1
    for n, segment in enumerate(segments, 1):
        _keys(segment, {"text", "source_paths"}, "invalid_segment_fields")
        text = _text(segment["text"], 2000, "invalid_minimized_text")
        _require(not CONTACT.search(text), "obvious_identifier_signal")
        digest = state.digest(text.encode("utf-8"))
        _require(digest not in {p["text_sha256"] for p in originals.values()},
                 "verbatim_source_paragraph")
        _require(digest not in texts, "duplicate_passage_text")
        texts.add(digest)
        paths = segment["source_paths"]
        _require(isinstance(paths, list) and bool(paths)
                 and all(isinstance(p, str) and p in originals for p in paths),
                 "unknown_source_paragraph")
        for path in paths:
            _require(path not in used and order[path] > last, "duplicate_or_unordered_source_path")
            last = order[path]
            used.add(path)
        passages.append({
            "passage_id": f"{pmcid}:p{n:03d}",
            "text": text,
            "source_paragraphs": [
                {"path": p, "text_sha256": originals[p]["text_sha256"]}
                for p in paths
            ],
        })
    return {
        "schema_version": 1,
        "builder_version": VERSION,
        "case_id": pmcid,
        "pmcid": pmcid,
        "source_url": row["source_url"],
        "article_xml_sha256": row["article_xml_sha256"],
        "extractor_version": row["extractor_version"],
        "extractor_sha256": cohort["extractor_sha256"],
        "acquisition_sha256": cohort["acquisition_sha256"],
        "extraction_sha256": cohort["extraction_sha256"],
        "license_uri": row["license_uri"],
        "attribution": attribution,
        "change_notice": CHANGE_NOTICE,
        "passages": passages,
    }


def draft_sha256(draft):
    """Hash the complete canonical draft, not merely its prose."""
    return _hash(draft)


def review_template(draft):
    """Always PENDING, all checks false; never automatically approve."""
    return {
        "schema_version": 1,
        "case_id": draft["case_id"],
        "draft_sha256": draft_sha256(draft),
        "decision": "PENDING",
        "reviewer_id": "",
        "reviewed_on": "",
        "checks": {key: False for key in CHECKS},
        "evidence": {key: "" for key in sorted(EVIDENCE_KEYS)},
    }


def _validate_review(draft, review):
    _keys(review, REVIEW_KEYS, "invalid_review_fields")
    _require(type(review["schema_version"]) is int and review["schema_version"] == 1
             and review["case_id"] == draft["case_id"]
             and review["draft_sha256"] == draft_sha256(draft),
             "review_draft_mismatch")
    _require(review["decision"] == "APPROVED_FOR_CORPUS", "review_not_approved")
    _require(isinstance(review["reviewer_id"], str)
             and re.fullmatch(r"[A-Za-z0-9_-]{1,50}", review["reviewer_id"]),
             "invalid_reviewer_id")
    try:
        parsed = date.fromisoformat(review["reviewed_on"])
        _require(parsed.isoformat() == review["reviewed_on"], "invalid_review_date")
    except (ValueError, TypeError):
        raise EligibilityError("invalid_review_date") from None
    _keys(review["checks"], set(CHECKS), "invalid_review_checks")
    _require(all(v is True for v in review["checks"].values()), "review_check_not_passed")
    _keys(review["evidence"], EVIDENCE_KEYS, "invalid_review_evidence")
    for evidence in review["evidence"].values():
        _url(evidence)


def build_corpus(cohorts, drafts, reviews):
    """Require a distinct affirmative review for each exact draft; all or none.

    Returns deterministic private JSONL and manifest bytes; no writes.
    A verified cohort is trusted local input, not a public API argument.
    """
    _require(isinstance(cohorts, list) and bool(cohorts), "missing_cohort")
    _require(isinstance(drafts, list) and 0 < len(drafts) <= 1000
             and isinstance(reviews, list) and len(reviews) == len(drafts),
             "empty_or_unmatched_reviews")
    by_id = {}
    for cohort in cohorts:
        for row in cohort["records"]:
            pid = row["pmcid"]
            _require(pid not in by_id, "duplicate_cohort_pmcid")
            by_id[pid] = cohort
    approvals = {}
    for r in reviews:
        _keys(r, REVIEW_KEYS, "invalid_review_fields")
        pid = r["case_id"]
        _require(isinstance(pid, str) and pid not in approvals, "duplicate_review")
        approvals[pid] = r
    seen, seen_text, cases, audit = set(), set(), [], []
    for draft in drafts:
        _keys(draft, DRAFT_KEYS, "invalid_draft_fields")
        pid = draft["case_id"]
        _require(isinstance(pid, str) and pid not in seen and pid in by_id,
                 "duplicate_or_unknown_case")
        seen.add(pid)
        _require(isinstance(draft["passages"], list), "invalid_draft_passages")
        segments = []
        for passage in draft["passages"]:
            _keys(passage, {"passage_id", "text", "source_paragraphs"}, "invalid_passage")
            _require(isinstance(passage["source_paragraphs"], list), "invalid_passage_sources")
            for p in passage["source_paragraphs"]:
                _keys(p, {"path", "text_sha256"}, "invalid_passage_source")
            segments.append({"text": passage["text"],
                             "source_paths": [p["path"] for p in passage["source_paragraphs"]]})
        expected = make_draft(by_id[pid], pid, draft["attribution"], segments)
        _require(state.canonical(expected) == state.canonical(draft), "draft_provenance_mismatch")
        _require(pid in approvals, "missing_review")
        review = approvals[pid]
        _validate_review(draft, review)
        # Exact duplicate minimized case bodies are held, not silently removed.
        body_hash = _hash([p["text"] for p in expected["passages"]])
        _require(body_hash not in seen_text, "duplicate_case_text")
        seen_text.add(body_hash)
        cases.append({**expected, "review_status": "APPROVED_FOR_CORPUS"})
        audit.append({"case_id": pid, "draft_sha256": draft_sha256(draft),
                      "review_sha256": _hash(review), "reviewed_on": review["reviewed_on"]})
    _require(set(approvals) == seen, "unmatched_review")
    cases.sort(key=lambda c: int(c["pmcid"][3:]))
    audit.sort(key=lambda c: int(c["case_id"][3:]))
    data = b"".join(state.canonical(c) for c in cases)
    manifest = {
        "schema_version": 1,
        "builder_version": VERSION,
        "corpus_sha256": state.digest(data),
        "case_count": len(cases),
        "passage_count": sum(len(c["passages"]) for c in cases),
        "review_bindings": audit,
        "publication_authorized": False,
    }
    return {"cases.jsonl": data, "corpus.json": state.canonical(manifest)}


def export_private_corpus(target, cohorts, drafts, reviews):
    """All validation occurs before writing; verified atomic no-clobber ZIP."""
    target = Path(target)
    _require(not target.exists(), "corpus_target_exists")
    files = build_corpus(cohorts, drafts, reviews)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        pending = Path(folder) / "pending.zip"
        cp.write_archive(pending, files)
        digest = state.file_digest(pending)
        _require(cp.verified_payload(pending, digest, set(files)) == files,
                 "corpus_verification_failed")
        cp.publish_new(pending, target)
    return {"archive_sha256": digest, **cp.strict_json(files["corpus.json"])}
