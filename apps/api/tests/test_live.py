import unittest
import time
from urllib.error import HTTPError
from email.message import Message
from unittest.mock import patch
from fastapi.testclient import TestClient
from apps.api import main
from apps.api.live import (
    LiveService, Transport, ProviderError, concepts, queries, EPMC, PUBMED_SEARCH, PUBMED_SUMMARY, merge, from_epmc, from_pubmed
)

def eu(pmid="11", doi="10.1234/shared", **changes):
    return {"source":"MED","id":pmid,"pmid":pmid,"title":"Target lesions in erythema multiforme: a case report", "authorString":"A Author",
            "journalTitle":"Journal","pubYear":"2024","pubType":"case reports; journal article","doi":doi,"pmcid":"PMC"+pmid,"isOpenAccess":"Y",**changes}

def pm(pmid="11",doi="10.1234/shared",**changes):
    return {"uid":pmid,"title":"Target lesions in erythema multiforme: a case report","authors":[{"name":"A Author"}],
            "source":"Journal","pubdate":"2024 Jan","pubtype":["Case Reports","Journal Article"],
            "articleids":[{"idtype":"pubmed","value":pmid},{"idtype":"doi","value":doi},{"idtype":"pmc","value":"PMC"+pmid}],**changes}

class Fake:
    def __init__(self, epmc=None, pubmed=None, failure=None):
        self.epmc=epmc if epmc is not None else [eu(),eu("12","10.1234/second")]
        self.pubmed=pubmed if pubmed is not None else [pm(),pm("13","10.1234/third")]
        self.failure=failure;self.calls=[]
    def get(self, provider,url,params,deadline):
        self.calls.append((provider,url,params))
        if self.failure and self.failure[0]==url:raise ProviderError(self.failure[1])
        if url==EPMC:return {"hitCount":len(self.epmc),"resultList":{"result":self.epmc}}
        if url==PUBMED_SEARCH:return {"esearchresult":{"count":str(len(self.pubmed)),"idlist":[r["uid"] for r in self.pubmed]}}
        if url==PUBMED_SUMMARY:return {"result":{"uids":[r["uid"] for r in self.pubmed],**{r["uid"]:r for r in self.pubmed}}}
        raise AssertionError(url)

