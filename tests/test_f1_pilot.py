import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import zipfile
from pipelines.acquisition import f1_pilot as pilot


def fixture(license_href="https://creativecommons.org/licenses/by/4.0/",
            heading="Case presentation", sec_type="", pmcid="PMC123",
            article_type="case-report", extra_permissions="", permissions=None,
            body=None):
    if permissions is None:
        permissions = (
            f'<permissions><license xlink:href="{license_href}"/>'
            f'{extra_permissions}</permissions>'
        )
    if body is None:
        body = (f'<body><sec sec-type="{sec_type}"><title>{heading}</title>'
                '<p>Synthetic fixture, no patient information.</p></sec></body>')
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<!DOCTYPE pmc-articleset SYSTEM "fake.dtd">'
        '<pmc-articleset><article xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'article-type="{article_type}"><front><article-meta>'
        f'<article-id pub-id-type="pmc">{pmcid}</article-id>'
        f'{permissions}</article-meta></front>{body}</article></pmc-articleset>'
    ).encode()


class ParserTests(unittest.TestCase):
    def inspect(self, raw):
        return pilot.inspect_article("123", raw)

    def test_cc_by_candidate_not_approved(self):
        result = self.inspect(fixture())
        self.assertEqual(result["status"], "candidate")
        self.assertEqual(result["manual_review"], "pending")
        self.assertEqual(result["case_paragraph_count"], 1)
        self.assertNotIn("Synthetic fixture", json.dumps(result))

    def test_cc0(self):
        result = self.inspect(fixture(license_href="http://creativecommons.org/publicdomain/zero/1.0"))
        self.assertEqual(result["status"], "candidate")

    def test_license_in_extlink(self):
        result = self.inspect(fixture(permissions=(
            '<permissions><license><license-p>See '
            '<ext-link xlink:href="https://creativecommons.org/licenses/by/4.0/">license</ext-link>'
            '</license-p></license></permissions>')))
        self.assertEqual(result["status"], "candidate")

    def test_nc_rejected(self):
        self.assertEqual(self.inspect(fixture(license_href="https://creativecommons.org/licenses/by-nc/4.0/"))["reason"],
                         "unsupported_or_ambiguous_license")

    def test_spoofed_domain_rejected(self):
        self.assertIsNone(pilot.canonical_license("https://creativecommons.org.evil.example/licenses/by/4.0/"))

    def test_conflicting_licenses(self):
        result = self.inspect(fixture(extra_permissions='<license xlink:href="https://creativecommons.org/publicdomain/zero/1.0/"/>'))
        self.assertEqual(result["reason"], "conflicting_article_licenses")

    def test_missing_license(self):
        self.assertEqual(self.inspect(fixture(permissions=""))["reason"], "missing_article_license")

    def test_section_type(self):
        self.assertEqual(self.inspect(fixture(heading="Patient", sec_type="cases"))["status"], "candidate")

    def test_non_case_section(self):
        self.assertEqual(self.inspect(fixture(heading="Discussion of case reports"))["reason"], "no_nonempty_case_section")

    def test_missing_body(self):
        self.assertEqual(self.inspect(fixture(body=""))["reason"], "missing_body")

    def test_empty_case(self):
        self.assertEqual(self.inspect(fixture(body="<body><sec><title>Case report</title><p> </p></sec></body>"))["reason"],
                         "no_nonempty_case_section")

    def test_wrong_id(self):
        self.assertEqual(self.inspect(fixture(pmcid="PMC456"))["reason"], "pmcid_mismatch_or_missing")

    def test_retraction(self):
        self.assertEqual(self.inspect(fixture(article_type="retraction"))["reason"], "excluded_article_type")

    def test_malformed(self):
        self.assertEqual(self.inspect(b"<article>")["reason"], "invalid_xml")

    def test_entity_rejected(self):
        raw = b'<!DOCTYPE article [<!ENTITY x "example">]><article>&x;</article>'
        self.assertEqual(self.inspect(raw)["reason"], "unsafe_xml_entity_or_encoding")

    def test_numeric_pmcid(self):
        self.assertEqual(self.inspect(fixture(pmcid="123"))["status"], "candidate")


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.client = pilot.NCBIClient("dev@example.org")

    @patch.object(pilot.NCBIClient, "get")
    def test_search_valid(self, get):
        get.return_value = b'{"esearchresult":{"count":"30","idlist":["123","456"]}}'
        self.assertEqual(self.client.search(2)["uid_list"], ["123", "456"])

    @patch.object(pilot.NCBIClient, "get")
    def test_search_duplicate(self, get):
        get.return_value = b'{"esearchresult":{"count":"30","idlist":["123","123"]}}'
        with self.assertRaises(pilot.AcquisitionError):
            self.client.search(2)

    @patch.object(pilot.NCBIClient, "get")
    def test_search_warning(self, get):
        get.return_value = b'{"esearchresult":{"count":"30","idlist":["123"],"warninglist":{"phrasesignored":["wrong"]}}}'
        with self.assertRaises(pilot.AcquisitionError):
            self.client.search(1)

    @patch.object(pilot, "urlopen")
    def test_http_403_not_retried(self, open_url):
        open_url.side_effect = HTTPError("https://example.org", 403, "blocked", {}, io.BytesIO())
        with self.assertRaisesRegex(pilot.AcquisitionError, "http_403"):
            self.client.fetch("123")
        self.assertEqual(open_url.call_count, 1)

    @patch.object(pilot.time, "sleep")
    @patch.object(pilot, "urlopen")
    def test_429_retry(self, open_url, sleep):
        open_url.side_effect = [
            HTTPError("https://example.org", 429, "rate limited", {"Retry-After": "3"}, io.BytesIO()),
            io.BytesIO(b"<article/>"),
        ]
        self.assertEqual(self.client.fetch("123"), b"<article/>")
        self.assertEqual(open_url.call_count, 2)
        sleep.assert_any_call(3.0)

    def test_long_retry_after(self):
        with self.assertRaisesRegex(pilot.AcquisitionError, "retry_after_exceeds"):
            pilot.retry_wait("120", 1)


