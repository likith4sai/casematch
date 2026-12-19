"""Offline state, import, backup and restore tests. No network or patient data."""
import csv
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from pipelines.acquisition import checkpoints as cp, f1_pilot as pilot, pilot_import as pi, runner, state


class F1C(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "work.sqlite3"

    def demo(self,n=10):
        runner.init_demo(self.db,n)

    def status(self,path=None):
        with state.database(path or self.db,readonly=True) as db:
            state.validate(db)
            return state.summary(db)

    def rows(self,path=None):
        with state.database(path or self.db,readonly=True) as db:
            state.validate(db)
            return state.candidate_rows(db)

    def archive(self):
        path=self.root/"snapshot.zip"
        result=cp.checkpoint(self.db,path)
        return path,result

    def test_duplicate_and_invalid_ids(self):
        for ids in (["PMC1","PMC1"],["PMC0"],["PMC1/2"],[],["PMC"+str(i) for i in range(1,152)]):
            with self.subTest(ids=ids[:2]),self.assertRaises(state.StateError):
                state.cohort_ids(ids)

    def test_no_clobber_database(self):
        self.demo()
        old=state.file_digest(self.db)
        with self.assertRaises(FileExistsError):
            runner.init_demo(self.db)
        self.assertEqual(old,state.file_digest(self.db))

    def test_no_phantom_success(self):
        self.demo()
        stats=self.status()
        self.assertEqual(stats["acquisition_counts"]["PENDING"],10)
        self.assertEqual(stats["release_approved"],0)
        self.assertEqual(stats["attempt_count"],0)

    def test_checkpoint_restore_resume_matches_uninterrupted(self):
        self.demo()
        baseline=self.root/"baseline.sqlite3"
        runner.init_demo(baseline,10)
        runner.run_mock_batch(baseline,10)
        first=runner.run_mock_batch(self.db,5)
        self.assertEqual(first["attempted_this_batch"],["PMC"+str(i) for i in range(1,6)])
        archive,info=self.archive()
        restored=self.root/"restored.sqlite3"
        cp.restore(archive,restored,expected_sha256=info["archive_sha256"],expected_run_id=info["run_id"])
        self.assertEqual(self.rows(),self.rows(restored))
        second=runner.run_mock_batch(restored,10)
        self.assertEqual(second["attempted_this_batch"],["PMC"+str(i) for i in range(6,11)])
        self.assertEqual(second["attempt_count"],10)
        self.assertEqual(second["acquisition_counts"]["CANDIDATE"],10)
        def logical(path):
            return [{k:v for k,v in r.items() if k!="retrieved_utc"} for r in self.rows(path)]
        self.assertEqual(logical(baseline),logical(restored))
        self.assertEqual(runner.run_mock_batch(restored,10)["attempted_this_batch"],[])
        self.assertEqual(self.status()["acquisition_counts"]["CANDIDATE"],5)
        self.assertNotIn(b"SYNTHETIC_ONLY_TEST_NARRATIVE",restored.read_bytes())

    def test_reserved_attempt_survives_crash(self):
        self.demo(3)
        def crash(uid):
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            runner.run_mock_batch(self.db,3,fetch=crash)
        self.assertEqual(self.status()["reserved_attempts"],1)
        archive,info=self.archive()
        target=self.root/"restored.sqlite3"
        cp.restore(archive,target,expected_sha256=info["archive_sha256"])
        with self.assertRaisesRegex(state.StateError,"explicit_recovery"):
            runner.run_mock_batch(target,3)
        self.assertEqual(runner.recover_interrupted(target),1)
        result=runner.run_mock_batch(target,3)
        self.assertEqual(result["attempt_count"],4)
        self.assertEqual(result["acquisition_counts"]["CANDIDATE"],3)
        self.assertEqual(runner.recover_interrupted(target),0)

    def test_stale_completion_not_committed(self):
        self.demo(1)
        with state.database(self.db) as db:
            reservation=runner.reserve(db)
            screen=state.screen_data("PMC1",runner.demo_xml("PMC1"))
            runner.finish(db,reservation,screen=screen)
            with self.assertRaisesRegex(state.StateError,"stale"):
                runner.finish(db,reservation,screen=screen)
        self.assertEqual(self.status()["attempt_count"],1)

    def test_transaction_rollback(self):
        self.demo(1)
        with state.database(self.db) as db:
            reservation=runner.reserve(db)
            with patch.object(state,"validate",side_effect=state.StateError("test_rollback")):
                with self.assertRaisesRegex(state.StateError,"rollback"):
                    runner.finish(db,reservation,screen=state.screen_data("PMC1",runner.demo_xml("PMC1")))
        self.assertEqual(self.status()["reserved_attempts"],1)
        self.assertEqual(self.status()["acquisition_counts"]["PENDING"],1)

    def test_429_stops_then_resumes(self):
        self.demo(3)
        def transient(uid):
            raise pilot.AcquisitionError("http_429")
        r=runner.run_mock_batch(self.db,3,fetch=transient)
        self.assertEqual(r["attempted_this_batch"],["PMC1"])
        self.assertEqual(r["acquisition_counts"]["RETRYABLE_ERROR"],1)
        self.assertEqual(runner.run_mock_batch(self.db,3)["attempt_count"],4)

    def test_retry_budget_survives_restore(self):
        self.demo(3)
        def transient(uid):
            raise pilot.AcquisitionError("network_failure")
        runner.run_mock_batch(self.db,3,fetch=transient)
        runner.run_mock_batch(self.db,3,fetch=transient)
        archive,info=self.archive()
        target=self.root/"restored.sqlite3"
        cp.restore(archive,target,expected_sha256=info["archive_sha256"])
        result=runner.run_mock_batch(target,3,fetch=transient)
        self.assertEqual(result["attempt_count"],3)
        self.assertEqual(result["acquisition_counts"]["BLOCKED"],1)
        with self.assertRaisesRegex(state.StateError,"blocked"):
            runner.run_mock_batch(target,3)

    def test_403_blocks_entire_run(self):
        self.demo(3)
        def forbidden(uid):
            raise pilot.AcquisitionError("http_403")
        r=runner.run_mock_batch(self.db,3,fetch=forbidden)
        self.assertEqual(r["attempted_this_batch"],["PMC1"])
        self.assertEqual(r["acquisition_counts"]["BLOCKED"],1)
        with self.assertRaisesRegex(state.StateError,"blocked"):
            runner.run_mock_batch(self.db,3)

    def test_untrusted_error_not_persisted(self):
        self.demo(1)
        def secret(uid):
            raise pilot.AcquisitionError("SECRET_PAYLOAD_123")
        runner.run_mock_batch(self.db,1,fetch=secret)
        self.assertEqual(self.rows()[0]["reason"],"unclassified_fetch_error")
        self.assertNotIn(b"SECRET_PAYLOAD_123",self.db.read_bytes())

    def test_mismatched_xml_id_blocks(self):
        self.demo(3)
        stats=runner.run_mock_batch(self.db,3,fetch=lambda uid:runner.demo_xml("PMC999"))
        self.assertEqual(stats["acquisition_counts"]["BLOCKED"],1)
        self.assertEqual(stats["attempt_count"],1)

    def test_rejected_license_is_terminal(self):
        self.demo(1)
        r=runner.run_mock_batch(self.db,1,fetch=lambda uid:runner.demo_xml("PMC"+uid).replace(
                        b"/licenses/by/4.0/",b"/licenses/by-nc/4.0/"))
        self.assertEqual(r["acquisition_counts"]["SCREENED_OUT"],1)
        self.assertEqual(runner.run_mock_batch(self.db,1)["attempted_this_batch"],[])

    def test_corrupt_archive_digest(self):
        self.demo()
        archive,info=self.archive()
        raw=bytearray(archive.read_bytes());raw[len(raw)//2]^=1;archive.write_bytes(raw)
        target=self.root/"restore.sqlite3"
        with self.assertRaisesRegex(state.StateError,"archive_sha256"):
            cp.restore(archive,target,expected_sha256=info["archive_sha256"])
        self.assertFalse(target.exists())

    def test_zip_extra_duplicate_and_traversal(self):
        self.demo()
        original,info=self.archive()
        for name in ["payload/../outside","payload/summary.json","extra"]:
            with self.subTest(name=name):
                archive=self.root/"bad.zip"; archive.write_bytes(original.read_bytes())
                with zipfile.ZipFile(archive,"a") as z:
                    # duplicate test deliberately manufactures invalid ZIP
                    import warnings
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore",UserWarning)
                        z.writestr(name,b"unexpected")
                with self.assertRaisesRegex(state.StateError,"unexpected_zip"):
                    cp.restore(archive,self.root/"restored.sqlite3",expected_sha256=state.file_digest(archive))

    def test_payload_hash_mismatch_even_correct_outer_digest(self):
        self.demo()
        original,info=self.archive()
        bad=self.root/"bad.zip"
        with zipfile.ZipFile(original) as src,zipfile.ZipFile(bad,"w") as out:
            for name in src.namelist():
                data=src.read(name)
                out.writestr(name,data+b" " if name=="payload/summary.json" else data)
        with self.assertRaisesRegex(state.StateError,"payload_integrity"):
            cp.restore(bad,self.root/"restore.sqlite3",expected_sha256=state.file_digest(bad))

    def test_summary_tamper_even_rehashed_manifest(self):
        self.demo()
        archive,info=self.archive()
        payload=cp.verified_payload(archive,info["archive_sha256"],cp.FILES)
        summary=json.loads(payload["summary.json"]);summary["release_approved"]=10
        payload["summary.json"]=state.canonical(summary)
        bad=self.root/"tamper.zip";cp.write_archive(bad,payload)
        with self.assertRaisesRegex(state.StateError,"snapshot_metadata_mismatch"):
            cp.restore(bad,self.root/"restored.sqlite3",expected_sha256=state.file_digest(bad))

    def test_wrong_run_or_parent(self):
        self.demo()
        archive,info=self.archive()
        for kwargs in ({"expected_run_id":"0"*32},{"expected_parent_sha256":"0"*64}):
            with self.subTest(kwargs=kwargs),self.assertRaises(state.StateError):
                cp.restore(archive,self.root/"restored.sqlite3",expected_sha256=info["archive_sha256"],**kwargs)

    def test_config_mismatch(self):
        self.demo()
        archive,info=self.archive()
        with patch.object(state,"code_digest",return_value="0"*64):
            with self.assertRaisesRegex(state.StateError,"incompatible_code"):
                cp.restore(archive,self.root/"restored.sqlite3",expected_sha256=info["archive_sha256"])

    def test_restore_does_not_overwrite(self):
        self.demo()
        archive,info=self.archive()
        old=state.file_digest(self.db)
        with self.assertRaisesRegex(state.StateError,"restore_target_exists"):
            cp.restore(archive,self.db,expected_sha256=info["archive_sha256"])
        self.assertEqual(old,state.file_digest(self.db))
        with self.assertRaisesRegex(state.StateError,"checkpoint_exists"):
            cp.checkpoint(self.db,archive)
        self.assertEqual(info["archive_sha256"],state.file_digest(archive))

    def test_wrong_frozen_cohort(self):
        self.demo()
        with state.database(self.db) as db:
            db.execute("UPDATE candidate SET pmcid='PMC999' WHERE ordinal=0")
        with self.assertRaisesRegex(state.StateError,"cohort_digest"):
            self.status()

    def test_duplicate_json_key(self):
        with self.assertRaisesRegex(state.StateError,"duplicate_json_key"):
            cp.strict_json(b'{"key":1,"key":2}')

    def make_import(self):
        """Build synthetic pilot archive using same schema; no primary article text."""
        ids=["1","2","3","4","5"]
        search={"uid_list":ids,"requested_limit":5,"reported_hits":100,
                "query":pilot.QUERY,"pilot_version":"0.1.0",
                "source_sha256":state.file_digest(Path(pilot.__file__)),
                "search_response_sha256":"a"*64}
        raws=[pilot.inspect_article(i,runner.demo_xml("PMC"+i)) for i in ids]
        raws[-1]=pilot.inspect_article("5",runner.demo_xml("PMC5").replace(b"/licenses/by/4.0/",b"/licenses/by-nc/4.0/"))
        _,archive=pilot.snapshot(self.root,search,raws)
        ledger=self.root/"review.csv"
        rows=[]
        decisions=["PROVISIONAL_SOURCE_PASS","HOLD","HOLD","PENDING","EXCLUDED_BY_PILOT"]
        for raw,decision in zip(raws,decisions,strict=True):
            row={f:"" for f in pi.REVIEW_FIELDS}
            row.update(pmcid=raw["pmcid"],source_url=raw["source_url"],
                       automated_license_uri=raw.get("license_uri",""),screen_status=raw["status"],
                       screen_reason=raw["reason"],case_section_count=str(raw.get("case_section_count","")),
                       case_paragraph_count=str(raw.get("case_paragraph_count","")),review_decision=decision,
                       release_status="EXCLUDED_BY_PILOT" if decision=="EXCLUDED_BY_PILOT" else "NOT_APPROVED")
            if decision in ("HOLD","PROVISIONAL_SOURCE_PASS"):
                row.update(reviewed_date="2026-12-19",reviewer="AI-assisted source screen; human release review pending",
                           source_review_scope="ORIGINAL_PMC_HTML_AI_REVIEW_NOT_EXACT_XML_PAYLOAD")
            rows.append(row)
        with ledger.open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=pi.REVIEW_FIELDS);w.writeheader();w.writerows(rows)
        return archive,ledger,rows

    def test_import_preserves_review_status_no_live_run(self):
        archive,ledger,_=self.make_import()
        stats=pi.import_pilot(archive,ledger,self.db,archive_sha256=state.file_digest(archive),
                              ledger_sha256=state.file_digest(ledger))
        self.assertEqual(stats["acquisition_counts"]["CANDIDATE"],4)
        self.assertEqual(stats["review_counts"]["PROVISIONAL_SOURCE_PASS"],1)
        self.assertEqual(stats["review_counts"]["HOLD"],2)
        self.assertEqual(stats["release_approved"],0)
        with self.assertRaisesRegex(state.StateError,"live_acquisition_disabled"):
            runner.run_mock_batch(self.db,1)
        saved,info=self.archive()
        target=self.root/"restored.sqlite3"
        cp.restore(saved,target,expected_sha256=info["archive_sha256"])
        self.assertEqual(self.status(),self.status(target))
        self.assertEqual(self.rows(),self.rows(target))

    def test_import_wrong_ledger_digest(self):
        archive,ledger,_=self.make_import()
        with self.assertRaisesRegex(state.StateError,"review_ledger_sha256"):
            pi.import_pilot(archive,ledger,self.db,archive_sha256=state.file_digest(archive),ledger_sha256="0"*64)
        self.assertFalse(self.db.exists())

    def test_import_reject_approval_even_correct_digest(self):
        archive,ledger,rows=self.make_import()
        rows[0]["release_status"]="APPROVED"
        with ledger.open("w",newline="",encoding="utf-8") as f:
            writer=csv.DictWriter(f,fieldnames=pi.REVIEW_FIELDS);writer.writeheader();writer.writerows(rows)
        with self.assertRaisesRegex(state.StateError,"elevation"):
            pi.import_pilot(archive,ledger,self.db,archive_sha256=state.file_digest(archive),
                            ledger_sha256=state.file_digest(ledger))
        self.assertFalse(self.db.exists())


if __name__=="__main__":
    unittest.main()
