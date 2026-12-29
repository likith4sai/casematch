"""Checks of evaluation bookkeeping. No inference or external benchmark needed."""
import random
import unittest
from scripts.summarize_f5 import connected_groups, interval, validate

class F5Tests(unittest.TestCase):
    def test_group_transitivity_with_answer_and_parent_links(self):
        queries={"q_PMC1":{"answer":"a"},"q_PMC2":{"answer":"b"},
                 "q_PMC3":{"answer":" B "},"q_PMC4":{"answer":"c"}}
        labels={"q_PMC1":{"PMC8_1"},"q_PMC2":{"PMC8_2"},
                "q_PMC3":{"PMC9_1"},"q_PMC4":{"PMC10_1"}}
        self.assertEqual(connected_groups(queries,labels),
                         [["q_PMC1","q_PMC2","q_PMC3"],["q_PMC4"]])

    def test_bootstrap_preserves_group_and_query_weights(self):
        self.assertEqual(interval([0.0,1.0,1.0],[[0,1,2]],random.Random(42),1000),
                         [0.666667,0.666667])
        self.assertEqual(interval([0.25,0.25],[[0],[1]],random.Random(42),1000),
                         [0.25,0.25])
        groups=[[0,1],[2]]
        self.assertEqual(interval([0.,0.,1.],groups,random.Random(42),1000),[0.,1.])

    def test_shortlist_rejects_same_article_duplicate_or_unknown(self):
        ids={"PMC1_1","PMC2_1","PMC3_1"}
        validate(["PMC2_1","PMC3_1"],"q_PMC1",ids,2)
        for order in (["PMC1_1","PMC3_1"],["PMC2_1","PMC2_1"],["PMC2_1","PMC9_1"]):
            with self.assertRaises(ValueError):
                validate(order,"q_PMC1",ids,2)
