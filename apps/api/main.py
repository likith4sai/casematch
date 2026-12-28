"""CaseMatch local lexical and optional semantic retrieval API."""
from pathlib import Path
import os
import re
from typing import Literal


from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool

from .corpus import load_corpus, load_literature
from .retrieval import RetrievalEngine, case_documents, tokenize
from .live import LiveService, ProviderError, concepts
from .live_evidence import live_comparison, MAX_ARTICLES

mode = os.environ.get("CASEMATCH_CORPUS", "fictional")
if mode not in {"fictional", "literature_preview"}:
    raise ValueError("Unrecognized CaseMatch corpus mode")
corpus = load_literature() if mode == "literature_preview" else load_corpus()
cases = {case.id: case for case in corpus.cases}
documents = case_documents(corpus)
dense = None
semantic_state = "disabled"
if os.environ.get("CASEMATCH_SEMANTIC") == "1":
    try:
        from .semantic import DenseIndex
        dense = DenseIndex(documents)
        semantic_state = "ready"
    except Exception as error:
        semantic_state = "unavailable"
        print(f"Semantic initialization unavailable ({type(error).__name__}); BM25 remains available.", flush=True)
engine = RetrievalEngine(documents, dense, hybrid_guard=corpus.release_id == "literature-preview-v2")
DISPLAY_LIMIT = 8
live_enabled = os.environ.get("CASEMATCH_LIVE") == "1"
live_service = LiveService() if live_enabled else None
llm = None
if os.environ.get("CASEMATCH_RAG") == "1":
    try:
        from .local_llm import LocalLLM
        llm = LocalLLM()
    except Exception as error:
        print(f"Generation unavailable ({type(error).__name__}); retrieval remains available.", flush=True)
from .rag import comparison
from .local_llm import MODEL_NAME
LABELS = {"bm25":"BM25", "semantic":"BGE semantic", "hybrid":"Hybrid (BM25 + BGE)"}
app = FastAPI(title="CaseMatch local research prototype", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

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

# Production build serves only same-origin JS/CSS; no third-party resources.
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; "
       "img-src 'self'; font-src 'self'; connect-src 'self'; "
       "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")

@app.middleware("http")
async def release_protections(request: Request, call_next):
    api_request = request.url.path.startswith("/api/")
    origin = request.headers.get("origin")
    expected_origin = f"{request.url.scheme}://{request.url.netloc}"
    # Originless local CLI clients remain supported. Browser cross-origin access is
    # rejected even if a request would otherwise pass its input/consent checks.
    if (corpus.kind == "literature_preview" or live_enabled) and (
        request.client is None or request.client.host not in {"127.0.0.1", "::1"}
    ):
        response = JSONResponse({"detail": "This search mode is local-only."}, status_code=403)
    elif api_request and (
        (origin is not None and origin != expected_origin)
        or request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}
    ):
        response = JSONResponse({"detail": "Cross-origin API requests are not allowed."}, status_code=403)
    else:
        response = await call_next(request)
    if api_request or response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response

@app.get("/api/status")
def status():
    return {"release_id": corpus.release_id, "corpus_kind": corpus.kind, "case_count": len(cases),
            "retrieval": LABELS["hybrid" if dense is not None else "bm25"], "generation": "ready" if llm is not None else "unavailable",
            "generation_model": MODEL_NAME if llm is not None else None,
            "semantic_state": semantic_state, "available_methods": ["bm25", "semantic", "hybrid"] if dense is not None else ["bm25"],
            "embedding_model": "BAAI/bge-small-en-v1.5" if dense is not None else None, "live_enabled": live_enabled}

class LiveInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    keywords: str = Field(min_length=3, max_length=120)
    fictional_only: bool
    remote_ok: bool
    method: Literal["bm25", "semantic", "hybrid"] = "bm25"


