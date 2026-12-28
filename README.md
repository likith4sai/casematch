# CaseMatch — local clinical literature explorer

CaseMatch is a research/education project intended for finding and comparing published clinical case reports with hybrid retrieval and evidence-grounded RAG. **Phase 2A supports a fictional default and private literature preview:** no publicly approved clinical corpus, embeddings, generative AI, diagnosis or treatment functionality. Never enter patient-identifying information or actual patient records.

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
