# CaseMatch — local clinical literature explorer

CaseMatch is a research/education project intended for finding and comparing published clinical case reports with hybrid retrieval and evidence-grounded RAG. **Phase 4B2 adds opt-in live publication discovery and on-demand private source-screened evidence comparison using the existing local embeddings and constrained extractive RAG:** no publicly approved clinical corpus, diagnosis or treatment functionality. Never enter patient-identifying information or actual patient records.

## Run locally (Windows PowerShell)

From the cloned repository root, using Python 3.12 and Node 24:

```powershell
python scripts/run_local.py --setup
```

First run downloads the pinned Python runtime dependencies and npm lockfile dependencies, creates a local virtual environment, builds the UI, and starts Uvicorn **on 127.0.0.1 only**. Open **http://127.0.0.1:8000**. Internet access is needed for setup, not for search. Press Ctrl+C to stop. Later starts:

```powershell
python scripts/run_local.py
```

Select a sample, confirm fictional/non-identifying input, search for matches and open a case's evidence. The default corpus is fictional and has no external citations. BM25 is lexical relevance, not a diagnosis or probability. The app does not persist search descriptions, but users must not enter private data. Do not expose the development server publicly.

## Private literature preview

Place the separately supplied Phase 4A data directory at `data/casematch-literature-v2/` (ignored by Git). The five-report v1 directory remains supported when v2 is absent; a present but invalid v2 fails closed. With the original setup complete:

```powershell
python scripts/run_local.py --literature
```

The expanded application uses 21 source-screened published reports, 63 paraphrased observations, provenance and source links in this explicit local-only mode. Review is pending; no public release authorization. A missing or changed payload prevents startup; no silent fictional fallback. Never commit the private data directory. Return to fictional mode by starting without the flag.

## Local semantic and hybrid retrieval (Phase 2B)

With the existing base setup and private Phase 2A corpus in place, install the optional CPU inference stack and download the pinned, hash-checked BGE small ONNX release once:

```powershell
python scripts/run_local.py --literature --setup-ml
```

Later starts use `python scripts/run_local.py --literature --semantic`. Select BM25, BGE semantic or hybrid in the app. No model API token, cloud account, GPU or training required. Setup needs internet and about 67 MB of model weights plus Python packages; subsequent retrieval is local. If model setup fails, use `python scripts/run_local.py --literature` for BM25. If inference fails, the response explicitly falls back to BM25. Dense retrieval ranks candidates even for unrelated queries; ranks do not represent clinical probabilities. For v2, hybrid returns no candidates if there is no literal keyword match; semantic-only exploration remains available with an uncertainty warning. Results display at most eight candidates. This is a conservative presentation rule, not calibrated rejection.

Optional reproducible evaluation (requires the private evaluation directory supplied separately and a previously set-up model):

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_retrieval.py --output data/casematch-evaluation-v1/results-local.json
```

See [Phase 2B validation](docs/phase2b-validation.md) for the measured pilot results and limitations. Do not publish the private corpus, evaluation artifacts or weights in Git.

## Expanded corpus evaluation (Phase 4A)

The existing Phase 2B/3 runtime and weights are reused; no new setup is needed. Start with `python scripts/run_local.py --literature --semantic --rag`. The private v2 evaluation package contains frozen queries and measured results. Optional reproduction (no need to rerun for normal use):

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_retrieval_v2.py --output data/casematch-evaluation-v2/results-local.json
```

See [Phase 4A validation](docs/phase4a-validation.md). The original hybrid fusion was retained because the tested terminology variant did not improve development results. The pilot is source-known, not an independent clinical benchmark.

## Live literature discovery and evidence preview (Phase 4B2)

With the existing Phase 4A local setup:

```powershell
python scripts/run_local.py --literature --semantic --rag --live
```

Select **Live literature** to search Europe PMC and PubMed. Live discovery is disabled by default; offline search has no external requests. The live input is separate from the offline case description: enter 1–4 comma-separated hypothetical clinical keyword phrases, each 1–5 alphabetic words, and explicitly confirm both non-identifying input and sending those phrases to the providers. Provider requests may be processed or logged by the providers. Never enter actual patient information; syntactic checks are not a PHI detector.

Two sources are queried concurrently, up to 20 records per source, with a single batched PubMed metadata request. Case report type, returned identifiers and available status signals are screened, with conflicting crosswalks excluded. The existing local BM25 and BGE rank bibliographic **titles**, not full-text case descriptions. Up to eight matching/ranked candidates are displayed, with per-source and distinct counts. Metadata-only results link to their original publications; they are not approved evidence and cannot directly enter RAG. No new packages, weights, credentials, paid API or private data download needed. Provider failures yield partial or unavailable results, never invented or silently substituted cases. Switch back to **Offline cases** to use the existing local comparison.

