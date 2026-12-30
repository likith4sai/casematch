# CaseMatch

**Evidence-grounded clinical case retrieval, built for research and portfolio demonstration.**

[Live demo](https://casematch-research-demo.vercel.app/) · [Architecture](docs/architecture.md) · [Frozen benchmark](docs/f5-results.md) · [Local setup](#run-locally) · [Release validation](docs/f8-release.md)

CaseMatch retrieves similar case descriptions, surfaces shared and conflicting findings, and links every selected observation to its original passage. Instead of a medical chatbot that generates answers freely, it separates **finding candidates**, **checking their wording**, and **selecting evidence**.

This is a research prototype, **not a diagnostic tool or a system for real patient records**. Use only fictional, non-identifying inputs.

## Try it

The free-hosted demo runs actual BGE embeddings on a Vercel Hobby Python CPU function. No login or AI API key is required for visitors. F9 adds optional hosted Granite evidence selection on fictional scenarios; production activation requires maintainer-only Workers Free credentials and an authenticated smoke test. [F9 setup and observed model test](docs/f9-online-rag.md).

1. Open [CaseMatch](https://casematch-research-demo.vercel.app/) and select an authored scenario, such as **Acute fever**.
2. Search with **Hybrid (BM25 + BGE)**. Inspect the feature comparison and select **Show key passages**. Follow the evidence link to the exact fictional source passage.
3. Switch to **Live literature** and choose a supplied topic. Search Europe PMC for current bibliographic candidates and open the original PubMed/PMC links. Titles are ranked locally on the hosted CPU; metadata is not reusable clinical evidence.

For an abstention example, choose **Unsupported example**, search and request key passages. The case ranking is exploratory; the selector may abstain when it lacks supported evidence.

## Three distinct workflows

| Capability | Public demo | Local literature workspace | Private case workspace |
|---|---|---|---|
| Data | 5 invented cases; live publication metadata | Fictional default; optional 21-report private preview and opt-in live sources | User-imported fictional TXT/CSV |
| Retrieval | BM25, BGE, hybrid | BM25, BGE, hybrid | BM25, BGE, hybrid with support gate |
| Live sources | Europe PMC; PubMed links | Europe PMC + PubMed APIs | None |
| Feature alignment | Supplied scenarios | Hypothetical descriptions | Hypothetical descriptions |
| Passage comparison | Rules and optional hosted Granite selection, invented evidence | Rules or local Qwen ID selection on screened observations | Rules, exact imported passages |
| Privacy boundary | Fixed scenarios and topics only | Loopback; optional provider consent | Separate loopback + per-launch access code; in-memory lifecycle |

**Why local?** The private workspace demonstrates how an isolated collection can be searched without sending its contents to external providers. It is a fictional-data prototype, not secure hospital-record software. No real patient data, authentication for hospitals, persistent records or secure erasure are supported.

## Architecture

```mermaid
flowchart TD
    U["React / TypeScript workspace"] --> P["Public FastAPI · Vercel Hobby"]
    U --> L["Local FastAPI · loopback"]
    U --> W["Private FastAPI · loopback :8001"]
    P --> F["Fixed fictional scenarios"]
    P --> T["Fixed-topic Europe PMC"]
    L --> D["Fictional / screened local cases"]
    L --> M["Europe PMC + PubMed · opt-in"]
    W --> I["TXT/CSV · volatile collection"]
    T --> B["Title ranking → publication links"]
    M --> B
    M --> A["Optional PMC article eligibility screening"]
    A --> D
    F --> R["BM25 + BGE ONNX + RRF"]
    D --> R
    I --> R
    R --> C["Feature context + conflict checks"]
    C --> E["Canonical passage eligibility"]
    E --> S["Rule-based passage selection"]
    E --> Q["Optional Qwen ID selection · local literature only"]
    E --> H["Optional hosted Granite ID selection · fictional public cases"]
    S --> V["Evidence map + source IDs / abstention"]
    Q --> V
    H --> V
```

The diagram shows shared retrieval logic across separate execution modes, including the optional F9 hosted-candidate path; the public metadata route does **not** pass live titles into evidence selection, and the private mode never calls Qwen or either external provider.

**Stack:** React 19, TypeScript, Vite, Python 3.12, FastAPI, BAAI BGE-small-en-v1.5 (quantized ONNX/FastEmbed), BM25, reciprocal rank fusion, local llama.cpp/Qwen2.5-0.5B-Instruct. Optional Cloudflare Workers AI (IBM Granite 4.0 H Micro), with Workers Free quota and rule fallback. No paid inference API, local GPU requirement, vector database or database server. The public demo uses Vercel Hobby; hosted availability is subject to its quotas.

[Architecture and data boundaries](docs/architecture.md) · [ADR index](docs/decisions/) · [Public deployment validation](docs/f7-deployment.md)

## Evaluation: research decisions backed by measurements

The R2MED PMC-Clinical experiment used **60,406 corpus documents, 87 eligible held-out queries, 84 connected groups and 167 known cross-publication positive pairs**. The test split, same-publication exclusion and candidate budget were frozen before ranking. The experiment differs from production title/short-fixture ranking; these results are not a measurement of the hosted demo or clinical accuracy.

| Fixed test configuration | MRR@10 | Recall@10 | nDCG@10 | Recall@20 |
|---|---:|---:|---:|---:|
| BM25 | 0.1490 | 0.1753 | 0.1331 | 0.2634 |
| BGE over BM25 candidates | 0.1599 | 0.1830 | 0.1338 | 0.2634 |
| **RRF baseline over BM25 candidates** | 0.1581 | 0.1810 | **0.1425** | 0.2634 |
| Experimental candidate fusion + BGE best-two passages | 0.1661 | 0.1638 | 0.1280 | 0.1983 |

**Decision:** the experimental pipeline improved development nDCG@10 but regressed held-out nDCG and candidate recall. It was not promoted; neither was MedCPT. Retain the validated application architecture. Known positives were absent from the baseline candidate pool for 53 of 87 queries. The paired nDCG interval crosses zero, and unjudged reports are not proven irrelevant.

Separate **18 authored fictional scenarios** in F5 assessed evidence support and abstention:

| Measure | Rules | Qwen |
|---|---:|---:|
| Exact canonical citation text/ID | 13/13 | 15/15 |
| Supported emitted feature links | 22/24 | 23/26 |
| Correct abstention on unsupported scenarios | 4/5 | 4/5 |

Both selectors incorrectly grounded one unsupported scenario. Citation identity is not equivalent to factual support. F6B addressed selected context problems on **fresh authored development contrasts**, not by tuning/regrading the frozen F5 test. Its private hybrid route went from withholding 0/20 to 20/20 unsupported candidates and from 7/8 to 8/8 eligible first results on that small challenge; the gate can also omit valid findings outside its vocabulary.

[Full held-out results](docs/f5-results.md) · [Frozen plan](evaluation/f5-plan.json) · [Actual aggregate JSON](evaluation/f5-test-results.json) · [Private-workspace development results](docs/f6b-validation.md)

## Run locally

Prerequisites: Git, Python 3.12, Node.js 24. From a fresh clone:

```powershell
git clone https://github.com/likith4sai/casematch.git
cd casematch
python scripts/run_local.py --setup
```

Open <http://127.0.0.1:8000>. This works on the included fictional corpus without any external data or weights. Stop with Ctrl+C.

| Goal | Command after base setup |
|---|---|
| Keyword retrieval | `python scripts/run_local.py` |
| First-time BGE setup | `python scripts/run_local.py --setup-ml` |
| Semantic and hybrid | `python scripts/run_local.py --semantic` |
| First-time Qwen setup (after BGE setup) | `python scripts/run_local.py --semantic --setup-rag` |
| Full local live research on supplied fictional inputs | `python scripts/run_local.py --semantic --rag --live` |
| Separate private fictional collection | `python scripts/run_local.py --private --semantic` |

The first BGE setup downloads approximately 67 MB of weights plus dependencies; Qwen and its runtime are downloaded separately (approximately 443 MB on Windows). With no model, omit the corresponding flags. For the private workspace, open <http://127.0.0.1:8001>, enter the access code from the terminal, and **Load 4 fictional examples**. Do not share the code. To opt into the separate source-screened 21-report preview, the private data release must already be installed; add `--literature` to a non-private invocation. That corpus is intentionally not part of GitHub, and **isn't required** for live metadata discovery.

[Detailed workflows and reproduction](docs/local-workflows.md) · [Private workspace lifecycle](docs/f6b-validation.md) · [Deploy an allowlisted public package](docs/f7-deployment.md)

## Engineering and release

- Bounded input, explicit remote-consent gates, source identity checks and safe degradation when providers or inference fail.
- No case-query persistence by the application. Local mode does not send case descriptions to model APIs. Public hosting and external literature APIs may log requests.
- Public entrypoint excludes private imports, dynamically screened article text and Qwen. Optional hosted AI is called only with an explicitly accepted, supplied fictional scenario and eligible fictional source passages; invalid model output abstains and transport failure falls back to rules. The export script builds an allowlisted source package; never deploy the full repository or private `data/`.
- Tests cover input validation, canonical citations, retrieval, context, document lifecycle, local access protections and public route isolation. [CI workflow](.github/workflows/ci.yml) runs both regression suites, TypeScript/Vite build and an isolated public-export smoke test without clinical data or model downloads.

```powershell
.\.venv\Scripts\python.exe -m pip install -r apps/api/requirements-test.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m unittest discover -s apps/api/tests -v
npm.cmd --prefix apps/web run build
```

The actual model and browser smoke checks are documented in [F7 deployment](docs/f7-deployment.md); automated regression tests do not imply a fresh external benchmark or clinical approval.

## Repository guide

| Location | Responsibility |
|---|---|
| `apps/api/` | Retrieval, context, evidence comparison, live adapters and isolated API entrypoints |
| `apps/web/` | Shared UI for all three workspaces |
| `scripts/` | Local launcher, model integrity setup, public export and evaluation |
| `evaluation/` | Frozen protocols, aggregate measurements and authored examples |
| `docs/` | Reproduction, architecture, phase results and engineering decisions |
| `pipelines/`, `tests/` | Historical acquisition/eligibility code and regression coverage |

**Limitations:** narrow public topic allowlist, title-only discovery, incomplete external relevance judgments, context vocabulary/negation errors, false abstention, no independent clinical evidence review, no clinical deployment, no public full-text RAG or uploads. The 21-report preview remains private. Hobby quotas, cold starts and provider failures may restrict availability. The public demo is a portfolio product release, not a hospital deployment.

[Data provenance](docs/data-provenance.md) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Implementation checklist](docs/implementation-checklist.md) · [Security scope](docs/f8-release.md)

CaseMatch source licensing remains the owner's decision; public GitHub access does not grant a software license. Third-party software, models and dataset-derived materials retain their respective terms.
