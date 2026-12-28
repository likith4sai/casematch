# CaseMatch — local clinical literature explorer

CaseMatch is a research/education project intended for finding and comparing published clinical case reports with hybrid retrieval and evidence-grounded RAG. **Phase 3 supports fictional and private literature retrieval, optional local embeddings and constrained extractive RAG:** no publicly approved clinical corpus, diagnosis or treatment functionality. Never enter patient-identifying information or actual patient records.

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

Place the separately supplied Phase 2A data directory at `data/casematch-literature-v1/` (ignored by Git). With the original setup complete:

```powershell
python scripts/run_local.py --literature
```

The application uses five source-screened published reports, 15 paraphrased observations, provenance and source links in this explicit local-only mode. Review is pending; no public release authorization. A missing or changed payload prevents startup; no silent fictional fallback. Never commit the private data directory. Return to fictional mode by starting without the flag.

## Local semantic and hybrid retrieval (Phase 2B)

With the existing base setup and private Phase 2A corpus in place, install the optional CPU inference stack and download the pinned, hash-checked BGE small ONNX release once:

```powershell
python scripts/run_local.py --literature --setup-ml
```

Later starts use `python scripts/run_local.py --literature --semantic`. Select BM25, BGE semantic or hybrid in the app. No model API token, cloud account, GPU or training required. Setup needs internet and about 67 MB of model weights plus Python packages; subsequent retrieval is local. If model setup fails, use `python scripts/run_local.py --literature` for BM25. If inference fails, the response explicitly falls back to BM25. Dense retrieval ranks candidates even for unrelated queries; ranks do not represent clinical probabilities.

Optional reproducible evaluation (requires the private evaluation directory supplied separately and a previously set-up model):

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_retrieval.py --output data/casematch-evaluation-v1/results-local.json
```

See [Phase 2B validation](docs/phase2b-validation.md) for the measured pilot results and limitations. Do not publish the private corpus, evaluation artifacts or weights in Git.

## Local citation-grounded comparison (Phase 3)

After Phase 2B semantic setup, download the pinned Qwen model and CPU llama.cpp runtime once (Windows x64 or Linux x64):

```powershell
python scripts/run_local.py --literature --semantic --setup-rag
```

Later starts:

```powershell
python scripts/run_local.py --literature --semantic --rag
```

The one-time download is approximately 443 MB on Windows. No extra pip packages, GPU, API key or cloud provider. Search as usual, then click **Generate evidence comparison**. The LLM selects up to three canonical evidence IDs from a bounded set of retrieved observations; only server-owned passage text, overlap words and provenance are displayed. No free-form medical claims. The local process has a 90-second timeout; it abstains or returns an explicit unavailable state on insufficient evidence, malformed selection or runtime failure. This is a conservative pilot, not validated clinical comparison or automated fact-checking. The app does not save queries, but prompt text is temporarily passed to the local child process and may be visible to OS process monitoring. Use fictional, non-identifying case descriptions only.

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
