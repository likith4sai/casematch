# ADR 0007: Local-first vertical slice
Status: implemented in Phase 1B; owner Windows acceptance pending.

Reference baseline: main at 742a885a46318301fcbdc877b3c472a00bff7f52. Preserve legacy acquisition/extraction/eligibility and their historical tests; reuse scripts/verify_artifacts.py rather than a new hashing system. Previous Phase 0 audit and local-first plan remain decision records. Phase 1A failed live feasibility; cloud and lost checkpoints are removed as development gates.

Comparable implementation research from the restart: Digital Twin Retriever (https://github.com/digital-twin-retriever/streamlit-app), MedRAG (https://github.com/gzxiong/MedRAG), MedLink (https://github.com/LIAAD/MedLink), MultiCaRe (https://github.com/mauro-nievoff/MultiCaRe_Dataset). These informed separation of ranking, evidence and generation; no upstream code or dataset has been copied. MultiCaRe's aggregate licensing differs from article-specific rights; no dataset imported.

Select React/Vite + FastAPI, single origin and simple in-memory BM25 (standard formula), 5 invented cases with 10 local passages. This produces useful behavior before costly data work or inference. Sources: https://fastapi.tiangolo.com/tutorial/static-files/ and https://vite.dev/guide/ (technology references; actual runtime testing is required). Keep backend/API dependencies separate from existing legacy regression check. The app is loopback-only, no account, secrets, persistence, real patient records, artificial publication citations, or generation endpoint.

Limitations: lexical matching is not clinical matching; manually written fictional cases are not evaluation evidence. No PHI detection guarantee. Actual real corpus and inference feasibility remain open. A Python service may not fit eventual static-only hosting. No deployment chosen.