class FakeClient:
    def __init__(self, fail=None):
        self.fail = fail
        self.calls = []

    def search(self, limit):
        return {"uid_list": [str(n) for n in range(1, limit + 1)], "reported_hits": 50}

    def fetch(self, uid):
        self.calls.append(uid)
        if uid == self.fail:
            raise pilot.AcquisitionError("http_403")
        return fixture(pmcid=uid)


class PilotTests(unittest.TestCase):
    def test_checkpoints_no_narrative(self):
        with tempfile.TemporaryDirectory() as folder:
            result, archive = pilot.run_pilot(Path(folder) / "out", limit=6, client=FakeClient())
            self.assertEqual(result["automated_candidates"], 6)
            self.assertEqual(result["human_approved_cases"], 0)
            self.assertTrue(archive.with_name("casematch-f1-pilot-005.zip").exists())
            with zipfile.ZipFile(archive) as z:
                self.assertIsNone(z.testzip())
                self.assertNotIn(b"Synthetic fixture", z.read("payload/records.jsonl"))
                self.assertEqual(json.loads(z.read("payload/summary.json")), result)

    def test_blocked_preserves_partial(self):
        with tempfile.TemporaryDirectory() as folder:
            client = FakeClient(fail="3")
            result, archive = pilot.run_pilot(Path(folder) / "out", limit=6, client=client)
            self.assertEqual(client.calls, ["1", "2", "3"])
            self.assertEqual(result["unattempted_count"], 3)
            self.assertEqual(result["counts"]["fetch_failed"], 1)
            self.assertTrue(archive.exists())


if __name__ == "__main__":
    unittest.main()
