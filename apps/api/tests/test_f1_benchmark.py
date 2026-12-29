"""Synthetic benchmark invariants. No weights or dataset needed."""
import math
import unittest

from scripts.evaluate_f1 import judgments, metrics, other_reports, partition


class FoundationTests(unittest.TestCase):
    def test_multi_positive_metrics_and_short_lists(self):
        row = metrics(["x", "b", "a"], {"a", "b", "c"})
        self.assertEqual(row["hit1"], 0)
        self.assertEqual(row["recall10"], 2/3)
        self.assertEqual(row["mrr10"], .5)
        self.assertAlmostEqual(row["ndcg10"], (1/math.log2(3)+.5)/(1+1/math.log2(3)+.5))
        self.assertFalse(any(metrics([], {"a"}).values()))
        self.assertFalse(any(metrics(list(range(11)), {10}).values()))
        with self.assertRaises(ValueError):
            metrics(["a", "a"], {"a"})
        with self.assertRaises(ValueError):
            metrics([], set())

    def test_same_article_excludes_all_siblings_only(self):
        self.assertEqual(other_reports("q_PMC12", ["PMC12_1", "PMC123_2", "PMC12_3"]), ["PMC123_2"])

    def test_grouping_is_transitive_and_order_independent(self):
        q = {f"q_PMC{i}": {"answer": str(i)} for i in range(40)}
        refs = {k: {f"PMC{100+i}_1"} for i,k in enumerate(q)}
        refs["q_PMC1"] = {"PMC100_2"}
        refs["q_PMC2"] = {"PMC1_1"}
        q["q_PMC3"]["answer"] = "  2 "
        split = partition(q, refs)
        self.assertEqual(split, partition(dict(reversed(list(q.items()))), refs))
        self.assertEqual(split["groups"], 37)
        dev, test = map(set, (split["development"], split["test"]))
        self.assertFalse(dev & test)
        self.assertEqual(dev | test, set(q))
        self.assertIn(len(dev & set(list(q)[:4])), [0,4])

    def test_inconsistent_labels_fail(self):
        q = {"q": {"doc_id": ["d"]}}
        row = {"q_id": "q", "p_id": "d", "score": 1}
        self.assertEqual(judgments(q, {"d"}, [row]), {"q":{"d"}})
        for rows in ([], [row,row], [dict(row, score=0)], [dict(row, p_id="x")],
                     [dict(row, q_id="missing")], [dict(row, score=True)]):
            with self.assertRaises(ValueError):
                judgments(q, {"d", "x"}, rows)