NCBI recommends registering the application's contact details; set a genuine maintainer address locally with `$env:CASEMATCH_NCBI_EMAIL = "your-registered-email@example.com"` if available. The app writes no submitted descriptions, keywords or upstream responses to disk. A single bounded in-memory live result context binds the current selection to the submitted query, expires for use after 15 minutes and is replaced by the next search or dropped at process exit. Do not publish this loopback-only development service.

After a live search, select one or two displayed publications with PMC identifiers and DOIs, confirm the private preview, and click **Screen & compare evidence**. The acquisition path uses the official PMC OAI-PMH front-matter endpoint for a rights/identity/status preflight before requesting full-text XML through the same API. It accepts only explicit CC BY 4.0 article-text licensing, checks the full article again, and looks for single adult case structure, direct written publication consent and short matching observations. Unsupported sources are held with reasons, not treated as evidence. Source observations are ephemeral, exact short excerpts with normalized whitespace/omitted inline references, author attribution, copyright and license links. The same BGE/BM25 hybrid ranking and Qwen ID selector operate only on the screened observations. No external model calls. Up to two reports, up to two requests per report, no automatic retry. Internet/network timeouts and low coverage are expected; selected evidence remains visible if local generation abstains or is unavailable.

Try **Hearing loss**, then select PMID **36536304** (PMC9762102) if returned. This was the known-source actual inference smoke test; provider results may change. The source was previously in the private v2 corpus but this test used the fictional-only offline corpus to confirm new live acquisition, not a cached local record. No manual review, de-identification guarantee, publication status certainty, clinical validation, or public-release permission; source links may retain patient linkability and providers may log requests. This research preview must stay loopback-only. Crossref/status enrichment and broader evaluated evidence coverage remain follow-up work.

See [Phase 4B1 validation](docs/phase4b1-validation.md), [Phase 4B2 validation](docs/phase4b2-validation.md), [ADR 0012](docs/decisions/0012-federated-metadata-discovery.md) and [ADR 0013](docs/decisions/0013-live-evidence-preview.md).

## Local citation-grounded comparison (Phase 3)

After Phase 2B semantic setup, download the pinned Qwen model and CPU llama.cpp runtime once (Windows x64 or Linux x64):

```powershell
python scripts/run_local.py --literature --semantic --setup-rag
```

Later starts:

```powershell
python scripts/run_local.py --literature --semantic --rag
```

The one-time download is approximately 443 MB on Windows. No extra pip packages, GPU, API key or cloud provider. Search as usual, then click **Generate evidence comparison**. The LLM selects up to three canonical evidence IDs from a bounded set of retrieved observations; only server-owned passage text, overlap words and provenance are displayed. No free-form medical claims. Phase 4A rejects comparisons where only generic imaging/test words support a candidate; this may also reject valid synonym-only or imaging-only matches. The local process has a 90-second timeout; it abstains or returns an explicit unavailable state on insufficient evidence, malformed selection or runtime failure. This is a conservative pilot, not validated clinical comparison or automated fact-checking. The app does not save queries, but prompt text is temporarily passed to the local child process and may be visible to OS process monitoring. Use fictional, non-identifying case descriptions only.

If generation setup or inference fails, run the existing `python scripts/run_local.py --literature --semantic` command. Do not repeatedly download weights; a completed valid local file is reused. See [Phase 3 validation](docs/phase3-validation.md).

## Application checks

From the root, after setup:

```powershell
.\.venv\Scripts\python.exe -m pip install -r apps/api/requirements-test.txt
.\.venv\Scripts\python.exe -m unittest discover -s apps/api/tests -v
npm.cmd --prefix apps/web run build
```

Original offline acquisition tests remain separate: `npm.cmd run check` (not a prerequisite to run the app). On POSIX use `.venv/bin/python` instead.

## Architecture and progress

- [Local-first architecture](docs/architecture.md)
- [Private literature preview decision](docs/decisions/0008-private-literature-preview.md)
- [Phase 1B decision record](docs/decisions/0007-local-first-vertical-slice.md)
- [Implementation checklist](docs/implementation-checklist.md)
- [Engineering guardrails](AGENTS.md)
- [Data provenance](docs/data-provenance.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

Legacy acquisition, extraction, eligibility, historical decisions and artifact tools are preserved. No Kaggle checkpoints or cloud credentials are required. Source license for CaseMatch itself remains undecided. No deployment or public data release is authorized by this milestone.
