"""F6B fictional development checks, independent of reserved F5 results."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace as N
from fastapi.testclient import TestClient
from apps.api import main
from apps.api.private_workspace import PrivateWorkspace, ImportInput
from apps.api.private_access import IDLE_SECONDS, ABSOLUTE_SECONDS
from apps.api.alignment import align, features_by_name, support
from apps.api.features import extract
from apps.api.rag import comparison


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.store=PrivateWorkspace()
        self.time=100
        self.store.access.clock=lambda:self.time
        p=patch.multiple(main,private_mode=True,workspace=self.store,corpus=self.store.corpus,
                         live_enabled=False,live_service=None,dense=None,llm=None)
        p.start()
        self.addCleanup(p.stop)
        self.client=TestClient(main.app,base_url="http://127.0.0.1:8001",client=("127.0.0.1",1010))
        self.addCleanup(self.client.close)

    def unlock(self):
        r=self.client.post("/api/private/unlock",json={"code":self.store.access.code})
        self.assertEqual(r.status_code,200)
        return {"Authorization":"Bearer "+r.json()["token"]}

    def load(self, headers):
        rev=self.client.get("/api/status",headers=headers).json()["collection"]["revision"]
        r=self.client.post("/api/private/import",headers=headers,json={"revision":rev,"fictional_only":True,
            "files":[{"name":"fictional.txt","text":"The fictional adult reported tinnitus and fatigue."}]})
        self.assertEqual(r.status_code,200)
        return r.json()["collection"]

    def test_no_unauthorized_metadata_source_or_mutation(self):
        headers=self.unlock()
        col=self.load(headers)
        rid=col["reports"][0]["id"]
        for method,path in (("GET","/api/status"),("GET",f"/api/cases/{rid}?revision={col['revision']}"),
                            ("POST","/api/search"),("POST","/api/compare"),("POST","/api/features"),
                            ("POST","/api/private/import"),("POST","/api/private/remove"),
                            ("POST","/api/private/clear"),("POST","/api/private/end"),("GET","/api/private/check")):
            r=self.client.request(method,path)
            self.assertEqual(r.status_code,401,(method,path))
            self.assertNotIn(rid,r.text)
            self.assertEqual(r.headers["cache-control"],"no-store")
        self.assertEqual(len(self.store.corpus.cases),1)

    def test_invalid_code_and_cross_origin_rejected(self):
        self.assertEqual(self.client.post("/api/private/unlock",json={"code":"x"*32}).status_code,401)
        self.assertEqual(self.client.post("/api/private/unlock",json={"code":"す"*32}).status_code,401)
        self.assertEqual(self.client.post("/api/private/unlock",headers={"Origin":"https://example.org"},
                                         json={"code":self.store.access.code}).status_code,403)
        self.assertEqual(self.client.get("/api/status",headers={"Host":"testserver"}).status_code,403)
        self.assertEqual(self.client.get("/api/status",headers={"Host":"127.0.0.1:8000"}).status_code,403)

    def test_rotation_retains_collection_and_revokes_previous_token(self):
        first=self.unlock()
        col=self.load(first)
        second=self.unlock()
        self.assertNotEqual(first,second)
        self.assertEqual(self.client.get("/api/status",headers=first).status_code,401)
        self.assertEqual(self.client.get("/api/status",headers=second).json()["collection"],col)
        self.assertEqual(self.client.post("/api/private/clear",headers=first,
            json={"revision":col["revision"],"fictional_only":True}).status_code,401)

    def test_check_and_invalid_unlock_do_not_extend_idle_expiration(self):
        h=self.unlock()
        self.load(h)
        self.time+=IDLE_SECONDS-1
        self.assertEqual(self.client.get("/api/private/check",headers=h).status_code,200)
        self.assertEqual(self.client.post("/api/private/unlock",json={"code":"x"*32}).status_code,401)
        self.time+=1
        self.assertEqual(self.client.get("/api/private/check",headers=h).status_code,401)
        self.assertFalse(self.store.corpus.cases)
        self.assertFalse(self.store.vectors)
        self.assertFalse(self.store.engine.documents)
        self.assertFalse(self.store.access.token)

    def test_expire_sweep_and_absolute_limit(self):
        h=self.unlock()
        self.load(h)
        self.time+=IDLE_SECONDS
        self.assertTrue(self.store.access.expire(self.store))
        self.assertEqual(self.client.get("/api/status",headers=h).status_code,401)
        h=self.unlock()
        self.load(h)
        started=self.time
        while self.time+IDLE_SECONDS//2<started+ABSOLUTE_SECONDS:
            self.time+=IDLE_SECONDS//2
            h=self.unlock()
            self.assertEqual(self.store.access.started,started)
        self.time=started+ABSOLUTE_SECONDS
        self.assertTrue(self.store.access.expire(self.store))
        self.assertFalse(self.store.corpus.cases)

    def test_end_revokes_and_clears(self):
        h=self.unlock()
        col=self.load(h)
        self.assertEqual(self.client.post("/api/private/end",headers=h).json(),{"ended":True})
        self.assertEqual(self.client.get("/api/status",headers=h).status_code,401)
        second=self.unlock()
        new=self.client.get("/api/status",headers=second).json()["collection"]
        self.assertFalse(new["reports"])
        self.assertNotEqual(new["revision"],col["revision"])


class EvidenceDevelopmentTests(unittest.TestCase):
    def check(self,query,text):
        return align(features_by_name(query),[N(id="E1",text=text)])

    def test_documentation_not_absence_or_presence(self):
        for text in ("The summary did not mention fatigue.",
                     "Fatigue was not recorded.",
                     "Fatigue and nausea were not documented.",
                     "No fatigue was reported.",
                     "No fatigue or nausea was recorded.",
                     "There was no documentation of fatigue."):
            with self.subTest(text=text):
                for query in ("No fatigue.","Fatigue."):
                    self.assertEqual(self.check(query,text)[0]["relation"],"context")
                    self.assertFalse(support(self.check(query,text)))
        self.assertEqual(support(self.check("No fatigue.","The adult denied fatigue.")),{"E1":["no fatigue"]})

    def test_past_postcue_and_uncertain_observations(self):
        for text in ("Tinnitus was a remote episode.","Tinnitus was part of the past history.",
                     "Tinnitus had resolved.","Tinnitus could not be ruled out."):
            with self.subTest(text=text):
                self.assertEqual(self.check("Tinnitus.",text)[0]["relation"],"context")
        self.assertEqual(extract("The patient experienced light sensitivity.")[0]["concept"],"photophobia")

    def test_synonym_match_and_low_relevance_in_private_bm25(self):
        store=PrivateWorkspace()
        store.add(ImportInput(revision=store.revision,fictional_only=True,files=[
            {"name":"match.txt","text":"The adult reported cough with phlegm."},
            {"name":"contradiction.txt","text":"The adult denied productive cough."},
            {"name":"unrelated.txt","text":"The adult reported abdominal pain."}]))
        rankings,_,_=store.engine.search("Productive cough","bm25")
        self.assertEqual([i for i,_ in rankings],[0])
        result=comparison("Productive cough","bm25",store.engine,store.corpus,None,review=store.review,selector="rules")
        self.assertEqual(result["citations"][0]["matched_terms"],["productive cough"])
        self.assertEqual(result["citations"][0]["text"],"The adult reported cough with phlegm.")
        self.assertFalse(store.engine.search("No wheezing.","bm25")[0])