async def read_json_body(request: Request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Use JSON for searches.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 8192:
            raise HTTPException(413, "Search request is too large.")
    return body


async def read_search(request: Request):
    body = await read_json_body(request)
    try:
        query = SearchInput.model_validate_json(body)
        if query.fictional_only is not True:
            raise ValueError("Explicit confirmation required")
    except (ValidationError, ValueError):
        # Never echo submitted descriptions in errors.
        raise HTTPException(422, "Enter 3–400 descriptive characters and confirm fictional, non-identifying input.") from None
    return query

@app.post("/api/search")
async def search(request: Request):
    query = await read_search(request)
    results = []
    terms = set(tokenize(query.query))
    ranked, effective, warning = await run_in_threadpool(engine.search, query.query, query.method)
    candidate_count = len(ranked)
    ranked = ranked[:DISPLAY_LIMIT]
    if ranked and effective != "bm25" and not any(terms.intersection(engine.terms[i]) for i, _ in ranked):
        warning = "No keyword overlap. These are semantic candidates and may be unrelated."
    for rank, (i, _) in enumerate(ranked, 1):
        case = corpus.cases[i]
        results.append({"rank": rank, "id": case.id, "title": case.title, "summary": case.summary,
                        "tags": case.tags,
                        "matched_terms": sorted(terms.intersection(engine.terms[i])),
                        "evidence_ids": [p.id for p in case.evidence],
                        **({"source": case.source.model_dump()} if case.source else {})})
    return {"release_id": corpus.release_id, "corpus_kind": corpus.kind, "retrieval":LABELS[effective],
            "requested_method":query.method, "effective_method":effective, "warning":warning, "candidate_count":candidate_count, "results": results}

@app.post("/api/live/search")
async def live_search(request: Request):
    if not live_enabled or live_service is None:
        raise HTTPException(403, "Live discovery is disabled. Start with --live to opt in.")
    body = await read_json_body(request)
    try:
        query = LiveInput.model_validate_json(body)
        if query.fictional_only is not True or query.remote_ok is not True:
            raise ValueError("Explicit confirmation required")
        groups = concepts(query.keywords)
    except (ValidationError, ValueError):
        raise HTTPException(422, "Use 1–4 comma-separated clinical keyword phrases (1–5 words each), no identifying information or search operators. Confirm remote search.") from None
    try:
        return await run_in_threadpool(live_service.search, groups, query.method, dense)
    except ProviderError as error:
        if error.code == "busy":
            raise HTTPException(429, "Another live search is running. Wait for it to finish.") from None
        raise HTTPException(503, "Live discovery unavailable. Offline search remains available.") from None


class LiveCompareInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    search_id: str = Field(min_length=32, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    pmids: list[str] = Field(min_length=1, max_length=MAX_ARTICLES)
    preview_ok: bool


@app.post("/api/live/compare")
async def compare_live(request: Request):
    if not live_enabled or live_service is None:
        raise HTTPException(403, "Live discovery is disabled. Start with --live to opt in.")
    body = await read_json_body(request)
    try:
        query = LiveCompareInput.model_validate_json(body)
        if query.preview_ok is not True or any(not re.fullmatch(r"[1-9][0-9]{0,11}", p) for p in query.pmids):
            raise ValueError("Explicit confirmation and valid PMID selection required")
    except (ValidationError, ValueError):
        raise HTTPException(422, "Choose one or two returned publications and confirm private evidence screening.") from None
    try:
        return await run_in_threadpool(live_comparison, live_service, query.search_id, query.pmids, dense, llm)
    except ProviderError as error:
        if error.code == "busy":
            raise HTTPException(429, "Live retrieval is busy. Wait for it to finish.") from None
        if error.code == "expired":
            raise HTTPException(409, "Search context expired or replaced. Run a new live search.") from None
        if error.code == "invalid_selection":
            raise HTTPException(422, "Choose only distinct reports from the current search results.") from None
        raise HTTPException(503, "Evidence retrieval unavailable. Publication links remain available.") from None


@app.post("/api/compare")
async def compare(request: Request):
    query = await read_search(request)
    return await run_in_threadpool(comparison, query.query, query.method, engine, corpus, llm)

@app.get("/api/cases/{case_id}")
def get_case(case_id: str):
    case = cases.get(case_id)
    if not case:
        raise HTTPException(404, "Case not found.")
    return {"release_id": corpus.release_id, "corpus_kind": corpus.kind, "case": case.model_dump(exclude_none=True)}

WEB = Path(__file__).resolve().parents[1] / "web" / "dist"
if WEB.is_dir():
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
else:
    @app.get("/", response_class=HTMLResponse)
    def setup():
        return "<h1>CaseMatch frontend not built</h1><p>Run python scripts/run_local.py --setup from the repository root.</p>"
