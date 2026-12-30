# Phase 1B validation

Baseline: 742a885a46318301fcbdc877b3c472a00bff7f52. Verified in a Linux workspace, Python 3.12.16, Node 24.24.0. User Windows run pending.

- 10 focused application/API tests passed with installed FastAPI/HTTPX environment (including expected lexical ranking, stable canonical evidence, validation, no-match, unique IDs, tamper rejection and host check).
- Fresh virtual environment installation and npm ci succeeded; TypeScript checks and Vite production build succeeded; launcher started Uvicorn.
- Live HTTP smoke against fresh runtime served the compiled frontend, status, search and fixture evidence.
- Chromium smoke using a temporary browser executable (not a project dependency): connected status, disabled search before confirmation, acute fever sample ranked FIC-002 first, evidence resolved FIC-002-E2, no invented citation, clear and empty search worked. At 390px viewport there was no horizontal overflow. No browser page errors observed. Desktop screenshot was visually inspected. This is one UI smoke, not a comprehensive accessibility/browser matrix.
- Legacy pipeline tests were not rerun because their source was unchanged; existing verifier is exercised by the new fixture-integrity test.

Current boundaries: fictional corpus only, BM25 only, no real case data, embeddings or RAG. Windows-specific dependency installation and launch not executed here. First launch requires package downloads; normal search is local. User-provided confirmation is not automated PHI detection. No cloud service, Kaggle artifact, public deployment or GitHub push.
