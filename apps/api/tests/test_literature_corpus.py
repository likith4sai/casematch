"""Synthetic schema fixtures only: no actual data release required for these tests."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from pydantic import ValidationError
from apps.api.corpus import Corpus, load_literature
from scripts.verify_artifacts import snapshot

def example():
    return {
        "release_id":"literature-preview-v1","kind":"literature_preview","cases":[{
            "id":"PMC000001","title":"Synthetic schema test","summary":"Fictional test text, not an actual article.","tags":["test"],
            "evidence":[{"id":"PMC000001-E1","section":"Test","text":"Fictional test content.","locator":"Test section"}],
            "source":{"pmcid":"PMC000001","pmid":"000001","doi":"10.9999/schema-test","article_title":"Synthetic schema test only",
                "authors":["Fictional Test Author"],"journal":"Test only","year":2026,"publisher_url":"https://link.springer.com/article/10.9999/schema-test",
                "license_url":"https://creativecommons.org/licenses/by/4.0/","consent_note":"Test placeholder","consent_locator":"Test section",
                "license_locator":"Test section","review_date":"2026-12-28","review_status":"source_screened_human_review_pending",
                "publication_status":"no_notice_found_in_available_sources","modification_notice":"Test data only","attribution_notice":"Test data only"}
        }]
    }

class LiteratureTests(unittest.TestCase):
    def test_schema_and_missing_provenance(self):
        data=example()
        self.assertEqual(Corpus.model_validate(data).cases[0].source.pmcid,"PMC000001")
        data["cases"][0].pop("source")
        with self.assertRaises(ValidationError): Corpus.model_validate(data)

    def test_reject_ineligible_license_and_arbitrary_url(self):
        for field,value in [("license_url","https://creativecommons.org/licenses/by-nc-nd/4.0/"),("publisher_url","https://example.com"),("review_status","approved")]:
            data=example()
            data["cases"][0]["source"][field]=value
            with self.subTest(field=field), self.assertRaises(ValidationError): Corpus.model_validate(data)

    def test_reject_missing_locator_and_mixed_modes(self):
        data=example()
        data["cases"][0]["evidence"][0].pop("locator")
        with self.assertRaises(ValidationError): Corpus.model_validate(data)
        data=example()
        data.update(release_id="fictional-v1",kind="fictional")
        with self.assertRaises(ValidationError): Corpus.model_validate(data)

    def test_duplicate_article_doi(self):
        data=example()
        other=copy.deepcopy(data["cases"][0])
        other["id"]="PMC000002"
        other["source"]["pmcid"]="PMC000002"
        other["source"]["pmid"]="000002"
        other["evidence"][0]["id"]="PMC000002-E1"
        data["cases"].append(other)
        with self.assertRaises(ValidationError): Corpus.model_validate(data)

    def test_manifest_missing_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with self.assertRaises(ValueError): load_literature(root)
            payload=root/"payload"
            payload.mkdir()
            cases=payload/"cases.json"
            cases.write_text(json.dumps(example()),encoding="utf-8")
            (root/"manifest.json").write_text(json.dumps(snapshot(payload)),encoding="utf-8")
            self.assertEqual(load_literature(root).kind,"literature_preview")
            cases.write_text("{}",encoding="utf-8")
            with self.assertRaises(ValueError): load_literature(root)

if __name__=="__main__": unittest.main()

class ExpandedLiteratureTests(unittest.TestCase):
    def test_v2_manifest_and_review_ledger(self):
        data=example()
        data["release_id"]="literature-preview-v2"
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            payload=root/"payload"
            payload.mkdir()
            (payload/"cases.json").write_text(json.dumps(data),encoding="utf-8")
            manifest=root/"manifest.json"
            manifest.write_text(json.dumps(snapshot(payload)),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"review ledger"):
                load_literature(root)
            ledger={"release":"literature-preview-v2","independent_human_approvals":0,"base_case_ids":[],
                    "newly_included":[{"pmcid":"PMC000001","state":"included_private_preview",
                    "review_status":"source_screened_human_review_pending","adult_single_case_screened":True,
                    "direct_patient_publication_consent_screened":True}]}
            (payload/"source-screen.json").write_text(json.dumps(ledger),encoding="utf-8")
            manifest.write_text(json.dumps(snapshot(payload)),encoding="utf-8")
            self.assertEqual(load_literature(root).release_id,"literature-preview-v2")
            ledger["newly_included"][0]["pmcid"]="PMC999999"
            (payload/"source-screen.json").write_text(json.dumps(ledger),encoding="utf-8")
            manifest.write_text(json.dumps(snapshot(payload)),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"differs from records"):
                load_literature(root)
