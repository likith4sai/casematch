"""Local-only assertion review and evaluation safeguards. No weights required."""
from types import SimpleNamespace as N
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from apps.api import main
from apps.api.offline_review import OfflineReview, requests
from apps.api.rag import comparison
from apps.api.retrieval import RetrievalEngine
from scripts.f3b_model import passage


def corpus(*rows):
    cases = [N(id=str(i), title="Synthetic", source=None,
               evidence=[N(id=f"{i}-E{j}", text=t, section="Observation", locator=None)
                         for j, t in enumerate(parts, 1)]) for i, parts in enumerate(rows)]
    return N(cases=cases, kind="fictional", release_id="synthetic")


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.query = "Hearing loss. No vertigo."
        self.corpus = corpus(["Hearing impairment.", "Spinning sensation."],
                             ["Hearing loss."], ["Denied vertigo."],
                             ["Hearing loss. Vertigo was absent."])
        self.review = OfflineReview(self.corpus)
        self.ranked = [(0,4),(1,3),(2,2),(3,1)]

    def test_explicit_alternative_and_source_identity(self):
        ordered, flags = self.review.apply(self.query, self.ranked, "hybrid")
        self.assertEqual([i for i,_ in ordered], [3,0,1,2])
        self.assertEqual(flags, {0:[{"concept":"vertigo","requested":"absent",
                                     "observed":"present","evidence_ids":["0-E2"]}]})
        self.assertEqual(self.ranked[0], (0,4))
        self.assertEqual(self.review.apply("No cough.",self.ranked,"hybrid")[1], {})

    def test_silence_or_partial_anchor_does_not_displace_a_case(self):
        subset = self.ranked[:3]
        self.assertEqual(self.review.apply(self.query, subset, "hybrid")[0], subset)
        for method in ("bm25","semantic"):
            ordered, flags = self.review.apply(self.query, self.ranked, method)
            self.assertEqual(ordered,self.ranked)
            self.assertIn(0,flags)

    def test_uncertain_family_prior_and_mixed_are_not_query_facts(self):
        for text in ("Possible vertigo.", "History of vertigo.", "Father had vertigo.",
                     "Vertigo. No vertigo.", "MRI planned.", "History of migraine."):
            self.assertEqual(requests(text),{},text)

    def test_opposite_elsewhere_blocks_retrieved_case_before_llm(self):
        model = Mock()
        one = corpus(["Hearing impairment.", "Spinning sensation."])
        engine = RetrievalEngine(["Hearing loss and vertigo"])
        result = comparison(self.query, "bm25", engine, one, model, review=OfflineReview(one))
        self.assertEqual(result["state"],"abstained")
        self.assertEqual(result["citations"],[])
        model.select.assert_not_called()

    def test_only_compatible_case_can_supply_a_citation(self):
        model = Mock()
        model.select.return_value = "A"
        engine = RetrievalEngine(["Hearing loss and vertigo"]*4)
        result = comparison(self.query,"bm25",engine,self.corpus,model,review=self.review)
        self.assertEqual(result["state"],"grounded")
        self.assertNotEqual(result["citations"][0]["case_id"],"0")
        self.assertNotIn("Spinning sensation.", model.select.call_args.args[0])

    def test_api_flags_and_fictional_consent(self):
        with TestClient(main.app) as client:
            args = {"query":"No fever. Productive cough.","fictional_only":True}
            r=client.post("/api/search",json=args)
            self.assertEqual(r.headers["cache-control"],"no-store")
            hit = next(x for x in r.json()["results"] if x["id"]=="FIC-002")
            self.assertEqual(hit["conflicts"][0]["evidence_ids"],["FIC-002-E1"])
            with patch.object(main.offline_review, "apply") as review:
                self.assertEqual(client.post("/api/search",json=dict(args,fictional_only=False)).status_code,422)
                review.assert_not_called()

    def test_medcpt_passage_preference_and_tie(self):
        text = "x "*80 + "fever"
        offsets = [(i*2,i*2+1) for i in range(80)] + [(160,165)]
        start = passage(text, offsets, {"fever"}, 48)
        self.assertTrue(start <= 80 < start+48)
        self.assertEqual(passage(text, offsets, {"missing"}, 48),0)
