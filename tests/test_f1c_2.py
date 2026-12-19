"""F1C-2 synthetic/mocked tests. No requests to NCBI or clinical narrative."""
from datetime import datetime, timezone
from email.utils import format_datetime
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
import zipfile
import xml.etree.ElementTree as ET

from pipelines.acquisition import (
    state, checkpoints as old_cp, runner as old_runner, f1_pilot as pilot,
    live_client as client, live_state as live, live_runner as runner, live_checkpoints as cp,
    live_cli,
)


def search_response(ids, count=None, **extra):
    return json.dumps({"esearchresult":{"count":str(len(ids) if count is None else count),
        "idlist":[i[3:] for i in ids], "querytranslation":"synthetic test query", **extra}}).encode()


def batch_xml(ids):
    return b"<pmc-articleset>"+b"".join(old_runner.demo_xml(i) for i in ids)+b"</pmc-articleset>"


class Clock:
    def __init__(self):
        self.now=1_800_000_000_000
    def __call__(self):
        return self.now
    def advance(self,n=client.MIN_INTERVAL_MS):
        self.now+=n


class MockAdapter:
    def __init__(self,ids):
        self.ids=ids
        self.calls=[]
    def search(self,query,retmax):
        self.calls.append(("SEARCH",query,retmax))
        return search_response(self.ids)
    def fetch(self,ids):
        self.calls.append(("FETCH",ids))
        return batch_xml(list(reversed(ids)))


