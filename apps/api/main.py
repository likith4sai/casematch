"""CaseMatch local lexical and optional semantic retrieval API."""
import asyncio
from contextlib import asynccontextmanager, suppress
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
from .features import extract
from .alignment import align, features_by_name
from .offline_review import OfflineReview
from .retrieval import RetrievalEngine, case_documents, tokenize
from .live import LiveService, ProviderError, concepts
from .live_evidence import live_comparison, MAX_ARTICLES
from .private_access import IDLE_SECONDS
from .private_workspace import (PrivateWorkspace, LocalCorpus, WorkspaceError,
                                Mutation, ImportInput, RemoveInput, MAX_BODY)

mode = os.environ.get("CASEMATCH_CORPUS", "fictional")
private_mode = mode == "private_workspace"
if private_mode and (os.environ.get("CASEMATCH_LIVE") == "1" or os.environ.get("CASEMATCH_RAG") == "1"):
    raise ValueError("Private workspace cannot run alongside live discovery or generation.")
if mode not in {"fictional", "literature_preview", "private_workspace"}:
    raise ValueError("Unrecognized CaseMatch corpus mode")
corpus = LocalCorpus(()) if private_mode else (load_literature() if mode == "literature_preview" else load_corpus())
cases = {case.id: case for case in corpus.cases}
documents = case_documents(corpus)
dense = None
semantic_state = "disabled"
if os.environ.get("CASEMATCH_SEMANTIC") == "1":
    try:
        import onnxruntime as ort
        ort.disable_telemetry_events()
        from .semantic import DenseIndex
        dense = DenseIndex(documents or ["index initialization"])
        semantic_state = "ready"
    except Exception as error:
        semantic_state = "unavailable"
        print(f"Semantic initialization unavailable ({type(error).__name__}); BM25 remains available.", flush=True)
workspace = PrivateWorkspace(dense) if private_mode else None
engine = RetrievalEngine(documents, None if private_mode else dense, hybrid_guard=corpus.release_id == "literature-preview-v2")
offline_review = OfflineReview(corpus)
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
@asynccontextmanager
async def lifespan(_app):
    if workspace is None:
        yield
        return
    print("Private workspace access code: " + workspace.access.code, flush=True)
    print("Enter this code in the local browser only. Do not share it.", flush=True)
    async def expire_idle():
        while True:
            await asyncio.sleep(5)
            async with workspace.access.serial:
                await run_in_threadpool(workspace.access.expire, workspace)
    task = asyncio.create_task(expire_idle())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        async with workspace.access.serial:
            await run_in_threadpool(workspace.access.end, workspace)

