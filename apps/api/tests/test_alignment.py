"""Synthetic, server-side feature and citation checks. No model or network required."""
import unittest
from types import SimpleNamespace as N
from unittest.mock import patch

from fastapi.testclient import TestClient
from apps.api import main
from apps.api.alignment import align, features_by_name, support
from apps.api.live_evidence import live_comparison
from apps.api.rag import coverage_selection
from apps.api.tests.test_live_evidence import EvidenceTransport, service, oai


def compare(query, *texts):
    return align(features_by_name(query), [N(id=f"E{i}",text=t) for i,t in enumerate(texts,1)])


class AlignmentTests(unittest.TestCase):
    def test_separate_states_and_canonical_anchors(self):
        rows = compare("Sudden left-sided hearing loss for two days. No vertigo. History of migraine. MRI planned.",
                       "Hearing impairment with spinning sensation.", "MRI showed changes.")
        self.assertEqual([r["relation"] for r in rows], ["shared","opposite","unmentioned","context"])
        self.assertEqual(rows[0]["requested"][0]["duration"],"two days")
        self.assertNotIn("side",rows[0]["observed"][0])
        self.assertEqual(rows[1]["observed"][0]["evidence_id"], "E1")
        self.assertEqual(rows[2]["observed"],[])
        self.assertEqual(rows[3]["observed"][0]["evidence_id"], "E2")
        self.assertEqual(support(rows),{})

    def test_two_negative_mentions_require_explicit_evidence(self):
        rows = compare("No fever. No vomiting.", "Fever was absent.", "The patient had a cough.")
        self.assertEqual([r["relation"] for r in rows],["both_absent","unmentioned"])
        self.assertEqual(support(rows),{"E1":["no fever"]})

    def test_mixed_uncertain_other_and_historical(self):
        for text in ("The father had fever.", "History of fever.", "Possible fever."):
            self.assertEqual(compare("Fever",text)[0]["relation"],"context")
        for rows in (compare("Fever. No fever.","Fever."), compare("Fever.","No fever.","Fever.")):
            self.assertEqual(rows[0]["relation"],"mixed")
            self.assertFalse(support(rows))

    def test_side_mismatch_withholds_citations(self):
        rows = compare("Left arm weakness. Fever.", "Right arm weakness.", "Fever.")
        self.assertEqual(rows[0]["relation"],"different_side")
        self.assertFalse(support(rows))

    def test_passages_keep_distinct_support(self):
        rows=compare("Dyspnea. Fever. No vertigo.", "Breathlessness.", "Fever.", "No history of vertigo.")
        self.assertEqual(support(rows),{"E1":["dyspnea"],"E2":["fever"]})
        self.assertFalse(compare("Unrecognized wording.", "Fever."))

    def test_selector_avoids_redundancy_and_keeps_canonical_order(self):
        options = {k:(None,None,v) for k,v in zip("ABCD",[["x"],["y","z"],["x"],["y"]])}
        self.assertEqual(coverage_selection(options),"A,B")
        self.assertEqual(coverage_selection({}),"NONE")

    def test_api_rules_no_llm_and_no_client_citations(self):
        with TestClient(main.app) as client, patch.object(main,"llm",None):
            req={"query":"Fever, productive cough","fictional_only":True}
            r=client.post("/api/search",json=req).json()["results"][0]
            self.assertEqual(r["alignment"][0]["relation"],"shared")
            payload=dict(req,selector="rules")
            response=client.post("/api/compare",json=payload)
            self.assertEqual(response.headers["Cache-Control"],"no-store")
            result=response.json()
            self.assertEqual(result["state"],"grounded")
            self.assertIsNone(result["model"])
            self.assertTrue(result["message"].startswith("Rule-based selection."))
            for c in result["citations"]:
                passages=client.get("/api/cases/"+c["case_id"]).json()["case"]["evidence"]
                self.assertIn((c["evidence_id"],c["text"]),[(p["id"],p["text"]) for p in passages])
            for fields in ({"selector":"injected"},{"citations":[]},{"fictional_only":False}):
                self.assertEqual(client.post("/api/compare",json={**payload,**fields}).status_code,422)

    def test_screened_live_only_even_when_model_unavailable(self):
        for consent in ("Written informed consent was obtained from the patient for publication of this case report.", ""):
            t=EvidenceTransport(front=oai("pmc_fm",consent=consent),full=oai(consent=consent))
            r=live_comparison(service(t),"a"*32,["11"],None,None)
            self.assertFalse(r["citations"])
            if not consent:
                self.assertEqual(r["observations"],[])
                continue
            report=r["observations"][0]
            self.assertEqual([f["relation"] for f in report["alignment"]],["shared","shared"])
            self.assertEqual(report["alignment"][0]["observed"][0]["evidence_id"],report["evidence"][0]["id"])
