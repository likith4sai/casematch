# Feasibility gates

Targets below are proposed engineering criteria, not achieved measurements. For each test record date, environment, tool/model revision, exact commands, measured output, sample size, PASS/FAIL/BLOCKED, artifacts and limitations. Do not add patient-identifying data to evidence logs.

| Gate | Current status | Evidence required |
|---|---|---|
| F0 local toolchain | User supplied Node 24.16, npm 12.0.1, Python 3.12.10, Git 2.53; new repo verification pending | Run dependency-free check and record output. |
| F1 acquisition | Preliminary candidate parsing reported in discussion; not release-approved | 100 unique reviewed eligible cases, license/attribution/source manifest, failure and duplicate handling. |
| F2 notebook persistence | Unverified | Fresh-session restore and resume proof (see below). |
| F3 browser inference | Preliminary Node inference reported; browser unverified | Real browser model load, query output, timing, asset audit and parity. |
| F4 generation | Preliminary citation errors reported; unverified robust provider | Account-tier eligibility and citation/grounding tests. |
| F5 deployment | Official free plan documented; account and actual deploy unverified | Public HTTPS test on free plan, no card/payment features, quota fallback. Deferred until local product is ready. |

## F1: 100 reviewed case reports
Use NCBI-supported retrieval APIs, not page scraping. Retain license evidence and exact source IDs; confirm individual records have suitable permissions and clinical case content. Exclude ambiguous licenses and identifiable material. Save source SHA-256 and extracted-record manifest. Check duplicates, multi-case ambiguity, empty data, parsing failures and retry behavior. Pass only when 100 reviewed eligible cases have traceable sources. Scale to 500 development cases and aim for 1,000 release cases without relaxing eligibility. Source: https://pmc.ncbi.nlm.nih.gov/tools/openftlist/

## F2: checkpoint recovery
1. Run a small synthetic batch in a hosted notebook; verify GPU availability separately for actual ML.
2. Write deterministic payload and completed-ID state to a checkpoint directory; generate manifest outside it using `verify_artifacts.py snapshot`.
3. Persist the payload AND manifest using a private versioned Kaggle dataset or notebook output with output saving enabled; independently back up to a durable permitted location. Verify the persisted output list and version; do not assume Quick Save alone saves files.
4. End the notebook session. Open a clean session; restore the persisted version.
5. Run `verify_artifacts.py verify`, verify record IDs, restore progress and resume only unfinished IDs. Compare final synthetic output with uninterrupted execution.
6. Repeat the local corruption test by editing one byte in a copied payload; verification must fail.
Pass only when real fresh-session restore and resume succeed; local checksum testing is not F2 completion. See https://www.kaggle.com/docs/notebooks and https://www.kaggle.com/product-feedback/275813

## F3: browser inference and parity
Use a small reproducible test harness before full UI. Pin the compatible Transformers.js and ONNX model revision, tokenizer, pooling, normalization, WASM assets; load using a Web Worker on Chrome/Edge Windows target. Measure cold download/init, warm query latency (at least 30 runs, p50/p95), memory/observations, and errors; simulate disabled model fetch. Record browser and hardware. Compare finite normalized vectors and top-10 rankings against the offline encoder for at least 20 fixed queries on an identical passage matrix; report score/rank disagreements. Require compatible dimensions and IDs and investigate substantive ranking changes. Initial warm query P95 target <2s. Verify all required deployment files with `verify_artifacts.py assets` (25 MiB/file, 20,000 files); demonstrate cold load and keyword fallback without external LLM. If a model/WASM exceeds limit, investigate smaller compatible model or explicitly documented alternative; do not bypass free constraints. Sources: https://huggingface.co/docs/transformers.js/en/custom_usage and https://developers.cloudflare.com/changelog/post/2025-09-02-increased-static-asset-limits/

## F4: RAG
First use deterministic mock responses for schema checks, unknown citations, unsupported questions, malicious evidence instructions, timeout and quota fallback. Then verify GPT-OSS 20B or alternative is free-eligible on user's account before real requests. Use bounded synthetic/public case input and canonical passages. Assess at least 40 scenarios for final release, including insufficient evidence and adversarial inputs. Require all displayed IDs resolve to allowed sources, target at least 90% supported claims on documented review set and explicit abstention if unsupported. Human evidence review is required; identifier validity alone is not grounding. Never report clinical accuracy. Real model availability and costs: https://developers.cloudflare.com/workers-ai/platform/pricing/

