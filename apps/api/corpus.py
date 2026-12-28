"""Load only manifest-verified fictional evidence in Phase 1B."""
import json
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scripts.verify_artifacts import verify

ROOT = Path(__file__).resolve().parent

class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^FIC-[0-9]{3}-E[0-9]+$")
    section: str = Field(min_length=1)
    text: str = Field(min_length=1)

class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^FIC-[0-9]{3}$")
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    tags: tuple[str, ...]
    evidence: tuple[Evidence, ...] = Field(min_length=1)

class Corpus(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    release_id: Literal["fictional-v1"]
    kind: Literal["fictional"]
    cases: tuple[Case, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_ids(self):
        ids = [case.id for case in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate fixture case IDs")
        evidence_ids = set()
        for case in self.cases:
            for passage in case.evidence:
                if not passage.id.startswith(case.id + "-E") or passage.id in evidence_ids:
                    raise ValueError("Invalid fixture evidence identity")
                evidence_ids.add(passage.id)
        return self

def load_corpus(root: Path = ROOT) -> Corpus:
    verify(root / "fixtures", json.loads((root / "fixture_manifest.json").read_text(encoding="utf-8")))
    return Corpus.model_validate_json((root / "fixtures" / "cases.json").read_text(encoding="utf-8"))
