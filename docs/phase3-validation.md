# Phase 3 validation

Base owner commit a188aab. Same five-report private literature release, no new data acquisition, no public release.

## Model and artifacts

Downloaded official Qwen2.5-0.5B-Instruct Q4_0 GGUF (428,730,208 bytes), compared SHA-256 to published LFS hash; pinned official llama.cpp b6500 Linux CPU and Windows CPU archives downloaded and compared to published SHA-256, per-member hashes recorded. Actual runtime executed on Linux x64 CPU, four threads. Windows archive layout verified; Windows runtime execution not performed in this workspace. The setup script verified the prepared local cache. Initial downloads were acquired from the same pinned URLs with curl, not via the user's one-time Python downloader. No additional pip/frontend dependencies.

## Actual inference (no mocked model)

Two direct hybrid comparisons and one live Uvicorn HTTP comparison, using hypothetical examples from the corpus. All three selected canonical passages associated with the intended target report; other selected observations may be weakly relevant. Times include local CLI process startup and prompt processing, not user's Windows performance.

| Example | Selected canonical IDs | Wall time |
|---|---|---:|
| Acute fever/cough/wheeze/tightness | PMC6368713-E1, PMC6368713-E2, PMC8607726-E1 | 9.679 s |
| Persistent dyspnea/dry cough/ground-glass | PMC8050821-E1, PMC8050821-E2, PMC7453687-E2 | 8.535 s |
| Pleuritic pain/dyspnea/effusion | PMC8607726-E1, PMC8607726-E2, PMC6368713-E1 | 9.034 s |
| Unrelated words | Abstained before generation; zero citations | 0.064 s in direct probe |

The live HTTP run checked status (semantic and generation ready), compiled root, hybrid search, response IDs/text/source metadata against the canonical case endpoint for all three selected passages, and unrelated-query abstention. All passed. The comparison produces **model-selected extractive observations**, not generated free-form similarity or diagnosis. 8.5–9.7 seconds is an observed sample, not a latency guarantee. All generated selections in the pilot were valid; that does not show clinical accuracy or independent relevance. Some selected passages share only generic features, e.g. chest or dyspnea. Lexical overlap and exact citation identity do not guarantee substantive relevance. No calibration, broader held-out study or qualified review was done. The earlier semantic ranker still ranks unrelated candidates; comparison abstains when the overlap gate rejects them, not reliably for every irrelevant or adversarial query.

## Verification

23 API/corpus tests passed (6 new RAG tests include model doubles for malformed outputs, invented IDs, duplicate labels, explicit advice request, prompt token escaping, no-evidence path, availability fallback and canonical rendering). Actual runtime inference was evaluated separately above. TypeScript and Vite production build passed. No browser interaction on the owner's laptop in this phase yet. Existing retrieval path preserved. No cloud accounts, training or deployment. Keep private clinical preview and downloaded artifacts outside Git.