## F5: zero-cost deployment (later, explicit authorization)
Verify account stays on Free, no billing details required for selected features, no paid activation. Confirm model and static files pass limits. Deploy static frontend and API to same origin. Test in a fresh browser and another network; ensure search still works if API quota is hit, no client credentials, known errors handled. Document rollback and quota behavior. Test production RAG with permitted input. Do not claim continuous availability or deployment until verified.

## Execution record
2026-12-18: Plan written; no live browser, Kaggle, generation, account or deployment test in this foundation delivery. Earlier preliminary discussions are not treated as release evidence. Add actual observations as each gate runs.

Foundation-local evidence (Linux workspace): Node 24.24.0, npm 11.21.3, Python 3.12.16, Git 2.56.1. Offline npm lock/install succeeded (no external dependencies); nine Python unittest cases passed. CLI synthetic copy verified, altered copy rejected with nonzero status. This does not verify a Kaggle restore, Windows integration, real model assets, or provider eligibility. npm emitted an environment-config warning about http-proxy; no blocking error.

2026-12-18: Windows F0 passed. Node 24.16.0, npm 12.0.1, Python 3.12.10, Git 2.53.0. npm ci succeeded and all 9 foundation tests passed.

2026-12-18: F2 synthetic Kaggle checkpoint recovery PASSED. Restored saved notebook output, verified archive and payload SHA-256 hashes, resumed IDs 6-10 without duplicate processing, matched uninterrupted execution, and saved the verified final checkpoint. This validates batch recovery, not actual model training recovery.

2026-12-18: F1A live PMC acquisition pilot PASSED. Windows 33/33 tests and Kaggle 24/24 tests passed. Retrieved 20 unique articles, identified 19 automated candidates and rejected 1. All four checkpoint archives passed integrity verification. Manual approvals remain 0; F1 is not complete.

2026-12-19: F1C-1 Windows verification PASSED. Node 24.16.0, Python 3.12.10, all 58 automated tests passed in 2.974 seconds. Offline acquisition state, checkpoint restoration, retry handling and corruption detection verified using test fixtures. Live batch acquisition and Kaggle persistence verification remain pending.

2026-12-19: F1C-1 offline acquisition and checkpoint recovery PASSED. All 58 tests passed on Windows and Kaggle. Imported and restored 20 historical records with unchanged review decisions. Restored a synthetic checkpoint from mounted backups, resumed IDs 6-10, verified 10 unique records and 10 acquisition attempts with zero duplicate processing. Final checkpoint SHA-256: 619c7b7e866cc93c4a6a59cc781f6812f5d8ec5198dd80106ad010f9d72a03f7. Final archive, parent digest, SQLite state and independent restoration verified. Fresh Kaggle VM termination was not independently established; real workload interruption recovery remains pending. Zero release-approved clinical cases.

2026-12-19: F1C-2 Windows verification PASSED. All 87 automated tests passed in 6.444 seconds using Node 24.16.0 and Python 3.12.10. Includes 29 new hardened acquisition tests covering transport, parsing, retry budgets, frozen cohorts, checkpoint restoration and network access controls. Live NCBI acquisition and Kaggle verification remain pending.

## 2026-12-19 - F1C-2 Live Acquisition Verification

- Windows: 87/87 automated tests passed in 6.444 seconds.
- Kaggle: 87/87 automated tests passed in 10.652 seconds.
- Live run ID: ade1dba6c7f54951ac60653e40dc9872.
- Preserved all 20 historical article records and review decisions.
- One successful ESearch request reported 13953 hits, returned 30 IDs, and froze 10 unique new PMCIDs.
- Two successful EFetch batches processed five articles each.
- Restored the first batch checkpoint into a separate database and continued with only unfinished articles.
- Independently verified all four archives, parent digests, prior request history, historical records, frozen cohort, and per-article attempt counts.
- Exactly one recorded attempt per new article; zero duplicate processing and zero pending records.
- Results: 4 preliminary candidates, 3 exclusions for unrecognized nonempty case sections, and 3 exclusions for unsupported or ambiguous licenses.
- Live acquisition screening yield: 40% from a convenience sample of 10 articles; not model accuracy.
- Release-approved cases: 0.
- Controlled real-workload checkpoint continuation PASSED.
- Fresh Kaggle VM termination, live interruption during HTTP requests, and server-side retry behavior remain unverified. Failure handling has offline test coverage.
- Corpus extraction, individual article eligibility review, retrieval performance, and deployment remain pending.

