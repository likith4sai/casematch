# ADR 0001 — Evidence-first React application

Date: 2026-12-18
Status: accepted by owner in discussion; execution contingent on feasibility.

**Context:** An individual AI-engineering portfolio project with public RAG and ₹0 hosting, local-first development, hosted batch processing, and later research extensions.

**Decision:** Python offline indexing, React/TypeScript interactive client, browser retrieval, Hono API, Cloudflare Workers with Static Assets and a free-eligible Workers AI candidate. No custom training in V1. Avoid a server or vector database for the small corpus.

**Precedents and sources:**
- Digital Twin Retriever: https://github.com/digital-twin-retriever/streamlit-app (precomputed vectors and literature RAG).
- MedLink: https://github.com/LIAAD/MedLink (case retrieval and explanations; AGPL code not incorporated).
- MedRAG: https://github.com/gzxiong/MedRAG (retrieval and generation evaluation).
- PMC-Patients: https://github.com/zhao-zy15/PMC-Patients (retrieval benchmark inspiration, not a released corpus).
- Transformers.js custom model settings: https://huggingface.co/docs/transformers.js/en/custom_usage
- Cloudflare Workers static assets: https://developers.cloudflare.com/workers/static-assets/
- Static assets limits: https://developers.cloudflare.com/changelog/post/2025-09-02-increased-static-asset-limits/
- Workers AI pricing: https://developers.cloudflare.com/workers-ai/platform/pricing/
- Kaggle notebook docs: https://www.kaggle.com/docs/notebooks
- npm reproducible clean install: https://docs.npmjs.com/cli/npm-ci/

**Tradeoffs:** React increases implementation effort relative to Streamlit, but demonstrates full-stack engineering and avoids a permanently running backend. Client inference requires model assets and compatible devices; it may fail on constrained hardware. Static hosting has a per-file limit. A public generative endpoint is quota-limited; even with abuse controls, RAG cannot be guaranteed continuously available.

**Alternatives:** Streamlit/Python server, remote embedding calls and managed vector search. Not chosen now because of UI flexibility, resource/fee risk, and unnecessary infrastructure for this corpus. If browser feasibility fails, review remote free-eligible embeddings or a smaller model under a new ADR instead of silently changing scope.

**Verification:** Local prototype and actual device measurements, compatible model/parity test, asset budget check, checkpoint restore, citation evaluation, and account-specific zero-cost verification are required before declaring architecture viable. No deployment has occurred.
