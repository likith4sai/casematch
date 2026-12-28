# Local-first architecture

Phase 1B implements an original React/TypeScript/Vite frontend and Python/FastAPI app. The old cloud/browser-first proposal is superseded for local development (see ADR 0001 for history and ADR 0007 for the restart). No cloud architecture is selected at this stage.

## Implemented
- A single local origin serves compiled UI and JSON API, bound to loopback by the launcher.
- Five explicitly fictional fixture cases, stable IDs and ten invented evidence passages. On startup, the existing artifact verifier checks the fixture directory against a manifest; Pydantic validates shape, fictional scope and unique/owned evidence IDs.
- BM25 lexical retrieval over case title, summary, tags and passages, deterministic ties, only positive matches, no percentages. No stemming, synonym resolution or negation handling. Results return canonical IDs; detail endpoint retrieves immutable fixture evidence by ID.
- User confirms fictional, non-identifying input. Request size and query length bounded, strict input schema, no returned query in backend errors, no query persistence or access logging through launcher. This confirmation is not a PHI detector.
- UI displays match rank, matched lexical terms, source status, evidence, no-result and error states. No model is invoked; generation is unavailable.

## Planned in order
2A: Independently reviewed source records, with per-article rights, privacy, source status, attribution, review and exact payload integrity. Preserve old rules but replace old checkpoint-dependent workflow. Separate real and fictional data.
2B: BGE small ONNX feasibility, same-model vector index, lexical/dense/RRF evaluation with held-out relevance judgments.
3: Actual local LLM adapter, bounded server-side evidence, citation IDs and claim support, abstention and fallback. Never supply diagnoses or clinical recommendations.
4: Local product completion and integration acceptance.
5: Only then choose free deployment and verify rights/privacy, hosting, inference and abuse controls. No provider assumed.

Existing legacy pipelines, historical checkpoint evidence and tests are retained, not runtime dependencies (except the generic integrity verifier). No DB, GPU training or vector database initially.