Final checkpoint SHA-256:
c9d0bf9ff5e614e66f79f770c9176ab1e0f1217487d1f19ed6a5de2e6654a6c7


## 2026-12-19 - F1D-1 Clinical XML Structure Audit

- Both diagnostic batches succeeded, covering all 10 frozen articles.
- Independently verified audit identifiers and screening decisions against live-003.zip.
- All 10 diagnostic records reported matching XML fingerprints.
- Raw XML was not uploaded for independent fingerprint recomputation.
- Seven articles were English-language and three were Chinese-language.
- Two missed structured sections were identified: Observation and Methods and case presentation.
- One excluded letter contained an untitled opening-section.
- One preliminary candidate contained five distinct patient cases.
- Three license exclusions contained CC BY 3.0 statements, outside the current CC BY 4.0/CC0 whitelist.
- Proposed V1 scope: English, single-patient case reports, individually verified CC BY 4.0 or CC0 permissions.
- Preserve the original acquisition source and checkpoint fingerprints.
- Introduce a separate versioned clinical case extraction module.
- Release-approved cases remain zero.

Audit artifact SHA-256:

audit-01.json:
749ab458231fb93c7fd0327a57659e8e220909abd25bd89f791ec4f67cd07981

audit-02.json:
b91bb9097be113c065446696428e2ac6f0984e7ab5a0fd1a121ceedc1e7ce519


2026-12-19: F1D-2 versioned clinical case extractor v0.4.0 Windows verification PASSED. Downloaded archive SHA-256 verified. All 122 automated tests passed in 42.306 seconds using Node 24.16.0 and Python 3.12.10. Includes 87 regression tests and 35 new extractor tests. Previous acquisition source fingerprints unchanged. Real clinical extraction and release approval remain pending.

## 2026-12-19 - F1D-2 and F1D-3 Verification

- Windows: 122/122 automated tests passed in 42.306 seconds.
- Kaggle: 122/122 automated tests passed in 11.664 seconds.
- Combined source integrity verified.
- Versioned clinical extractor: v0.4.0.
- Restored original live acquisition checkpoint successfully.
- Processed the exact frozen ten-article cohort using two bounded extraction requests.
- All ten canonical article fingerprints matched the trusted acquisition ledger.
- Results: 5 structured candidates, 1 multiple-case hold, 1 unstructured case hold, and 3 non-English exclusions.
- Extracted 16 paragraphs containing 13378 characters in memory.
- Zero duplicate article processing.
- No clinical narratives persisted in extraction checkpoints.
- Release-approved cases: 0.
- Both downloaded extraction checkpoints independently verified.
- First extraction report preserved byte-for-byte in the final checkpoint.
- Parent digest, article order, source version, paragraph provenance and metadata integrity verified.
- Actual narrative completeness, privacy review and release eligibility remain pending.
- Controlled checkpoint restoration verified; complete Kaggle VM loss during live requests remains untested.

Final extraction checkpoint SHA-256:
edc08784acf2d2e5cd696dd5b8a9ce72ce495ac57649725a2427a4037b124523


2026-12-19: F1E eligibility and private corpus builder v0.5.0 Windows verification PASSED. Downloaded archive SHA-256 verified. All 153 automated tests passed in 12.733 seconds using Node 24.16.0 and Python 3.12.10. Previous 122 regression tests and 31 new eligibility tests passed. Actual human-reviewed corpus preparation remains pending.

## 2026-12-19 - F1E Kaggle Verification

- All 153 automated tests passed in 10.560 seconds.
- Combined source integrity verified.
- Actual acquisition and extraction checkpoint chain verified.
- Loaded 10 articles and 16 paragraph metadata entries.
- Five structured candidates awaiting individual review.
- One multiple-case hold, one unstructured hold, and three non-English exclusions.
- Unreviewed corpus export correctly refused.
- Approved cases: 0.
- Actual eligibility review and private corpus preparation remain pending.

