"""Manifest-verified fixture or private literature-preview corpus."""
import json
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scripts.verify_artifacts import verify

ROOT = Path(__file__).resolve().parent
LITERATURE_ROOT = ROOT.parents[1] / "data" / "casematch-literature-v1"
EXPANDED_LITERATURE_ROOT = ROOT.parents[1] / "data" / "casematch-literature-v2"

class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    pmcid: str = Field(pattern=r"^PMC[0-9]+$")
    pmid: str = Field(pattern=r"^[0-9]+$")
    doi: str = Field(pattern=r"^10\.[0-9]+/[A-Za-z0-9._;()/:-]+$")
    article_title: str = Field(min_length=1)
    authors: tuple[str, ...] = Field(min_length=1)
    journal: str = Field(min_length=1)
    year: int = Field(ge=1900, le=2100)
    publisher_url: str
    license_url: Literal["https://creativecommons.org/licenses/by/4.0/"]
    consent_note: str = Field(min_length=1)
    consent_locator: str = Field(min_length=1)
    license_locator: str = Field(min_length=1)
    review_date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    review_status: Literal["source_screened_human_review_pending"]
    publication_status: Literal["no_notice_found_in_available_sources"]
    modification_notice: str = Field(min_length=1)
    attribution_notice: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_link(self):
        if self.publisher_url != "https://link.springer.com/article/" + self.doi:
            raise ValueError("Unexpected publisher link")
        if any(not author.strip() for author in self.authors):
            raise ValueError("Missing author attribution")
        return self

class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^(?:FIC-[0-9]{3}|PMC[0-9]+)-E[0-9]+$")
    section: str = Field(min_length=1)
    text: str = Field(min_length=1)
    locator: str | None = None

class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^(?:FIC-[0-9]{3}|PMC[0-9]+)$")
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    tags: tuple[str, ...]
    evidence: tuple[Evidence, ...] = Field(min_length=1)
    source: Source | None = None

class Corpus(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    release_id: Literal["fictional-v1", "literature-preview-v1", "literature-preview-v2"]
    kind: Literal["fictional", "literature_preview"]
    cases: tuple[Case, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_ids(self):
        expected = {"fictional-v1"} if self.kind == "fictional" else {"literature-preview-v1", "literature-preview-v2"}
        if self.release_id not in expected:
            raise ValueError("Release ID and corpus kind differ")
        ids = [case.id for case in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate case IDs")
        evidence_ids, dois, pmids = set(), set(), set()
        for case in self.cases:
            if self.kind == "fictional":
                if not case.id.startswith("FIC-") or case.source is not None:
                    raise ValueError("Fictional corpus must not contain publication records")
            else:
                source = case.source
                if source is None or case.id != source.pmcid:
                    raise ValueError("Literature records require matching article provenance")
                if source.doi.lower() in dois or source.pmid in pmids:
                    raise ValueError("Duplicate article identifiers")
                dois.add(source.doi.lower())
                pmids.add(source.pmid)
            for passage in case.evidence:
                if not passage.id.startswith(case.id + "-E") or passage.id in evidence_ids:
                    raise ValueError("Invalid evidence identity")
                if self.kind == "literature_preview" and not (passage.locator or "").strip():
                    raise ValueError("Literature evidence must have a source locator")
                evidence_ids.add(passage.id)
        return self

def load_corpus(root: Path = ROOT) -> Corpus:
    verify(root / "fixtures", json.loads((root / "fixture_manifest.json").read_text(encoding="utf-8")))
    corpus = Corpus.model_validate_json((root / "fixtures" / "cases.json").read_text(encoding="utf-8"))
    if corpus.kind != "fictional":
        raise ValueError("Default corpus must be fictional")
    return corpus

def literature_root() -> Path:
    # Prefer the new installed version, but never fall back if it exists and is corrupt.
    return EXPANDED_LITERATURE_ROOT if EXPANDED_LITERATURE_ROOT.exists() else LITERATURE_ROOT

def load_literature(root: Path | None = None) -> Corpus:
    """Fail closed on missing/changed data; never silently substitute fictional cases."""
    root = root if root is not None else literature_root()
    if not (root / "manifest.json").is_file():
        raise ValueError("Private literature release missing. Install the Phase 2A local data package.")
    verify(root / "payload", json.loads((root / "manifest.json").read_text(encoding="utf-8")))
    corpus = Corpus.model_validate_json((root / "payload" / "cases.json").read_text(encoding="utf-8"))
    if corpus.kind != "literature_preview":
        raise ValueError("Expected private literature preview release")
    if corpus.release_id == "literature-preview-v2":
        ledger_path = root / "payload/source-screen.json"
        if not ledger_path.is_file():
            raise ValueError("Expanded corpus missing its review ledger")
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        included = ledger.get("newly_included", [])
        base_ids = ledger.get("base_case_ids", [])
        ids = list(base_ids) + [r["pmcid"] for r in included]
        if (ledger.get("release") != corpus.release_id or ledger.get("independent_human_approvals") != 0
            or len(ids) != len(set(ids)) or set(ids) != {c.id for c in corpus.cases}
            or any(r.get("state") != "included_private_preview" or r.get("review_status") != "source_screened_human_review_pending"
                   or not r.get("adult_single_case_screened") or not r.get("direct_patient_publication_consent_screened")
                   for r in included)):
            raise ValueError("Expanded corpus review ledger differs from records")
    return corpus
