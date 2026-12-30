import json
from pathlib import Path
import shutil
import tempfile
import unittest

from fastapi.testclient import TestClient
from apps.api.corpus import ROOT, load_corpus, Corpus
from apps.api.main import app
from apps.api.retrieval import BM25, tokenize, RetrievalEngine, reciprocal_rank_fusion

class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
    def tearDown(self):
        self.client.close()

    def search(self, query):
        return self.client.post("/api/search", json={"query": query, "fictional_only": True})

    def test_status(self):
        response = self.client.get("/api/status")
        self.assertEqual(response.json(), {"release_id":"fictional-v1","corpus_kind":"fictional","case_count":5,"retrieval":"BM25","generation":"unavailable","generation_model":None,"semantic_state":"disabled","available_methods":["bm25"],"embedding_model":None,"live_enabled":False})
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_rank_expected_and_canonical_passages(self):
        response = self.search("Fever productive cough focal lower-lobe opacity")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["corpus_kind"], "fictional")
        results = data["results"]
        self.assertEqual(results[0]["id"], "FIC-002")
        self.assertEqual([r["rank"] for r in results], list(range(1,len(results)+1)))
        self.assertEqual(len({r["id"] for r in results}), len(results))
        for result in results:
            canonical = self.client.get("/api/cases/"+result["id"]).json()["case"]
            self.assertEqual([p["id"] for p in canonical["evidence"]], result["evidence_ids"])
            self.assertEqual(result["title"], canonical["title"])
        self.assertNotIn("score", results[0])

    def test_optional_semantic_fallback(self):
        response = self.client.post("/api/search", json={"query":"fever productive cough","fictional_only":True,"method":"hybrid"})
        data = response.json()
        self.assertEqual(data["effective_method"], "bm25")
        self.assertEqual(data["requested_method"], "hybrid")
        self.assertIn("unavailable", data["warning"])
        self.assertEqual(data["results"][0]["id"],"FIC-002")
        self.assertEqual(self.client.post("/api/search", json={"query":"fever","fictional_only":True,"method":"invalid"}).status_code,422)

    def test_rank_fusion_and_runtime_failure(self):
        self.assertEqual([i for i,_ in reciprocal_rank_fusion([(0,8),(1,2)],[(1,0.9),(2,0.6)])], [1,0,2])
        class BrokenDense:
            def rank(self, query):
                raise RuntimeError("private input")
        engine = RetrievalEngine(["fever", "cough"], BrokenDense())
        ranked, effective, warning = engine.search("fever","semantic")
        self.assertEqual(ranked, engine.lexical.rank("fever"))
        self.assertEqual(effective,"bm25")
        self.assertNotIn("private input",warning)

    def test_no_match(self):
        self.assertEqual(self.search("unrelatedxylophone").json()["results"], [])

    def test_bad_input_does_not_echo(self):
        for payload in [{"query":"very private string","fictional_only":False},
                        {"query":"abcdef","fictional_only":1},
                        {"query":"  a ","fictional_only":True},
                        {"query":"x"*401,"fictional_only":True},
                        {"query":"abc","fictional_only":True,"extra":"value"}]:
            with self.subTest(payload=payload):
                response = self.client.post("/api/search",json=payload)
                self.assertEqual(response.status_code,422)
                self.assertNotIn(payload["query"],response.text)
        self.assertEqual(self.client.post("/api/search",content=b"{",headers={"content-type":"application/json"}).status_code,422)

    def test_request_caps_and_type(self):
        self.assertEqual(self.client.post("/api/search",content="x"*9000,headers={"content-type":"application/json"}).status_code,413)
        self.assertEqual(self.client.post("/api/search",content="abc",headers={"content-type":"text/plain"}).status_code,415)

    def test_unknown_fixture(self):
        self.assertEqual(self.client.get("/api/cases/unknown").status_code,404)

    def test_untrusted_host(self):
        self.assertEqual(self.client.get("/api/status",headers={"host":"example.com"}).status_code,400)

    def test_manifest_rejects_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            shutil.copytree(ROOT/"fixtures",root/"fixtures")
            shutil.copy(ROOT/"fixture_manifest.json",root/"fixture_manifest.json")
            self.assertEqual(len(load_corpus(root).cases),5)
            with (root/"fixtures/cases.json").open("a") as handle: handle.write(" ")
            with self.assertRaises(ValueError): load_corpus(root)

    def test_duplicate_evidence_rejected(self):
        data=json.loads((ROOT/"fixtures/cases.json").read_text())
        data["cases"][0]["evidence"].append(data["cases"][0]["evidence"][0])
        with self.assertRaises(ValueError): Corpus.model_validate(data)

    def test_retrieval_determinism_and_empty(self):
        index=BM25(["dry cough", "dry cough", "fever"])
        self.assertEqual([i for i,_ in index.rank("dry cough cough")],[0,1])
        self.assertEqual(index.rank("dry cough"),index.rank("cough dry"))
        self.assertEqual(index.rank("the and"),[])
        self.assertEqual(tokenize("DRY, cough!"),["dry","cough"])

if __name__ == "__main__":
    unittest.main()