class LiveTests(unittest.TestCase):
    def test_query_builder(self):
        groups=concepts("Sudden hearing loss, Vertigo")
        self.assertEqual(groups,("sudden hearing loss","vertigo"))
        euq,pmq=queries(groups)
        self.assertIn('TITLE_ABS:("sudden hearing loss" AND "vertigo")',euq)
        self.assertIn('"vertigo"[Title/Abstract]',pmq)
        for value in ("fever OR cancer","name John","DOB 2000","fever:","x@y","a, b", "fever, fever","fever,","one two three four five six"):
            with self.subTest(value=value), self.assertRaises(ValueError):concepts(value)
    def test_merge_and_canonical_sources(self):
        transport=Fake()
        r=LiveService(transport).search(concepts("target lesions, erythema multiforme"),"bm25",None)
        self.assertEqual(r["state"],"ok")
        self.assertEqual(r["candidate_count"],3)
        self.assertEqual(len(transport.calls),3)
        shared=next(a for a in r["results"] if a["pmid"]=="11")
        self.assertEqual(shared["providers"],["europe_pmc","pubmed"])
        self.assertEqual(shared["source_url"],"https://pubmed.ncbi.nlm.nih.gov/11/")
        self.assertFalse(shared["evidence_available"])
        self.assertNotIn("abstract",shared)
        self.assertNotIn("summary",shared)
    def test_crosswalk_conflicts_and_invalid_metadata(self):
        a=from_epmc(eu(),1);b=from_pubmed(pm(doi="10.1234/different"),"11",1)
        self.assertEqual(merge([a,b]),([],1))
        self.assertEqual(merge([a,from_pubmed(pm("13"),"13",1)]),([],2))
        self.assertIsNone(from_epmc(eu(source="PPR"),1))
        self.assertIsNone(from_epmc(eu(id="999"),1))
        self.assertIsNone(from_epmc(eu(pubType="Journal Article"),1))
        self.assertIsNone(from_pubmed(pm(pubtype=["Retracted Publication","Case Reports"]),"11",1))
        self.assertIsNone(from_pubmed(pm(articleids=[{"idtype":"pubmed","value":"999"}]),"11",1))
    def test_notice_veto_from_other_provider(self):
        r=LiveService(Fake(pubmed=[pm(pubtype=["Retraction of Publication","Case Reports"])] )).search(concepts("target lesions"),"bm25",None)
        self.assertEqual(r["status_notice_pmids"],1)
        self.assertNotIn("11",[a["pmid"] for a in r["results"]])
    def test_partial_provider_failure_and_no_retries(self):
        for endpoint,code in ((EPMC,"timeout"),(PUBMED_SEARCH,"blocked"),(PUBMED_SUMMARY,"rate_limited")):
            with self.subTest(endpoint=endpoint):
                t=Fake(failure=(endpoint,code))
                r=LiveService(t).search(concepts("target lesions"),"bm25",None)
                self.assertEqual(r["state"],"partial")
                self.assertEqual(r["candidate_count"],2)
                self.assertIn(code,[s["state"] for s in r["provider_status"]])
                self.assertEqual(sum(url==endpoint for _,url,_ in t.calls),1)
    def test_both_unavailable_and_no_results(self):
        class Broken:
            def get(self,*args):raise ProviderError("timeout")
        for transport,state in [(Broken(),"unavailable"),(Fake([],[]),"ok")]:
            r=LiveService(transport).search(concepts("fever"),"hybrid",None)
            self.assertEqual(r["state"],state)
            self.assertEqual(r["results"],[])
            self.assertEqual(r["effective_method"],"bm25")
    def test_dynamic_dense_uses_existing_instance_and_fallback(self):
        class Dense:
            def rank_documents(self,q,docs):
                self.docs=docs
                return list(reversed([(i,1.0) for i in range(len(docs))]))
        d=Dense()
        r=LiveService(Fake()).search(concepts("target lesions"),"hybrid",d)
        self.assertEqual(r["effective_method"],"hybrid")
        self.assertEqual(len(d.docs),3)
        class Broken:
            def rank_documents(self,*args):raise RuntimeError("private text")
        r=LiveService(Fake()).search(concepts("target lesions"),"hybrid",Broken())
        self.assertEqual(r["effective_method"],"bm25")
        self.assertNotIn("private text",r["warning"])
    def test_transport_rate_limit_and_fixed_hosts(self):
        t=Transport()
        headers=Message();headers["Retry-After"]="120"
        with patch.object(t.opener,"open",side_effect=HTTPError(EPMC,429,"Too many requests",headers,None)) as opened:
            for _ in range(2):
                with self.assertRaises(ProviderError) as cm:t.get("europe_pmc",EPMC,{"query":"fever"},time.monotonic()+5)
                self.assertEqual(cm.exception.code,"rate_limited")
            self.assertEqual(opened.call_count,1)
            with self.assertRaises(ProviderError):t.get("europe_pmc","https://example.com/",{},time.monotonic()+5)
            self.assertEqual(opened.call_count,1)

    def test_summary_missing_or_mismatched_ids(self):
        class Wrong(Fake):
            def get(self,provider,url,params,deadline):
                if url==PUBMED_SUMMARY:
                    return {"result":{"uids":["99"],"99":pm("99")}}
                return super().get(provider,url,params,deadline)
        r=LiveService(Wrong()).search(concepts("target lesions"),"bm25",None)
        self.assertEqual(r["state"],"partial")
        self.assertEqual(r["provider_status"][1]["state"],"invalid_response")
        self.assertNotIn("99",[x["pmid"] for x in r["results"]])

    def test_busy(self):
        svc=LiveService(Fake())
        svc.admission.acquire()
        try:
            with self.assertRaises(ProviderError) as cm:svc.search(concepts("fever"),"bm25",None)
            self.assertEqual(cm.exception.code,"busy")
        finally:svc.admission.release()
    def test_endpoint_opt_in_offline_isolation_and_no_query_echo(self):
        payload={"keywords":"target lesions, erythema multiforme","fictional_only":True,"remote_ok":True,"method":"bm25"}
        with TestClient(main.app,client=("127.0.0.1",54321)) as client:
            self.assertEqual(client.post("/api/live/search",json=payload).status_code,403)
            fake=Fake()
            with patch.object(main,"live_enabled",True),patch.object(main,"live_service",LiveService(fake)):
                for body in ({**payload,"remote_ok":False},{**payload,"fictional_only":1},{**payload,"keywords":"John 12345"},{**payload,"query":"private"}):
                    r=client.post("/api/live/search",json=body)
                    self.assertEqual(r.status_code,422)
                    self.assertNotIn("John 12345",r.text)
                self.assertEqual(fake.calls,[])
                r=client.post("/api/live/search",json=payload)
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.json()["candidate_count"],3)
                self.assertEqual(r.headers["Cache-Control"],"no-store")
                n=len(fake.calls)
                offline=client.post("/api/search",json={"query":"fever","fictional_only":True})
                self.assertEqual(offline.status_code,200)
                self.assertEqual(len(fake.calls),n)
                self.assertEqual(client.post("/api/compare",json={**payload,"query":"fever"}).status_code,422)
            with patch.object(main,"live_enabled",True),TestClient(main.app,client=("192.0.2.2",12345)) as external:
                self.assertEqual(external.post("/api/live/search",json=payload).status_code,403)
