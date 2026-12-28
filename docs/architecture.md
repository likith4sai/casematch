# Local-first architecture

Phase 1B implemented an original React/TypeScript/Vite frontend and Python/FastAPI app. The old cloud/browser-first proposal is superseded for local development (see ADR 0001 for history and ADR 0007 for the restart). No cloud architecture is selected at this stage.

## Implemented
- A single local origin serves compiled UI and JSON API, bound to loopback by the launcher.
- Five explicitly fictional fixture cases, stable IDs and ten invented evidence passages. On startup, the existing artifact verifier checks the fixture directory against a manifest; Pydantic validates shape, fictional scope and unique/owned evidence IDs.
- BM25 lexical retrieval over case title, summary, tags and passages, deterministic ties, only positive matches, no percentages. No stemming, synonym resolution or negation handling. Results return canonical IDs; detail endpoint retrieves immutable fixture evidence by ID.
- User confirms fictional, non-identifying input. Request size and query length bounded, strict input schema, no returned query in backend errors, no query persistence or access logging through launcher. This confirmation is not a PHI detector.
- UI displays match rank, matched lexical terms, source status, evidence, no-result and error states. BM25 retrieval mode invokes no embedding model.

## Phase 2A extension

An explicit --literature mode loads a separate ignored, manifest-verified private preview with five source-screened adult case reports and 15 paraphrased evidence passages. A typed provenance record identifies the original article, license, author attribution, consent locator, source status limitations and modifications; search and canonical details include source metadata. Missing/invalid release or mixed corpus fails closed. Human review is pending; the app remains local-only and fictional by default. No publication records are part of the code patch.

## Phase 2B extension

Optional CPU-only BGE-small-en-v1.5 quantized ONNX inference (pinned source revision and six file hashes) builds normalized 384-dimensional document vectors once at process startup. Both BM25 and dense rank the same case documents. Exact cosine and equal-weight reciprocal rank fusion (k=60) require no vector database. The API reports the effective method and explicit keyword fallback on inference failure. No similarity percentages or calibrated rejection; dense ranking can return unrelated candidates. No query persistence or remote inference.

## Phase 3 extension

Optional local Qwen2.5-0.5B-Instruct Q4_0 (pinned GGUF) and llama.cpp b6500 CPU release (pinned ZIP/member hashes). Separate POST /api/compare re-runs the selected retrieval method server-side, considers at most three ranked cases and two overlapping source passages per case, then asks the LLM to select one to three evidence labels or NONE using a constrained grammar. Server validates exact output and renders canonical evidence and provenance; no unconstrained generated clinical facts. A lexical overlap gate is intentionally conservative and not a calibrated medical relevance filter. One inference process at a time, four CPU threads, 2048-token context, max 32 generated tokens, 90-second timeout. No external query or model service, no application query persistence. Search works without generation. Prompt is transiently present in local process arguments; no PHI permitted.

## Planned in order
2A public-release gate: Independently reviewed source records, with per-article rights, privacy, source status, attribution, review and exact payload integrity. Preserve old rules but replace old checkpoint-dependent workflow. Separate real and fictional data.
2B follow-up: broader and independently judged evaluation and rejection behavior after corpus review.
3 follow-up: independent evidence relevance and abstention evaluation; no arbitrary medical synthesis. Windows owner acceptance pending.
4: Local product completion and integration acceptance.
5: Only then choose free deployment and verify rights/privacy, hosting, inference and abuse controls. No provider assumed.

Existing legacy pipelines, historical checkpoint evidence and tests are retained, not runtime dependencies (except the generic integrity verifier). No DB, GPU training or vector database initially.
