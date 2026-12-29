"""Fictional-only collection lifecycle and local API boundaries."""
import unittest
from unittest.mock import patch
from threading import Lock
from types import SimpleNamespace as N
from fastapi.testclient import TestClient
from apps.api import main
from apps.api.private_workspace import PrivateWorkspace, ImportInput, RemoveInput, Mutation, WorkspaceError, spans

TEXT = "The fictional adult reported sudden hearing loss and vertigo. Audiometry was performed."
OTHER = "The fictional adult reported abdominal pain and vomiting. No fever."
CSV = 'title,text\n"Fictional abdominal report","'+OTHER+'"'

class PrivateWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.store=PrivateWorkspace()
        self.patches=patch.multiple(main, private_mode=True, workspace=self.store, corpus=self.store.corpus,
                                   live_enabled=False, live_service=None, dense=None, semantic_state="disabled", llm=None)
        self.patches.start()
        self.addCleanup(self.patches.stop)
        self.client=TestClient(main.app,base_url="http://127.0.0.1:8001",client=("127.0.0.1",1234))
        unlock=self.client.post("/api/private/unlock",json={"code":self.store.access.code})
        self.assertEqual(unlock.status_code,200)
        self.client.headers["Authorization"]="Bearer "+unlock.json()["token"]
        self.addCleanup(self.client.close)

    def rev(self):
        return self.client.get("/api/status").json()["collection"]["revision"]

    def mutate(self,path,**fields):
        return self.client.post("/api/private/"+path,json={"fictional_only":True,"revision":self.rev(),**fields})

    def add(self):
        r=self.mutate("import",files=[{"name":"audio.txt","text":TEXT},{"name":"sample.csv","text":CSV}])
        self.assertEqual(r.status_code,200,r.text)
        return r.json()["collection"]

    def search(self,query,revision=None,**kw):
        return self.client.post("/api/search",json={"query":query,"fictional_only":True,"method":"bm25",
                                "revision":revision or self.rev(),**kw})

    def test_import_retrieval_and_canonical_citations(self):
        initial=self.client.get("/api/status").json()
        self.assertEqual(initial["case_count"],0)
        self.assertEqual(self.search("hearing loss").json()["results"],[])
        collection=self.add()
        self.assertEqual(len(collection["reports"]),2)
        item=self.search("hearing loss and vertigo").json()["results"][0]
        self.assertEqual(item["title"],"audio")
        rid=item["id"]
        detail=self.client.get(f"/api/cases/{rid}",params={"revision":self.rev()}).json()["case"]
        self.assertEqual(detail["evidence"][0]["text"],TEXT)
        self.assertIn("audio.txt",detail["evidence"][0]["locator"])
        comparison=self.client.post("/api/compare",json={"query":"hearing loss and vertigo","fictional_only":True,
                                   "revision":self.rev(),"selector":"rules"}).json()
        self.assertEqual(comparison["state"],"grounded")
        self.assertEqual(comparison["citations"][0]["text"],TEXT)
        self.assertEqual(comparison["citations"][0]["evidence_id"],detail["evidence"][0]["id"])
        self.assertIsNone(comparison["model"])

    def test_duplicate_atomic_batch_and_revision(self):
        collection=self.add()
        before=collection["revision"]
        r=self.mutate("import",files=[{"name":"duplicate.txt","text":TEXT.upper()}])
        self.assertEqual(r.json()["duplicates"],1)
        self.assertEqual(self.rev(),before)
        r=self.mutate("import",files=[{"name":"valid.txt","text":"Fictional adult had persistent chest pain."},
                                      {"name":"bad.csv","text":"wrong,header\na,b"}])
        self.assertEqual(r.status_code,422)
        self.assertEqual(self.rev(),before)
        self.assertEqual(len(self.store.corpus.cases),2)

    def test_remove_and_clear_stale_ids(self):
        collection=self.add()
        rid=collection["reports"][0]["id"]
        before=self.rev()
        self.assertEqual(self.mutate("remove",id=rid).status_code,200)
        self.assertEqual(self.search("hearing loss",before).status_code,409)
        self.assertEqual(self.client.get(f"/api/cases/{rid}",params={"revision":self.rev()}).status_code,404)
        self.assertEqual(len(self.search("abdominal pain").json()["results"]),1)
        self.assertEqual(self.mutate("clear").json()["collection"]["reports"],[])
        self.assertFalse(self.store.vectors)
        self.assertEqual(self.search("abdominal pain").json()["results"],[])

    def test_reject_unsafe_or_invalid_inputs_without_echo(self):
        for file in ({"name":"../private.txt","text":TEXT},{"name":"report.pdf","text":TEXT},
                     {"name":"bad.txt","text":"hidden\x00content "+TEXT},
                     {"name":"blank.txt","text":" \n"}, {"name":"too-long.txt","text": "x"*12001}):
            r=self.mutate("import",files=[file])
            self.assertEqual(r.status_code,422)
            self.assertNotIn(TEXT,r.text)
        r=self.client.post("/api/private/import",json={"fictional_only":False,"revision":self.rev(),
                           "files":[{"name":"report.txt","text":TEXT}]})
        self.assertEqual(r.status_code,422)
        r=self.client.post("/api/private/import",content=b"x"*(2*1024*1024+1),headers={"Content-Type":"application/json"})
        self.assertEqual(r.status_code,413)
        self.assertEqual(len(self.store.corpus.cases),0)

    def test_local_only_no_live_or_qwen(self):
        remote=TestClient(main.app,base_url="http://127.0.0.1:8001",client=("198.51.100.1",1234))
        self.addCleanup(remote.close)
        self.assertEqual(remote.get("/api/status",headers={"X-Forwarded-For":"127.0.0.1"}).status_code,403)
        r=self.client.post("/api/private/import",headers={"Origin":"http://localhost:8000"},json={})
        self.assertEqual(r.status_code,403)
        self.assertEqual(self.client.post("/api/live/search",json={}).status_code,403)
        self.assertEqual(self.client.post("/api/live/compare",json={}).status_code,403)
        r=self.client.post("/api/compare",json={"query":"hearing loss","fictional_only":True,
                           "revision":self.rev(),"selector":"qwen"})
        self.assertEqual(r.status_code,422)

    def test_public_mode_rejects_private_mutations(self):
        with patch.object(main,"workspace",None):
            self.assertEqual(self.client.post("/api/private/import",json={}).status_code,403)

    def test_source_spans_cover_every_non_space_character(self):
        text="  One paragraph.\r\n\r\n"+("Word " * 300)+"Final sentence."
        ranges=list(spans(text))
        self.assertTrue(all(0<b-a<=540 for a,b in ranges))
        covered=set(i for a,b in ranges for i in range(a,b))
        self.assertTrue(all(i in covered for i,c in enumerate(text) if not c.isspace()))
        self.assertTrue(all(b<=c for (_,b),(c,_) in zip(ranges,ranges[1:])))

    def test_incremental_dense_and_failed_import(self):
        import numpy as np
        calls=[]
        def embed(texts,batch_size):
            calls.append(list(texts))
            if any("FAIL" in t for t in texts):
                raise RuntimeError("sensitive error")
            return [np.array([1.,0.]) if "hearing" in t else np.array([0.,1.]) for t in texts]
        model=N(lock=Lock(),model=N(embed=embed),_normalize=lambda rows:np.asarray(rows))
        store=PrivateWorkspace(model)
        def add(name,text):
            return store.add(ImportInput(revision=store.revision,fictional_only=True,files=[{"name":name,"text":text}]))
        add("audio.txt",TEXT)
        add("other.txt",OTHER)
        self.assertEqual(len(calls),2)
        self.assertEqual(store.engine.search("hearing loss","semantic")[0][0][0],0)
        old=store.revision
        with self.assertRaisesRegex(WorkspaceError,"Existing reports are unchanged"):
            add("fail.txt","Fictional report FAIL to index this text.")
        self.assertEqual(store.revision,old)
        self.assertEqual(len(store.corpus.cases),2)
        rid=store.corpus.cases[0].id
        store.remove(RemoveInput(revision=store.revision,fictional_only=True,id=rid))
        self.assertNotIn(rid,store.vectors)
        store.clear(Mutation(revision=store.revision,fictional_only=True))
        self.assertFalse(store.vectors)
