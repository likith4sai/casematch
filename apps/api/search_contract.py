"""Shared, bounded search input and evidence response formatting."""
import asyncio
from typing import Literal
from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from .retrieval import tokenize
from .alignment import align, features_by_name

LABELS = {"bm25":"BM25", "semantic":"BGE semantic", "hybrid":"Hybrid (BM25 + BGE)"}
DISPLAY_LIMIT = 8

class SearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    query: str = Field(min_length=3, max_length=400)
    fictional_only: bool
    method: Literal["bm25", "semantic", "hybrid"] = "bm25"

    @field_validator("query")
    @classmethod
    def valid_query(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3 or not tokenize(value):
            raise ValueError("Enter descriptive search terms.")
        return value

async def read_json_body(request: Request, limit=8192):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Use JSON for searches.")
    body = bytearray()
    try:
        async with asyncio.timeout(15):
            async for chunk in request.stream():
                if len(body) + len(chunk) > limit:
                    raise HTTPException(413, "Request is too large.")
                body.extend(chunk)
    except TimeoutError:
        raise HTTPException(408, "Request body timed out.") from None
    return body


def format_search(query, corpus, engine, offline_review):
    results = []
    terms = set(tokenize(query.query))
    ranked, effective, warning = engine.search(query.query, query.method)
    ranked, alerts = offline_review.apply(query.query, ranked, effective)
    candidate_count = len(ranked)
    ranked = ranked[:DISPLAY_LIMIT]
    if corpus.kind != "private_workspace" and ranked and effective != "bm25" and not any(terms.intersection(engine.terms[i]) for i, _ in ranked):
        warning = "No keyword overlap. These are semantic candidates and may be unrelated."
    wanted = features_by_name(query.query)
    for rank, (i, _) in enumerate(ranked, 1):
        case = corpus.cases[i]
        results.append({"rank": rank, "id": case.id, "title": case.title, "summary": case.summary,
                        "tags": case.tags, "conflicts": alerts.get(i, []),
                        "matched_terms": sorted(terms.intersection(engine.terms[i])),
                        "alignment": align(wanted, case.evidence),
                        "evidence_ids": [p.id for p in case.evidence],
                        **({"source": case.source.model_dump()} if case.source else {})})
    return {"release_id": corpus.release_id, "corpus_kind": corpus.kind, "retrieval":LABELS[effective],
            "requested_method":query.method, "effective_method":effective, "warning":warning, "candidate_count":candidate_count, "results": results}

