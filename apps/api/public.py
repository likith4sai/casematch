"""Stateless public portfolio demo: authored examples and bibliographic metadata only.

This entrypoint must not import the local app, workspace, or live evidence fetcher.
No arbitrary report or query input is accepted; no model/source download in requests.
"""
import os
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .corpus import load_corpus
from .features import extract
from .live import LiveService, concepts
from .hosted import HostedComparison, configured as hosted_configured, MODEL_LABEL
from .offline_review import OfflineReview
from .rag import comparison
from .retrieval import RetrievalEngine, case_documents
from .search_contract import SearchInput, LABELS, format_search, read_json_body

SAMPLES = frozenset((
    "Persistent dry cough, fatigue and patchy peripheral lung opacities",
    "Fever, productive cough and focal lower-lobe opacity",
    "Intermittent wheezing, chest tightness and nighttime cough",
    "Sudden breathlessness and sharp chest pain. No cough.",
    "Abdominal distension and vomiting",
))
TOPICS = frozenset((
    "hearing loss, vertigo, vertebral artery dissection",
    "syncope, aortic stenosis",
    "target lesions, erythema multiforme",
    "abdominal distension, ascites",
    "dry cough, organizing pneumonia",
    "chest pain, pneumothorax",
))
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
       "font-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
app = FastAPI(title="CaseMatch public research demo", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["*.vercel.app", "127.0.0.1", "localhost", "testserver"])
corpus = load_corpus()
cases = {c.id: c for c in corpus.cases}
documents = case_documents(corpus)
review = OfflineReview(corpus)
lock = Lock()
dense = None
engine = RetrievalEngine(documents)
initialized = False
live = LiveService()
hosted = HostedComparison()
# Only fixed, public topic metadata may be cached; no search identity or private content.
cache = {}
last_live = float("-inf")

def initialize():
    global initialized, dense, engine
    if initialized:
        return
    try:
        import onnxruntime as ort
        ort.disable_telemetry_events()
        from .semantic import DenseIndex
        dense = DenseIndex(documents)
        engine = RetrievalEngine(documents, dense)
    except Exception as exc:
        print("Public semantic initialization unavailable: " + type(exc).__name__, flush=True)
    finally:
        initialized = True

def bounded(fn, *args):
    if not lock.acquire(blocking=False):
        raise HTTPException(429, "Demo is busy. Wait briefly and try again.")
    try:
        initialize()
        return fn(*args)
    finally:
        lock.release()

@app.middleware("http")
async def protections(request: Request, call_next):
    host = request.headers.get("host", "")
    hosted = host.endswith(".vercel.app")
    origin = ("https://" if hosted else request.url.scheme + "://") + host
    supplied = request.headers.get("origin")
    if (request.url.path.startswith("/api/") and
        ((supplied is not None and supplied != origin) or
         request.headers.get("sec-fetch-site") in {"cross-site", "same-site"})):
        response = JSONResponse({"detail": "Cross-origin API requests are not allowed."}, status_code=403)
    else:
        response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response

@app.get("/api/status")
def status():
    def values():
        available = dense is not None
        return {"public_demo": True, "release_id": corpus.release_id, "corpus_kind": corpus.kind,
                "case_count": len(cases), "retrieval": LABELS["hybrid" if available else "bm25"],
                "generation": "configured" if hosted_configured() else "unavailable",
                "generation_model": MODEL_LABEL if hosted_configured() else None,
                "semantic_state": "ready" if available else "unavailable",
                "available_methods": ["bm25", "semantic", "hybrid"] if available else ["bm25"],
                "embedding_model": "BAAI/bge-small-en-v1.5" if available else None,
                "live_enabled": True, "live_providers": ["europe_pmc"]}
    return bounded(values)

class CompareInput(SearchInput):
    selector: Literal["rules", "hosted"]
    remote_ok: Literal[True] | None = None

class LiveInput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    keywords: str = Field(min_length=3, max_length=120)
    fictional_only: Literal[True]
    remote_ok: Literal[True]
    method: Literal["bm25", "semantic", "hybrid"] = "bm25"

async def sample(request, model=SearchInput):
    raw = await read_json_body(request, 1024)
    try:
        body = model.model_validate_json(raw)
        if body.fictional_only is not True or body.query not in SAMPLES:
            raise ValueError
    except (ValidationError, ValueError):
        raise HTTPException(422, "Choose a supplied fictional scenario; only demo examples are accepted.") from None
    return body

@app.post("/api/search")
async def search(request: Request):
    data = await sample(request)
    return await run_in_threadpool(bounded, lambda: format_search(data, corpus, engine, review))

@app.post("/api/features")
async def features(request: Request):
    data = await sample(request)
    return {"features": extract(data.query), "offsets": "trimmed_unicode_codepoints"}

@app.post("/api/compare")
async def compare(request: Request):
    data = await sample(request, CompareInput)
    if data.selector == "hosted":
        if data.remote_ok is not True:
            raise HTTPException(422, "Confirm that the supplied fictional scenario and fictional passages may be sent to Cloudflare Workers AI.")
        return await run_in_threadpool(bounded, lambda: hosted.compare(data.query, data.method, engine, corpus, review))
    return await run_in_threadpool(bounded, lambda: comparison(data.query, data.method, engine, corpus,
                                                             None, review=review, selector="rules"))

@app.get("/api/cases/{case_id}")
def detail(case_id: str):
    if case_id not in cases:
        raise HTTPException(404, "Fictional demo case not found.")
    return {"release_id": corpus.release_id, "corpus_kind": corpus.kind,
            "case": cases[case_id].model_dump(exclude_none=True)}

def public_discovery(data):
    global last_live
    key = (data.keywords, data.method)
    start = monotonic()
    hit = cache.get(key)
    if hit and hit[0] > start:
        return {**hit[1], "cached": True}
    # A per-instance courtesy limit, not a distributed quota. PubMed E-utilities
    # deliberately excluded from this hosted endpoint (shared egress quota).
    if start - last_live < 5:
        raise HTTPException(429, "Live discovery is briefly limited. Try again in a few seconds.")
    last_live = start
    result = live.discover_public(concepts(data.keywords), data.method, dense)
    if result["state"] == "ok":
        cache[key] = (monotonic() + 300, result)
    return {**result, "cached": False}

@app.post("/api/live/search")
async def live_search(request: Request):
    raw = await read_json_body(request, 1024)
    try:
        data = LiveInput.model_validate_json(raw)
        if data.keywords not in TOPICS or data.fictional_only is not True or data.remote_ok is not True:
            raise ValueError
    except (ValueError, ValidationError):
        raise HTTPException(422, "Choose a supplied public topic and confirm remote discovery.") from None
    return await run_in_threadpool(bounded, public_discovery, data)

# All unknown API paths, including private import and full-text screening, are 404.
@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"])
def absent(path: str):
    raise HTTPException(404, "Endpoint not available in the public demo.")

WEB = Path(__file__).resolve().parents[1] / "web" / "dist"
if WEB.is_dir():
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
