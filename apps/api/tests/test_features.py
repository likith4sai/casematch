"""F2 acceptance checks, separate from the ranking and challenge fixtures."""
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

from apps.api.features import extract
from apps.api import main


class FeatureTests(unittest.TestCase):
    def test_source_spans_and_units(self):
        text = "📝  Sudden left-sided hearing    loss for  twelve hours; no fever."
        hearing, fever = extract(text)
        self.assertEqual(hearing["span"]["text"], "hearing    loss")
        self.assertEqual(hearing["onset"]["text"], "Sudden")
        self.assertEqual(hearing["side"]["text"], "left-sided")
        self.assertEqual((hearing["duration"]["value"],hearing["duration"]["unit"]), (12,"hour"))
        for row in (hearing, fever):
            for item in row.values():
                if isinstance(item,dict):
                    self.assertEqual(item["text"],text[item["start"]:item["end"]])
        self.assertEqual(fever["cue"]["text"], "no")
        self.assertNotIn("duration",fever)

    def test_context_boundaries(self):
        text = "Family history of asthma, patient reports wheezing. Possible fever, no cough."
        self.assertEqual([x["state"] for x in extract(text)],["other","present","uncertain","absent"])

    def test_distinct_mentions_no_inferred_absence(self):
        items = extract("Past medical history of asthma. Possible asthma. No history of rash.")
        self.assertEqual([x["state"] for x in items],["historical","uncertain","historical_absent"])
        self.assertEqual(extract("Nothing listed here."),[])

    def test_scoped_duration_and_no_diagnostic_claim(self):
        items = extract("Left arm weakness for 7 mins and right hearing loss for 4 hrs.")
        self.assertEqual([(x["side"]["text"],x["duration"]["value"],x["duration"]["unit"])
                          for x in items],[("Left",7,"minute"),("right",4,"hour")])

    def test_investigation_vs_finding_and_longest_span(self):
        rows = extract("CT angiography was ordered to rule out pulmonary embolism. "
                       "Blood culture was negative. MRI was not done.")
        self.assertEqual([(r["concept"],r["state"]) for r in rows], [
            ("ct angiography","planned"),("pulmonary embolism","uncertain"),
            ("blood culture","performed"),("mri","not_performed")])

    def test_no_overlap_or_substrings(self):
        self.assertEqual([x["concept"] for x in extract("Non-productive cough; near syncope.")],
                         ["dry cough","presyncope"])
        self.assertEqual(extract("Coffee, armchair, contract."), [])

    def test_feature_api_private_and_isolated(self):
        payload = {"query":"   ExampleToken no dizziness   ", "fictional_only":True}
        with TestClient(main.app,client=("127.0.0.1",5555)) as client, \
                patch.object(main.engine,"search",side_effect=AssertionError), \
                patch.object(main,"live_service") as live:
            resp = client.post("/api/features",json=payload)
            self.assertEqual(resp.status_code,200)
            self.assertEqual(resp.headers["Cache-Control"],"no-store")
            self.assertNotIn("ExampleToken",resp.text)
            self.assertEqual(resp.json()["features"][0]["state"],"absent")
            self.assertEqual(resp.json()["features"][0]["span"]["start"],16)
            for invalid in (dict(payload, fictional_only=False),dict(payload, query="x"*401),
                            dict(payload, remote_ok=True)):
                r = client.post("/api/features",json=invalid)
                self.assertEqual(r.status_code,422)
                self.assertNotIn("ExampleToken",r.text)
            self.assertEqual(client.post("/api/features",json=payload,
                headers={"origin":"https://example.org"}).status_code,403)
            self.assertFalse(live.mock_calls)
        with TestClient(main.app,client=("198.51.100.2",1234)) as client:
            self.assertEqual(client.post("/api/features",json=payload).status_code,403)
