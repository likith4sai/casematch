"""Synthetic invariants only. No model, research records or network access required."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from apps.api.retrieval import BM25
from scripts.f3a import DEPTH, PLAN, FOLLOW_UP_NAMES, fuse, lead_pools, load, save, selected
from scripts.f3a_bge import aggregate, windows
from scripts.f3a_candidates import expansion, interleave, lexical_scores, passages, pool_passages, top
from scripts.summarize_f3a import paired, scored, validate


class RetrievalProtocol(unittest.TestCase):
    def test_f2_consistent_positive_only(self):
        self.assertIn("dyspnea", expansion("Shortness of breath. No vomiting."))
        for prefix in ("No ", "History of ", "Possible ", "Father had "):
            self.assertEqual(expansion(prefix + "vomiting."), set())
        self.assertEqual(expansion("Vomiting. Denies vomiting."), set())
        self.assertEqual(expansion("No hearing loss. MRI planned. No vertigo."), set())
        self.assertNotIn("vomiting", expansion("Vomiting."))

    def test_word_windows_retain_late_terms_and_overlap(self):
        text = " ".join(str(i) for i in range(331))
        chunks = [s.split() for s in passages(text)]
        self.assertEqual([len(s) for s in chunks], [180, 180, 31])
        self.assertEqual(chunks[0][-30:], chunks[1][:30])
        self.assertEqual(set(text.split()), set().union(*chunks))
        self.assertEqual(chunks[-1][-1], "330")

    def test_model_budget_and_wordpiece_continuation(self):
        for n in (1, 510, 511, 957, 1201):
            offsets = [(i*2, i*2+1) for i in range(n)]
            if n > 510:
                offsets[446] = (891,893)  # continuation at the naive window start
            spans = list(windows(offsets, PLAN["bge_window_tokens"], PLAN["bge_overlap_tokens"]))
            self.assertTrue(all(b-a <= 510 for a,b in spans))
            self.assertEqual(set().union(*(range(a,b) for a,b in spans)), set(range(n)))
            if n > 510:
                self.assertEqual(spans[1][0],445)
            else:
                self.assertEqual(spans, [(0,n)])

    def test_bge_document_aggregation(self):
        self.assertEqual(aggregate([.1, .5, .75]), (.75,.625))
        self.assertEqual(aggregate([-.5]), (-.5,-.5))

    def test_fusion_and_interleaving(self):
        self.assertEqual(fuse([1,0], [0,1]), [0,1])
        self.assertEqual(interleave([0,1,2], [0,3,4]), [0,1,3,2,4])
        self.assertEqual(fuse([7,3,4], [3,6,1])[0], 3)

    def test_exclude_siblings_duplicate_and_unknown_before_scoring(self):
        valid = {"PMC1_2", "PMC2_3", "PMC3_1"}
        for order in (["PMC1_2", "PMC2_3"], ["PMC2_3"]*2, ["PMC2_3", "PMC4_9"], ["PMC3_1"]):
            with self.assertRaises(ValueError):
                validate(order, "q_PMC1", valid, 2)

    def test_only_requested_rows_are_decoded(self):
        with tempfile.TemporaryDirectory() as folder, patch("scripts.f3a.DATA", Path(folder)):
            path = Path(folder)/"query.jsonl"
            path.write_text('{"id": "q_PMC123", invalid}\n' + json.dumps({"id":"q_PMC12"}))
            self.assertEqual(list(selected(path.name, "id", ["q_PMC12"])), [{"id":"q_PMC12"}])

    def test_budget_comparison(self):
        first = scored(list(range(100)), {0,19,20,100})
        last = scored(list(range(101,201)), {0,19,20,100})
        self.assertEqual([first["recall10"],first["recall20"],first["recall100"]], [.25,.5,.75])
        self.assertEqual(paired([first,last],[last,last],"hit20"),
                         {"wins":1,"ties":1,"losses":0,"delta":.5})

    def test_combination_requires_the_observed_candidate_order(self):
        with self.assertRaisesRegex(ValueError, "Candidate order changed"):
            lead_pools(["q"], {"orders":{"q":{"rrf_bm25_lsa":["x","y"]}}})
        self.assertEqual(FOLLOW_UP_NAMES["bm25"], "candidate_rrf")

    def test_private_checkpoint_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/"order.json"
            save(p, {"rank":[0,1]})
            self.assertEqual(load(p), {"rank":[0,1]})
            with self.assertRaises(FileExistsError):
                save(p, {})
            p.write_bytes(b"{}")
            with self.assertRaises(ValueError):
                load(p)


@unittest.skipUnless(importlib.util.find_spec("numpy"), "Optional evaluation dependency")
class NumericInvariants(unittest.TestCase):
    def test_weighted_bm25_parity(self):
        documents = ["emesis", "vomiting", "vomiting and emesis", "cough"]
        query = "vomiting"
        a, b = lexical_scores(documents,[query],[expansion(query)])
        old = BM25(documents)
        for i in range(len(documents)):
            self.assertAlmostEqual(a[i,0],dict(old.rank(query)).get(i,0))
            self.assertAlmostEqual(b[i,0],a[i,0]+.35*dict(old.rank("emesis")).get(i,0))

    def test_one_result_per_document(self):
        import numpy as np
        x = np.array([[-.4],[.6],[.8],[.3],[.1]])
        peak, mean = pool_passages(x, [1,3,1])
        np.testing.assert_allclose(peak[:,0],[-.4,.8,.1])
        np.testing.assert_allclose(mean[:,0],[-.4,.7,.1])
        with self.assertRaises(ValueError):
            pool_passages(x,[2,2])

    def test_pre_cutoff_filter_and_stable_ties(self):
        import numpy as np
        ids = ["PMC7_1","PMC7_2"] + [f"PMC{100+i}_1" for i in range(DEPTH)]
        self.assertEqual(top(np.ones(len(ids)),ids,"q_PMC7"), list(range(2, DEPTH+2)))