class ParserTests(unittest.TestCase):
    def test_search_deduplicates_history_frozen_order(self):
        r=client.parse_search(search_response(["PMC1","PMC5","PMC3","PMC4"]),5,["PMC1"],2)
        self.assertEqual(r["selected_ids"],["PMC5","PMC3"])
        self.assertEqual(r["returned_ids"],["PMC1","PMC5","PMC3","PMC4"])
        self.assertIsNotNone(r["translation_sha256"])

    def test_search_rejects_invalid(self):
        for raw in (b"not json", search_response(["PMC1","PMC1"]),
                    search_response(["PMC0"]), search_response(["PMC1"],count=0),
                    search_response(["PMC1","PMC2","PMC3"]),
                    b'{"esearchresult":{"count":"3","idlist":["1"],"idlist":["2"]}}'):
            with self.subTest(raw=raw),self.assertRaises(client.RequestFailure):
                client.parse_search(raw,2,[],2)

    def test_search_warning_and_no_new(self):
        for raw,reason in (
            (search_response(["PMC2"],warninglist={"phrasesignored":["stub"]}),"search_warning_or_error"),
            (search_response(["PMC1"]),"no_new_candidates")):
            with self.assertRaisesRegex(client.RequestFailure,reason):
                client.parse_search(raw,2,["PMC1"],1)

    def test_batch_order_and_distinct_hashes(self):
        ids=["PMC5","PMC7"]
        raw=batch_xml(list(reversed(ids)))
        result=client.parse_batch(raw,ids)
        self.assertEqual(result["response_sha256"],state.digest(raw))
        self.assertEqual([r["pmcid"] for r in result["articles"]],ids)
        self.assertEqual([r["status"] for r in result["articles"]],["CANDIDATE"]*2)
        self.assertNotEqual(result["response_sha256"],result["articles"][0]["article_xml_sha256"])
        self.assertEqual(result["articles"][0]["article_xml_sha256"],
                         client.parse_batch(old_runner.demo_xml("PMC5"),["PMC5"])["articles"][0]["article_xml_sha256"])
        self.assertNotIn("SYNTHETIC_ONLY_TEST_NARRATIVE",json.dumps(result))

    def test_missing_duplicate_extra_wrong_and_unknown_member(self):
        for raw in (batch_xml(["PMC5"]),batch_xml(["PMC5","PMC5"]),batch_xml(["PMC5","PMC8"]),
                    batch_xml(["PMC5","PMC7","PMC8"]),
                    b"<pmc-articleset>"+old_runner.demo_xml("PMC5")+b"<error>bad</error></pmc-articleset>"):
            with self.subTest(raw=raw[:30]),self.assertRaises(client.RequestFailure):
                client.parse_batch(raw,["PMC5","PMC7"])

    def test_malformed_entity_oversize(self):
        for raw in (b"<article>",b'<!DOCTYPE article [<!ENTITY e "x">]><article>&e;</article>',
                    b"x"*(client.MAX_BYTES+1)):
            with self.assertRaises(client.RequestFailure):
                client.parse_batch(raw,["PMC5"])

    def test_license_and_correction_screening(self):
        first=old_runner.demo_xml("PMC5").replace(b"/licenses/by/4.0/",b"/licenses/by-nc/4.0/")
        second=old_runner.demo_xml("PMC7").replace(b"</article-meta>",
            b'<related-article related-article-type="corrected-article"/></article-meta>')
        result=client.parse_batch(b"<pmc-articleset>"+first+second+b"</pmc-articleset>",["PMC5","PMC7"])
        self.assertEqual([r["status"] for r in result["articles"]],["SCREENED_OUT"]*2)
        self.assertEqual(result["articles"][1]["reason"],"publication_notice_signal")


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.opener=Mock()
        self.adapter=client.LiveClient("person@example.org",opener=self.opener)

    def test_one_fetch_https_comma_ids(self):
        response=io.BytesIO(b"<article/>")
        response.headers={}
        response.status=200
        self.opener.open.return_value=response
        self.assertEqual(self.adapter.fetch(["PMC7","PMC9"]),b"<article/>")
        self.opener.open.assert_called_once()
        req=self.opener.open.call_args.args[0]
        parsed=urlsplit(req.full_url)
        self.assertEqual((parsed.scheme,parsed.netloc),("https","eutils.ncbi.nlm.nih.gov"))
        self.assertEqual(parse_qs(parsed.query)["id"],["7,9"])

    def test_429_retry_after_no_hidden_retries(self):
        self.opener.open.side_effect=HTTPError("https://example.org",429,"secret",{"Retry-After":"120"},io.BytesIO())
        with self.assertRaises(client.RequestFailure) as cm:
            self.adapter.fetch(["PMC7"])
        self.assertEqual(cm.exception.code,"http_429")
        self.assertEqual(cm.exception.retry_ms,120000)
        self.opener.open.assert_called_once()

    def test_403_terminal(self):
        self.opener.open.side_effect=HTTPError("https://example.org",403,"secret",{},io.BytesIO())
        with self.assertRaisesRegex(client.RequestFailure,"http_403"):
            self.adapter.fetch(["PMC7"])
        self.opener.open.assert_called_once()

    def test_http_date_and_bad_retry_after(self):
        stamp=1_800_000_000_000
        header=format_datetime(datetime.fromtimestamp(stamp/1000+180,timezone.utc),usegmt=True)
        self.assertEqual(client.retry_delay(header,stamp),180000)
        self.assertEqual(client.retry_delay("0",stamp),client.DEFAULT_RETRY_MS)
        for value in ("garbage","-3","9999999999"):
            with self.assertRaisesRegex(client.RequestFailure,"retry_after_invalid"):
                client.retry_delay(value,stamp)

    def test_content_encoding_and_bound(self):
        for content,headers,reason in ((b"hello",{"Content-Encoding":"gzip"},"unexpected_content_encoding"),
                                       (b"x"*(client.MAX_BYTES+1),{},"response_too_large")):
            response=io.BytesIO(content); response.headers=headers; response.status=200
            self.opener.open.return_value=response
            with self.assertRaisesRegex(client.RequestFailure,reason):
                self.adapter.fetch(["PMC1"])

    def test_unexpected_partial_http_status(self):
        response=io.BytesIO(b"<article/>")
        response.headers={}
        response.status=206
        self.opener.open.return_value=response
        with self.assertRaisesRegex(client.RequestFailure,"unexpected_http_status"):
            self.adapter.fetch(["PMC1"])

    def test_no_redirect(self):
        with self.assertRaisesRegex(client.RequestFailure,"redirect_denied"):
            client.NoRedirect().redirect_request(None,None,302,"",{},"https://example.org")


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        seed_db=self.root/"seed.sqlite3"
        ids=["PMC1","PMC2"]
        source={k:"a"*64 for k in ("pilot_archive_sha256","review_ledger_sha256","search_sha256",
                                     "pilot_code_sha256","search_response_sha256")}
        cfg=state.config_for(ids,"pilot_import",source)
        imported=[{"pmcid":i,"screen":state.screen_data(i,old_runner.demo_xml(i)),
                   "review_decision":"PROVISIONAL_SOURCE_PASS" if n==0 else "HOLD",
                   "reviewed_date":"2026-12-19","review_row_sha256":state.digest(i.encode())}
                  for n,i in enumerate(ids)]
        state.create(seed_db,ids,cfg,imported=imported)
        self.seed=self.root/"seed.zip"
        self.seed_info=old_cp.checkpoint(seed_db,self.seed)
        self.db=self.root/"live.sqlite3"
        live.initialize(self.db,self.seed,self.seed_info["archive_sha256"],cfg["run_id"],count=6)
        self.clock=Clock()
        self.adapter=MockAdapter(["PMC1","PMC3","PMC4","PMC5","PMC6","PMC7","PMC8"])

    def view(self,path=None):
        with state.database(path or self.db,readonly=True) as db:
            return live.validate(db)

    def invoke(self,kind,adapter=None,path=None,limit=5):
        return runner.run_once(path or self.db,kind,adapter or self.adapter,limit=limit,clock=self.clock)

    def discover(self):
        result=self.invoke("SEARCH")
        self.clock.advance()
        return result

    def snap(self,path=None,name="live.zip",parent=None):
        archive=self.root/name
        result=cp.checkpoint(path or self.db,archive,parent_sha256=parent)
        return archive,result

    def restore(self,archive,info,target=None,**kw):
        target=target or self.root/"restore.sqlite3"
        cp.restore(archive,target,expected_sha256=info["archive_sha256"],
                   expected_run_id=info["run_id"],**kw)
        return target

    def test_seed_unchanged(self):
        v=self.view()
        self.assertEqual(v["seed_ids"],["PMC1","PMC2"])
        self.assertEqual(live.summary(v)["seed_review_counts"]["HOLD"],1)
        self.assertEqual(live.summary(v)["release_approved"],0)
        self.assertEqual(state.code_digest(),old_cp.strict_json(
            old_cp.verified_payload(self.seed,self.seed_info["archive_sha256"],old_cp.FILES)["config.json"])["code_sha256"])

    def test_discovery_frozen_no_repeat_and_limit(self):
        with self.assertRaisesRegex(state.StateError,"discovery_not_frozen"):
            self.invoke("FETCH")
        result=self.discover()
        self.assertEqual(result["new_selected_count"],6)
        self.assertEqual(self.view()["discovered"],["PMC3","PMC4","PMC5","PMC6","PMC7","PMC8"])
        self.assertFalse(self.invoke("SEARCH")["request_made"])
        self.assertEqual(len(self.adapter.calls),1)
        with self.assertRaises(state.StateError):
            self.invoke("FETCH",limit=6)

    def test_two_batch_checkpoint_resume(self):
        self.discover()
        a=self.invoke("FETCH")
        self.assertEqual(a["attempted_ids"],["PMC3","PMC4","PMC5","PMC6","PMC7"])
        self.assertEqual(a["article_attempt_count"],5)
        archive,info=self.snap()
        target=self.restore(archive,info)
        self.assertEqual(self.view(),self.view(target))
        self.clock.advance()
        b=self.invoke("FETCH",path=target)
        self.assertEqual(b["attempted_ids"],["PMC8"])
        self.assertEqual(b["new_acquisition_counts"]["CANDIDATE"],6)
        self.assertEqual(b["article_attempt_count"],6)
        self.assertFalse(self.invoke("FETCH",path=target)["request_made"])
        final,fin=self.snap(target,"final.zip",info["archive_sha256"])
        other=self.restore(final,fin,self.root/"verify.sqlite3",expected_parent_sha256=info["archive_sha256"])
        self.assertEqual(self.view(other),self.view(target))
        self.assertNotIn(b"SYNTHETIC_ONLY_TEST_NARRATIVE",other.read_bytes())

    def test_persisted_cooldown(self):
        self.invoke("SEARCH")
        with self.assertRaisesRegex(state.StateError,"cooldown_active"):
            self.invoke("FETCH")
        archive,info=self.snap()
        target=self.restore(archive,info)
        self.clock.advance(client.MIN_INTERVAL_MS-1)
        with self.assertRaisesRegex(state.StateError,"cooldown_active"):
            self.invoke("FETCH",path=target)
        self.clock.advance(1)
        self.assertEqual(self.invoke("FETCH",path=target)["article_attempt_count"],5)

    def test_429_budget_across_restore(self):
        self.discover()
        failing=Mock()
        failing.fetch.side_effect=client.RequestFailure("http_429",120000)
        first=self.invoke("FETCH",failing)
        self.assertEqual(first["last_request_outcome"],"RETRY")
        archive,info=self.snap()
        target=self.restore(archive,info)
        self.clock.advance(119999)
        with self.assertRaisesRegex(state.StateError,"cooldown_active"):
            self.invoke("FETCH",failing,path=target)
        self.clock.advance(1)
        second=self.invoke("FETCH",failing,path=target)
        self.assertEqual(second["article_attempt_count"],10)
        self.clock.advance(120000)
        third=self.invoke("FETCH",failing,path=target)
        self.assertTrue(third["blocked"])
        self.assertEqual(third["article_attempt_count"],15)
        self.assertEqual(third["new_acquisition_counts"]["BLOCKED"],5)
        with self.assertRaisesRegex(state.StateError,"blocked_run"):
            self.invoke("FETCH",path=target)

    def test_search_retry_budget(self):
        failing=Mock()
        failing.search.side_effect=client.RequestFailure("network_failure",client.DEFAULT_RETRY_MS)
        for i in range(3):
            result=self.invoke("SEARCH",failing)
            self.clock.advance(client.DEFAULT_RETRY_MS)
        self.assertTrue(result["blocked"])
        self.assertFalse(result["discovery_frozen"])
        self.assertEqual(result["search_attempt_count"],3)

    def test_403_and_mismatch_block_without_partial(self):
        self.discover()
        failing=Mock()
        failing.fetch.return_value=batch_xml(["PMC3","PMC4","PMC5","PMC6","PMC99"])
        result=self.invoke("FETCH",failing)
        self.assertTrue(result["blocked"])
        self.assertEqual(result["new_acquisition_counts"]["CANDIDATE"],0)
        self.assertEqual(result["new_acquisition_counts"]["BLOCKED"],5)
        self.assertEqual(self.view()["articles"],{})

    def test_403_blocks_entire_run(self):
        self.discover()
        failing=Mock()
        failing.fetch.side_effect=client.RequestFailure("http_403")
        self.assertTrue(self.invoke("FETCH",failing)["blocked"])
        with self.assertRaisesRegex(state.StateError,"blocked_run"):
            self.invoke("FETCH")

    def test_crash_reserved_recover_restore(self):
        self.discover()
        failing=Mock()
        failing.fetch.side_effect=KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.invoke("FETCH",failing)
        self.assertEqual(live.summary(self.view())["reserved_request_count"],1)
        archive,info=self.snap()
        target=self.restore(archive,info)
        with self.assertRaisesRegex(state.StateError,"unfinished_request"):
            self.invoke("FETCH",path=target)
        with self.assertRaisesRegex(state.StateError,"confirm_previous_writer"):
            runner.recover_interrupted(target,clock=self.clock)
        recovered=runner.recover_interrupted(target,previous_writer_stopped=True,clock=self.clock)
        self.assertEqual(recovered["article_attempt_count"],5)
        self.assertEqual(recovered["recovered_reservations"],1)
        self.clock.advance(client.DEFAULT_RETRY_MS)
        result=self.invoke("FETCH",path=target)
        self.assertEqual(result["article_attempt_count"],10)
        self.assertEqual(result["new_acquisition_counts"]["CANDIDATE"],5)

    def test_stale_completion_and_rollback(self):
        self.discover()
        with state.database(self.db) as db:
            seq,ids,_,_=live.reserve(db,"FETCH",5,self.clock)
            with self.assertRaises(state.StateError):
                live.finish(db,seq,result={"bogus":"CLINICAL_TEXT_NEVER_PERSIST"},clock=self.clock)
            self.assertEqual(live.validate(db)["inflight"]["seq"],seq)
            result=client.parse_batch(batch_xml(ids),ids)
            live.finish(db,seq,result=result,clock=self.clock)
            with self.assertRaisesRegex(state.StateError,"stale_live_reservation"):
                live.finish(db,seq,result=result,clock=self.clock)
        self.assertNotIn(b"CLINICAL_TEXT_NEVER_PERSIST",self.db.read_bytes())

    def test_corrupt_archive_wrong_id_parent(self):
        self.discover()
        archive,info=self.snap(parent="1"*64)
        with self.assertRaisesRegex(state.StateError,"live_parent_mismatch"):
            self.restore(archive,info,expected_parent_sha256="2"*64)
        with self.assertRaisesRegex(state.StateError,"live_run_id_mismatch"):
            cp.restore(archive,self.root/"bad.sqlite3",expected_sha256=info["archive_sha256"],
                       expected_run_id="0"*32)
        data=bytearray(archive.read_bytes());data[len(data)//2]^=1;archive.write_bytes(data)
        with self.assertRaisesRegex(state.StateError,"archive_sha256"):
            self.restore(archive,info)

    def test_config_digest_and_seed_hash_tampering(self):
        with state.database(self.db) as db:
            orig=db.execute("SELECT config FROM run").fetchone()[0]
            cfg=json.loads(orig);cfg["code_sha256"]="0"*64
            db.execute("UPDATE run SET config=?",(json.dumps(cfg),))
        with self.assertRaisesRegex(state.StateError,"incompatible_live_code"):
            self.view()
        with state.database(self.db) as db:
            db.execute("UPDATE run SET config=?",(orig,))
            db.execute("UPDATE run SET seed_rows='[]'")
        with self.assertRaisesRegex(state.StateError,"historical_seed_digest"):
            self.view()

    def test_no_overwrite_and_archive_schema_is_distinct(self):
        archive,info=self.snap()
        with self.assertRaisesRegex(state.StateError,"live_checkpoint_exists"):
            cp.checkpoint(self.db,archive)
        with self.assertRaisesRegex(state.StateError,"live_restore_target_exists"):
            self.restore(archive,info,self.db)
        with self.assertRaisesRegex(state.StateError,"unexpected_zip_members"):
            old_cp.restore(archive,self.root/"legacy.sqlite3",expected_sha256=info["archive_sha256"])

    def test_wrong_seed_hash_or_synthetic_rejected(self):
        with self.assertRaisesRegex(state.StateError,"archive_sha256"):
            live.initialize(self.root/"wrong.sqlite3",self.seed,"0"*64,self.seed_info["run_id"])
        demo=self.root/"demo.sqlite3"
        old_runner.init_demo(demo,2)
        archive=self.root/"demo.zip"
        info=old_cp.checkpoint(demo,archive)
        with self.assertRaisesRegex(state.StateError,"historical_seed_required"):
            live.initialize(self.root/"wrong.sqlite3",archive,info["archive_sha256"],info["run_id"])
        self.assertFalse((self.root/"wrong.sqlite3").exists())

    def test_explicit_network_flag(self):
        with self.assertRaises(SystemExit) as cm:
            live_cli.main(["discover",str(self.db)])
        self.assertEqual(cm.exception.code,2)
        self.assertEqual(len(self.view()["requests"]),0)


if __name__=="__main__":
    unittest.main()
