"""Public API isolation and fixed-topic, metadata-only discovery regressions."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from apps.api import public
from scripts.export_public import FILES

class PublicReleaseTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(public.app)
        self.demo = {"query":"Fever, productive cough and focal lower-lobe opacity",
                     "fictional_only":True,"method":"bm25"}

    def test_status_is_public_even_if_local_mode_set(self):
        with patch.dict("os.environ", {"CASEMATCH_CORPUS":"private_workspace", "CASEMATCH_RAG":"1"}):
            data = self.client.get("/api/status").json()
        self.assertTrue(data["public_demo"])
        self.assertEqual(data["corpus_kind"], "fictional")
        self.assertEqual(data["case_count"], 5)
        self.assertEqual(data["generation"], "unavailable")

    def test_search_and_canonical_comparison(self):
        data = self.client.post("/api/search", json=self.demo).json()
        self.assertEqual(data["results"][0]["id"], "FIC-002")
        result = self.client.post("/api/compare", json={**self.demo,"selector":"rules"}).json()
        self.assertEqual(result["state"], "grounded")
        for c in result["citations"]:
            case = self.client.get("/api/cases/" + c["case_id"]).json()["case"]
            self.assertIn(c["text"], [p["text"] for p in case["evidence"] if p["id"]==c["evidence_id"]])
            self.assertIsNone(c["source"])

    def test_unknown_and_disallowed_inputs(self):
        for path in ["/api/private/import","/api/private/unlock","/api/live/compare"]:
            self.assertEqual(self.client.post(path,json={}).status_code,404)
        self.assertEqual(self.client.get("/api/cases/PMC9762102").status_code,404)
        for body in [{"query":"arbitrary input"},{ "fictional_only":False},{"query":"x"*1500}]:
            self.assertIn(self.client.post("/api/search",json={**self.demo,**body}).status_code,(413,422))
        self.assertEqual(self.client.post("/api/compare",json={**self.demo,"selector":"qwen"}).status_code,422)
        self.assertEqual(self.client.post("/api/search",json=self.demo,headers={"origin":"https://foreign.example"}).status_code,403)

    def test_live_is_metadata_only_with_explicit_consent(self):
        topic = {"keywords":"syncope, aortic stenosis","fictional_only":True,"remote_ok":True,"method":"bm25"}
        value = {"state":"ok","results":[],"provider_status":[{"provider":"europe_pmc","state":"ok"}]}
        with patch.object(public.live,"discover_public",return_value=value) as mocked, patch.object(public,"cache",{}), patch.object(public,"last_live",float("-inf")):
            self.assertEqual(self.client.post("/api/live/search",json={**topic,"remote_ok":False}).status_code,422)
            self.assertEqual(self.client.post("/api/live/search",json={**topic,"keywords":"some custom words"}).status_code,422)
            first=self.client.post("/api/live/search",json=topic).json()
            self.assertFalse(first["cached"])
            self.assertNotIn("search_id",first)
            second=self.client.post("/api/live/search",json=topic).json()
            self.assertTrue(second["cached"])
            self.assertEqual(mocked.call_count,1)

    def test_export_allowlist(self):
        self.assertFalse(any(p.startswith("data/") or "private_workspace" in p or "live_evidence" in p or p.endswith("/main.py") for p in FILES))
