# Implementation checklist

- [x] Scope and architecture selected in discussion.
- [x] Foundation documentation, local integrity checks and test plan prepared.
- [ ] Owner runs foundation checks on Windows and creates first Git commit.
- [ ] F1: 100 reviewed article records.
- [ ] F2: Kaggle persisted checkpoint restored/resumed from a fresh session.
- [ ] F3: browser model/parity and hosting asset budget.
- [ ] F4: provider account eligibility and RAG reliability.
- [ ] Phase 1: pin dependencies, establish apps/shared contracts, CI and smoke checks.
- [ ] Phase 2: reusable offline ingestion, provenance, preprocessing and release artifacts.
- [ ] Phase 3: compare BM25, dense, RRF on fixed judgments (target 40 queries), use Recall@K, MRR, nDCG, timing and judged coverage; separate development and held-out test, split by article.
- [ ] Phase 4: RAG context, output/citation validation, fallback, prompt injection tests (target 40 scenarios).
- [ ] Phase 5: responsive original React app, case comparison and source links.
- [ ] Phase 6: release evaluation, security review; no stored submitted case text, no credentials, no arbitrary URLs, request caps and quota abuse controls.
- [ ] Phase 7/F5: free public HTTPS deployment, real production RAG, rollback, independent-browser verification.
- [ ] Phase 8: README results and limitations, portfolio demo, code license choice, data/model notices.

Status: Phase 0 foundation prepared, real feasibility tests remaining. No application code or resource provisioned yet. Target scope: 100 reviewed, 500 development, ~1,000 release cases; no minimum count overrides eligible licensing or quality. Progress is a milestone estimate, not code coverage.