app = FastAPI(lifespan=lifespan, title="CaseMatch local research prototype", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None)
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
    if (private_mode or corpus.kind == "literature_preview" or live_enabled) and (
        request.client is None or request.client.host not in {"127.0.0.1", "::1"}
    ):
        response = JSONResponse({"detail": "This search mode is local-only."}, status_code=403)
    elif api_request and (
        (origin is not None and origin != expected_origin)
        or request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}
    ):
        response = JSONResponse({"detail": "Cross-origin API requests are not allowed."}, status_code=403)
    elif private_mode and request.headers.get("host") not in {"127.0.0.1:8001", "localhost:8001"}:
        response = JSONResponse({"detail":"Use the local private workspace address on port 8001."}, status_code=403)
    elif private_mode and api_request and workspace is not None:
        access = workspace.access
        async with access.serial:
            await run_in_threadpool(access.expire, workspace)
            if request.url.path != "/api/private/unlock" and not access.authorize(
                request.headers.get("authorization"), touch=request.url.path != "/api/private/check"
            ):
                response = JSONResponse({"detail":"Private session locked or expired."}, status_code=401)
            else:
                response = await call_next(request)
                # A successful long operation starts a fresh inactivity interval;
                # the absolute timeout remains tied to first unlock.
                if access.token and request.url.path not in {"/api/private/check", "/api/private/unlock"}:
                    access.touched = access.clock()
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
    collection = None
    if workspace is not None:
        with workspace.lock:
            collection = workspace.info()
    return {**({"collection":collection} if collection is not None else {}),"release_id": corpus.release_id, "corpus_kind": corpus.kind, "case_count": len(collection["reports"]) if collection is not None else len(cases),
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


class ComparisonInput(SearchInput):
    selector: Literal["qwen", "rules"] = "qwen"


class PrivateSearchInput(SearchInput):
    revision: str = Field(pattern=r"^[a-f0-9]{32}$")


class PrivateComparisonInput(PrivateSearchInput):
    selector: Literal["rules"] = "rules"


def private_required():
    if workspace is None:
        raise HTTPException(403, "Start the separate local private workspace to import reports.")
    return workspace


class UnlockInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    code: str = Field(pattern=r"^[A-Za-z0-9_-]{32}$")


@app.post("/api/private/unlock")
async def unlock_private(request: Request):
    store = private_required()
    body = await read_json_body(request, 1024)
    try:
        data = UnlockInput.model_validate_json(body)
    except ValidationError:
        raise HTTPException(401, "Invalid private access code.") from None
    token = store.access.unlock(data.code)
    if token is None:
        raise HTTPException(401, "Invalid private access code.")
    return {"token":token, "idle_seconds":IDLE_SECONDS}


@app.get("/api/private/check")
def check_private():
    private_required()
    return {"active":True}


@app.post("/api/private/end")
async def end_private():
    store = private_required()
    await run_in_threadpool(store.access.end, store)
    return {"ended":True}


async def private_mutation(request, model, operation, limit=8192):
    store = private_required()
    body = await read_json_body(request, limit)
    try:
        data = model.model_validate_json(body)
        if data.fictional_only is not True:
            raise ValueError("Confirmation required")
    except (ValidationError, ValueError):
        raise HTTPException(422, "Confirm fictional reports and provide valid collection data.") from None
    try:
        return await run_in_threadpool(getattr(store, operation), data)
    except WorkspaceError as exc:
        raise HTTPException(exc.status, str(exc)) from None


@app.post("/api/private/import")
async def import_private(request: Request):
    return await private_mutation(request, ImportInput, "add", MAX_BODY)


@app.post("/api/private/remove")
async def remove_private(request: Request):
    return await private_mutation(request, RemoveInput, "remove")


@app.post("/api/private/clear")
async def clear_private(request: Request):
    return await private_mutation(request, Mutation, "clear")



async def read_search(request: Request, schema=SearchInput):
    body = await read_json_body(request)
    try:
        query = schema.model_validate_json(body)
        if query.fictional_only is not True:
            raise ValueError("Explicit confirmation required")
    except (ValidationError, ValueError):
        # Never echo submitted descriptions in errors.
        raise HTTPException(422, "Enter 3–400 descriptive characters and confirm fictional, non-identifying input.") from None
    return query

@app.post("/api/features")
async def local_features(request: Request):
    if request.client is None or request.client.host not in {"127.0.0.1", "::1"}:
        raise HTTPException(403, "Feature review is local-only.")
    data = await read_search(request)
    return {"features": extract(data.query), "offsets": "trimmed_unicode_codepoints"}


@app.post("/api/search")
async def search(request: Request):
    query = await read_search(request, PrivateSearchInput if private_mode else SearchInput)
    if workspace is not None:
        def local_search():
            with workspace.lock:
                workspace.check(query.revision)
                return format_search(query, workspace.corpus, workspace.engine, workspace.review)
        try:
            return await run_in_threadpool(local_search)
        except WorkspaceError as exc:
            raise HTTPException(exc.status, str(exc)) from None
    return await run_in_threadpool(format_search, query, corpus, engine, offline_review)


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
    query = await read_search(request, PrivateComparisonInput if private_mode else ComparisonInput)
    if workspace is not None:
        def local_compare():
            with workspace.lock:
                workspace.check(query.revision)
                return comparison(query.query, query.method, workspace.engine, workspace.corpus,
                                  None, review=workspace.review, selector="rules")
        try:
            return await run_in_threadpool(local_compare)
        except WorkspaceError as exc:
            raise HTTPException(exc.status, str(exc)) from None
    return await run_in_threadpool(comparison, query.query, query.method, engine, corpus, llm, review=offline_review, selector=query.selector)

@app.get("/api/cases/{case_id}")
def get_case(case_id: str, revision: str | None = None):
    if workspace is not None:
        with workspace.lock:
            try:
                workspace.check(revision)
            except WorkspaceError as exc:
                raise HTTPException(exc.status, str(exc)) from None
            local = next((c for c in workspace.corpus.cases if c.id==case_id),None)
            if local is None:
                raise HTTPException(404, "Report not found.")
            return {"release_id":workspace.corpus.release_id,"corpus_kind":workspace.corpus.kind,"case":local.detail()}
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
