"""Synthetic fixtures replicate audit structures, never published narratives."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from pipelines.acquisition import live_client, state
from pipelines.extraction import clinical_sections as ext

SYNTH = "SYNTHETIC_PRIVATE_TEST_ONLY"
BY = "https://creativecommons.org/licenses/by/4.0/"
BY3 = "https://creativecommons.org/licenses/by/3.0/"
CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"


def section(title="", content=None, sec_type=None, attrs=""):
    t = f'<title>{escape(title)}</title>' if title else ""
    a = f' sec-type="{escape(sec_type)}"' if sec_type is not None else ""
    p = f"<p>{SYNTH}</p>" if content is None else content
    return f"<sec{a}{attrs}>{t}{p}</sec>"


def article(uid=1, body=None, *, lang="en", kind="case-report",
            title="Synthetic case report", license_uri=BY, license_xml=None,
            meta_extra=""):
    lang_attr = f' xml:lang="{lang}"' if lang is not None else ""
    license_xml = license_xml if license_xml is not None else (
        f'<license xlink:href="{license_uri}"><license-p>Synthetic permission statement.</license-p></license>'
        if license_uri else ""
    )
    body = section("Case report") if body is None else body
    body = f"<body>{body}</body>" if body is not False else ""
    return (
        f'<article xmlns:xlink="http://www.w3.org/1999/xlink" article-type="{kind}"{lang_attr}>'
        f'<front><article-meta><article-id pub-id-type="pmc">{uid}</article-id>'
        f'<title-group><article-title>{escape(title)}</article-title></title-group>'
        f'<permissions>{license_xml}</permissions>{meta_extra}</article-meta></front>'
        f'{body}</article>'
    ).encode()


def fingerprint(raw):
    a = ET.fromstring(raw)
    a.tail = None
    canonical = ET.canonicalize(ET.tostring(a, encoding="unicode")).encode()
    return hashlib.sha256(canonical).hexdigest()


def batch(*articles):
    return b"<pmc-articleset>" + b"".join(articles) + b"</pmc-articleset>"


def extract(raw, uid=1):
    return ext.extract_batch(raw, {f"PMC{uid}": fingerprint(raw)})[0]


class ShapeTests(unittest.TestCase):
    def test_ten_audit_shapes(self):
        # Exact structural patterns + synthetic text/IDs, not source XML.
        examples = [
            (article(1, section("Observation", "<p>A</p>"*4)), "STRUCTURED_CANDIDATE", 4),
            (article(2, section("Methods and case presentation", "<p>B</p>"*3),
                     kind="review-article"), "STRUCTURED_CANDIDATE", 3),
            (article(3, section("Case presentation", "<p>C</p>"*2), kind="letter"),
             "STRUCTURED_CANDIDATE", 2),
            (article(4, section("Case report", "<p>D</p>"*3)), "STRUCTURED_CANDIDATE", 3),
            (article(5, section("Case presentations") + "".join(section(f"Case {i}") for i in range(1,6)),
                     title="Synthetic case report series", kind="brief-report"), "MULTI_CASE_HOLD", 0),
            (article(6, section("CASE REPORT", "<p>E</p>"*4), kind="article-commentary"),
             "STRUCTURED_CANDIDATE", 4),
            (article(7, "<p>A</p>" + section("", "<p>B</p>"*5, "opening-section"),
                     kind="letter"), "MANUAL_REVIEW_HOLD", 0),
            (article(8, "<p>C</p>"*6, lang="zh", license_uri=BY3), "OUT_OF_SCOPE", 0),
            (article(9, "<p>D</p>"*2, lang="zh", license_uri=BY3), "OUT_OF_SCOPE", 0),
            (article(10, "<p>E</p>"*4, lang="zh", license_uri=BY3), "OUT_OF_SCOPE", 0),
        ]
        counts = Counter()
        for start in (0,5):
            group = examples[start:start+5]
            hashes = {f"PMC{i+1}": fingerprint(examples[i][0])
                      for i in range(start,start+5)}
            result = ext.extract_batch(batch(*(x[0] for x in reversed(group))), hashes)
            for item, (_, status, length) in zip(result, group):
                self.assertEqual((item.status, len(item.paragraphs)), (status,length))
                self.assertFalse(item.release_approved)
                counts[item.status] += 1
        self.assertEqual(counts, {"STRUCTURED_CANDIDATE":5, "MULTI_CASE_HOLD":1,
                                 "MANUAL_REVIEW_HOLD":1, "OUT_OF_SCOPE":3})

    def test_named_heading_variations(self):
        for heading in ("CASE REPORT", "Case-presentation", "  Observation : ", "Methods and case presentation"):
            with self.subTest(heading=heading):
                self.assertEqual(extract(article(body=section(heading))).status, "STRUCTURED_CANDIDATE")

    def test_observation_requires_case_context(self):
        row = extract(article(body=section("Observation"), kind="research-article",
                              title="Synthetic observational study"))
        self.assertEqual(row.reason, "unstructured_or_unrecognized_case")

    def test_observation_with_semantic_case_type(self):
        row = extract(article(body=section("Observation", sec_type="cases"),
                              kind="research-article", title="Synthetic study"))
        self.assertEqual(row.status, "STRUCTURED_CANDIDATE")

    def test_semantic_type_with_no_heading(self):
        row = extract(article(body=section(sec_type="methods|cases")))
        self.assertEqual(row.section_rule, "jats_case_type")
        self.assertEqual(len(row.paragraphs), 1)

    def test_untitled_opening_section_does_not_select(self):
        row = extract(article(body="<p>Opening.</p>" + section(sec_type="opening-section"),
                              kind="letter"))
        self.assertEqual(row.reason, "unstructured_or_unrecognized_case")
        self.assertFalse(row.paragraphs)

    def test_missing_and_empty_body(self):
        self.assertEqual(extract(article(body=False)).reason, "missing_body")
        self.assertEqual(extract(article(body=section("Case report","<p> </p>"))).reason,
                         "no_nonempty_case_paragraphs")

    def test_multiple_separate_case_roots(self):
        row = extract(article(body=section("Case report")+section("Case presentation")))
        self.assertEqual(row.reason, "multiple_case_roots")
        self.assertFalse(row.paragraphs)

    def test_numbered_cases_with_title_or_label(self):
        for body in (section("Case 1: patient", "<p>A</p>"), section("Patient #2", "<p>A</p>"),
                     "<sec><label>Case II</label><title>Clinical presentation</title><p>A</p></sec>",
                     section("Case presentations")):
            with self.subTest(body=body):
                row = extract(article(body=body))
                self.assertEqual(row.status, "MULTI_CASE_HOLD")
                self.assertFalse(row.paragraphs)

    def test_series_title_even_with_one_heading(self):
        row = extract(article(title="A synthetic report of two cases"))
        self.assertEqual(row.reason, "series_title_signal")

    def test_title_multiple_patients_holds(self):
        for title in ("Synthetic report of two patients", "Synthetic report of 3 case reports"):
            with self.subTest(title=title):
                self.assertEqual(extract(article(title=title)).status, "MULTI_CASE_HOLD")

    def test_nested_order_and_no_duplicates(self):
        body = section("Introduction", "<p>intro</p>") + section(
            "Case report",
            "<p>first</p>" + section("Clinical findings", "<p>second</p>") +
            "<p>third</p>" + section("Case presentation", "<p>fourth</p>") +
            section("Discussion", "<p>ignored.</p>") + "<p>fifth</p>")
        row = extract(article(body=body))
        self.assertEqual([p.text for p in row.paragraphs], ["first","second","third","fourth","fifth"])
        self.assertEqual([p.path for p in row.paragraphs],
                         ["body/sec[2]/p[1]","body/sec[2]/sec[1]/p[1]",
                          "body/sec[2]/p[2]","body/sec[2]/sec[2]/p[1]","body/sec[2]/p[3]"])
        self.assertEqual(row.section_path,"body/sec[2]")

    def test_unknown_nested_content_holds_instead_of_partial(self):
        row = extract(article(body=section("Case report", "<p>First</p>"+section("Unrecognized label"))))
        self.assertEqual(row.reason, "unrecognized_nested_case_section")
        self.assertFalse(row.paragraphs)

    def test_nonclinical_ancestor_excluded(self):
        row = extract(article(body=section("Literature review and discussion",
                                           section("Case report"))))
        self.assertEqual(row.reason, "unstructured_or_unrecognized_case")

    def test_nonclinical_type_overrides_case_heading(self):
        row = extract(article(body=section("Case report", sec_type="discussion|cases")))
        self.assertEqual(row.reason, "unstructured_or_unrecognized_case")

    def test_exclude_embedded_media_and_inline_citations(self):
        body = section("Case presentation", '<p>A <italic>test</italic><xref ref-type="bibr">99</xref>'
                       '<fig><caption>FIG_TEXT</caption><sec><title>Case 1</title><p>FIG_CASE</p></sec></fig>'
                       '<table-wrap><caption>TABLE_TEXT</caption></table-wrap>'
                       '<fn>FOOTNOTE</fn><supplementary-material>SUPP</supplementary-material> done.</p>')
        row = extract(article(body=body))
        self.assertEqual([p.text for p in row.paragraphs], ["A test done."])

    def test_inline_punctuation_and_no_blank_paragraphs(self):
        row = extract(article(body=section("Case report","<p>  </p><p>A <italic>test</italic>.</p><p>C</p>")))
        self.assertEqual([p.text for p in row.paragraphs], ["A test.", "C"])
        self.assertEqual([p.path for p in row.paragraphs], ["body/sec[1]/p[2]", "body/sec[1]/p[3]"])

    def test_missing_language_held(self):
        self.assertEqual(extract(article(lang=None)).reason,"language_unverified")

    def test_english_subtag_and_non_english(self):
        self.assertEqual(extract(article(lang="en-US")).status,"STRUCTURED_CANDIDATE")
        self.assertEqual(extract(article(lang="zh-Hans")).status,"OUT_OF_SCOPE")

    def test_mixed_language_holds_without_partial_extraction(self):
        row = extract(article(body=section("Case report", '<p>A</p><p xml:lang="zh">B</p>')))
        self.assertEqual(row.reason,"mixed_language_paragraph")
        self.assertFalse(row.paragraphs)

    def test_selected_section_language_override(self):
        row = extract(article(body=section("Case report", attrs=' xml:lang="fr"')))
        self.assertEqual(row.reason,"mixed_language_paragraph")

    def test_cc0_and_ccby4(self):
        for uri in (BY,CC0):
            row = extract(article(license_uri=uri))
            self.assertEqual(row.license_uri,uri)
            self.assertEqual(row.status,"STRUCTURED_CANDIDATE")

    def test_unsupported_license_not_relaxed(self):
        for uri in (BY3, "https://creativecommons.org/licenses/by-nc/4.0/", None,
                    "https://creativecommons.org.evil.example/licenses/by/4.0/"):
            with self.subTest(uri=uri):
                row = extract(article(license_uri=uri))
                self.assertEqual(row.reason,"license_not_verified")
                self.assertFalse(row.paragraphs)

    def test_license_ref_format_remains_supported(self):
        xml = '<license><license_ref>https://creativecommons.org/licenses/by/4.0/</license_ref></license>'
        self.assertEqual(extract(article(license_xml=xml)).status,"STRUCTURED_CANDIDATE")

    def test_publication_notice_even_newly_recognized_section(self):
        row = extract(article(body=section("Observation"),
                              meta_extra='<related-article related-article-type="corrected-article"/>'))
        self.assertEqual(row.reason,"publication_notice_signal")
        self.assertFalse(row.paragraphs)

    def test_retraction_type_holds(self):
        self.assertEqual(extract(article(kind="retraction")).reason,"publication_notice_signal")


class IntegrityTests(unittest.TestCase):
    def test_valid_hash_required_and_no_tamper(self):
        raw = article()
        with self.assertRaisesRegex(ext.ExtractionError,"article_fingerprint_mismatch"):
            ext.extract_batch(raw, {"PMC1":"0"*64})
        with self.assertRaisesRegex(ext.ExtractionError,"article_fingerprint_mismatch"):
            ext.extract_batch(raw.replace(b"TEST_ONLY",b"CHANGED"), {"PMC1":fingerprint(raw)})

    def test_batch_fails_atomically_on_one_mismatch(self):
        a,b = article(1),article(2)
        with patch.object(ext,"_extract",wraps=ext._extract) as fn:
            with self.assertRaisesRegex(ext.ExtractionError,"article_fingerprint_mismatch"):
                ext.extract_batch(batch(a,b), {"PMC1":fingerprint(a),"PMC2":"0"*64})
            fn.assert_not_called()

    def test_missing_extra_duplicate_wrong_ids(self):
        a,b,c = article(1),article(2),article(3)
        hashes = {"PMC1":fingerprint(a),"PMC2":fingerprint(b)}
        for raw in [batch(a),batch(a,b,c),batch(a,a),batch(a,c),
                    b"<pmc-articleset>"+a+b+b"<error>synthetic</error></pmc-articleset>"]:
            with self.subTest(raw=raw[:20]),self.assertRaisesRegex(ext.ExtractionError,"invalid_or_unsafe_batch"):
                ext.extract_batch(raw,hashes)

    def test_malformed_and_unsafe_xml(self):
        for raw in (b"<article>",b'<!DOCTYPE article [<!ENTITY x "fixture">]><article>&x;</article>'):
            with self.subTest(raw=raw),self.assertRaisesRegex(ext.ExtractionError,"invalid_or_unsafe_batch"):
                ext.extract_batch(raw,{"PMC1":"0"*64})

    def test_input_bounds_and_mapping(self):
        raw = article()
        for hashes in ({}, {"PMC1":"invalid"}, {"PMC0":"0"*64},
                       {f"PMC{i}":"0"*64 for i in range(1,7)}, None):
            with self.subTest(hashes=hashes),self.assertRaises(ext.ExtractionError):
                ext.extract_batch(raw,hashes)
        with self.assertRaisesRegex(ext.ExtractionError,"invalid_batch_bytes"):
            ext.extract_batch(b"x"*(live_client.MAX_BYTES+1),{"PMC1":"0"*64})
        with self.assertRaisesRegex(ext.ExtractionError,"invalid_batch_bytes"):
            ext.extract_batch("not bytes",{"PMC1":"0"*64})

    def test_depth_limits_failure_not_truncation(self):
        body = section("Case report","<sec>"*65+"<p>A</p>"+"</sec>"*65)
        with self.assertRaisesRegex(ext.ExtractionError,"section_depth_limit"):
            extract(article(body=body))
        inline = section("Case report","<p>"+"<italic>"*65+"A"+"</italic>"*65+"</p>")
        with self.assertRaisesRegex(ext.ExtractionError,"inline_depth_limit"):
            extract(article(body=inline))

    def test_metadata_and_repr_never_include_narrative(self):
        raw = article()
        row = extract(raw)
        self.assertEqual(row.paragraphs[0].text,SYNTH)
        self.assertNotIn(SYNTH,repr(row))
        self.assertNotIn(SYNTH,repr(row.paragraphs))
        metadata = row.metadata()
        self.assertNotIn(SYNTH,json.dumps(metadata))
        self.assertNotIn("text",metadata["paragraphs"][0])
        self.assertEqual(metadata["paragraphs"][0]["text_sha256"],
                         hashlib.sha256(SYNTH.encode()).hexdigest())
        self.assertFalse(metadata["release_approved"])
        self.assertEqual(metadata["review_status"],"PENDING")

    def test_metadata_determinism_and_expected_order(self):
        a,b = article(1),article(2)
        hashes = {"PMC1":fingerprint(a),"PMC2":fingerprint(b)}
        first = ext.extract_batch(batch(b,a),hashes)
        second = ext.extract_batch(batch(a,b),hashes)
        self.assertEqual([r.metadata() for r in first],[r.metadata() for r in second])
        self.assertEqual([r.pmcid for r in first],["PMC1","PMC2"])
        self.assertEqual(first[0].metadata()["article_xml_sha256"],hashes["PMC1"])

    def test_source_fingerprints_unchanged(self):
        from pipelines.acquisition import live_state
        self.assertEqual(state.code_digest(),"29bd4b12c5651c8835fa6a1bd2502e9a1ba446314fede9e4b9ff15dd5d77d4af")
        self.assertEqual(live_state.code_digest(),"d40c589d78629ab56211ee0f31b420a086a8ce21fb686332ca97c1476e31354f")
