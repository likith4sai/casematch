"""CaseMatch Phase 1B local API and compiled single-origin frontend."""
from pathlib import Path
import os


from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .corpus import load_corpus, load_literature
from .retrieval import BM25, tokenize

mode = os.environ.get("CASEMATCH_CORPUS", "fictional")
if mode not in {"fictional", "literature_preview"}:
    raise ValueError("Unrecognized CaseMatch corpus mode")
corpus = load_literature() if mode == "literature_preview" else load_corpus()
cases = {case.id: case for case in corpus.cases}
index = BM25([" ".join([c.title, c.summary, *c.tags, *(p.text for p in c.evidence)]) for c in corpus.cases])
app = FastAPI(title="CaseMatch local research prototype", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

class SearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    query: str = Field(min_length=3, max_length=400)
    fictional_only: bool

    @field_validator("query")
    @classmethod
    def valid_query(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3 or not tokenize(value):
            raise ValueError("Enter descriptive search terms.")
        return value

@app.middleware("http")
async def no_cache(request: Request, call_next):
    # Private literature preview is not a deployment mode.
    if corpus.kind == "literature_preview" and (request.client is None or request.client.host not in {"127.0.0.1", "::1"}):
        return JSONResponse({"detail": "Literature preview is local-only."}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response

@app.get("/api/status")
def status():
    return {"release_id": corpus.release_id, "corpus_kind": corpus.kind, "case_count": len(cases),
            "retrieval": "BM25", "generation": "unavailable"}

@app.post("/api/search")
async def search(request: Request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Use JSON for searches.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 8192:
            raise HTTPException(413, "Search request is too large.")
    try:
        query = SearchInput.model_validate_json(body)
        if query.fictional_only is not True:
            raise ValueError("Explicit confirmation required")
    except (ValidationError, ValueError):
        # Never echo submitted descriptions in errors.
        raise HTTPException(422, "Enter 3–400 descriptive characters and confirm fictional, non-identifying input.") from None
    results = []
    terms = set(tokenize(query.query))
    for rank, (i, _) in enumerate(index.rank(query.query), 1):
        case = corpus.cases[i]
        results.append({"rank": rank, "id": case.id, "title": case.title, "summary": case.summary,
                        "tags": case.tags,
                        "matched_terms": sorted(terms.intersection(tokenize(" ".join([case.title, case.summary, *case.tags, *(p.text for p in case.evidence)])))),
                        "evidence_ids": [p.id for p in case.evidence],
                        **({"source": case.source.model_dump()} if case.source else {})})
    return {"release_id": corpus.release_id, "corpus_kind": corpus.kind, "retrieval":"BM25", "results": results}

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
