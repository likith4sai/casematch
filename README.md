# CaseMatch — local clinical literature explorer

CaseMatch is a local research prototype for finding published case reports with hybrid retrieval and comparing fictional descriptions with source passages. It supports private literature review and citation-grounded RAG. Never enter real patient information. The corpus is pending independent review. Do not use this tool for diagnosis or treatment.

## Live portfolio demo (F7)

**[Try CaseMatch online](https://casematch-research-demo.vercel.app/)** — deployed on Vercel Hobby with actual pinned BGE CPU inference. Try the five supplied fictional scenarios, compare explicit findings and open canonical fictional passages, or select a live Europe PMC literature topic and inspect publication metadata and original PubMed links. No login required.

The public demo deliberately accepts supplied examples only. It does not import documents, retrieve published full text, enable Qwen or allow free-form input. The full federated search, source-screened local Qwen RAG and private fictional report workspace remain separate and local. See [deployment validation](docs/f7-deployment.md) and [ADR 0024](docs/decisions/0024-public-portfolio-deployment.md). No real patient information or clinical use.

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

## Private case workspace (F6A/F6B)

A separate local collection for importing and comparing your own **fictional, non-identifying** reports. It reuses the existing retrieval and source comparison pipeline without calling live literature providers or the Qwen subprocess.

```powershell
python scripts/run_local.py --private --semantic
```

Open **http://127.0.0.1:8001**. Enter the per-launch access code displayed in the terminal (do not share it). Load four fictional examples or import TXT (one report per file) / CSV (header `title,text`). Search the imported collection with BM25, semantic or hybrid retrieval, inspect exact source passages, and compare findings. Up to 50 reports and 600 passages. With no local model, omit `--semantic`. No new setup packages or downloads are required for the existing installation.

Private search now withholds reports without a recognized compatible feature or with detected opposing polarity/side. Review withheld reports using the collection’s **View report** action. This limited vocabulary/wording gate may omit relevant reports. Remove individual reports, clear the collection, or **End session**. Reports and indexes remain in RAM. Fifteen minutes of inactivity, eight hours total, session end or server termination clears app references. Unlocking replaces the previous browser token; reload requires the terminal code. Original files remain unchanged. This is a single-owner loopback capability, not a hospital identity or patient-record system. No secure erasure, persistent storage, remote access or genuine patient data. The existing research-literature workspace remains on port 8000.

See [F6A validation](docs/f6a-validation.md), [F6B validation](docs/f6b-validation.md) and [ADR 0023](docs/decisions/0023-private-access-and-supported-retrieval.md) for actual development measurements, limits and threat model. F5 historical results remain unchanged; reproduce at its original checkpoint, not with the F6B context rules.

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

## Live literature discovery and evidence preview (Phase 4B3)

With the existing Phase 4A local setup:

```powershell
python scripts/run_local.py --literature --semantic --rag --live
```

Select **Live literature** to search Europe PMC and PubMed. Live discovery is disabled by default; offline search has no external requests. The live input is separate from the offline case description: enter 1–4 comma-separated hypothetical clinical keyword phrases, each 1–5 alphabetic words, and explicitly confirm both non-identifying input and sending those phrases to the providers. Provider requests may be processed or logged by the providers. Never enter actual patient information; syntactic checks are not a PHI detector.

Two sources are queried concurrently, up to 20 records per source, with a single batched PubMed metadata request. Case report type, returned identifiers and available status signals are screened, with conflicting crosswalks excluded. The existing local BM25 and BGE rank bibliographic **titles**, not full-text case descriptions. Up to eight matching/ranked candidates are displayed, with per-source and distinct counts. Metadata-only results link to their original publications; they are not approved evidence and cannot directly enter RAG. No new packages, weights, credentials, paid API or private data download needed. Provider failures yield partial or unavailable results, never invented or silently substituted cases. Switch back to **Offline cases** to use the existing local comparison.

NCBI recommends registering the application's contact details; set a genuine maintainer address locally with `$env:CASEMATCH_NCBI_EMAIL = "your-registered-email@example.com"` if available. The app writes no submitted descriptions, keywords or upstream responses to disk. A single bounded in-memory live result context binds the current selection to the submitted query, expires for use after 15 minutes and is replaced by the next search or dropped at process exit. Do not publish this loopback-only development service.

After a live search, deliberately select one or two displayed publications with PMC identifiers and DOIs. Click **Review selection** to move to the adjacent evidence screening panel, confirm the private preview, and click **Screen & compare evidence**. No result is preselected. The acquisition path uses the official PMC OAI-PMH front-matter endpoint for a rights/identity/status preflight before requesting full-text XML through the same API. It accepts only explicit CC BY 4.0 article-text licensing, checks the full article again, and looks for single adult case structure, direct written publication consent and short matching observations. Unsupported sources are held with reasons, not treated as evidence. Source observations are ephemeral, exact short excerpts with normalized whitespace/omitted inline references, author attribution, copyright and license links. The same BGE/BM25 hybrid ranking and Qwen ID selector operate only on the screened observations. No external model calls. Up to two reports, up to two requests per report, no automatic retry. Internet/network timeouts and low coverage are expected; selected evidence remains visible if local generation abstains or is unavailable.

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

The one-time download is approximately 443 MB on Windows. No extra pip packages, GPU, API key or cloud provider. After an offline search, click **Select with Qwen**. The LLM selects up to three canonical evidence IDs from a bounded set of retrieved observations; only server-owned passage text, heuristic context-matched features and provenance are displayed. No free-form medical claims. Phase 4B3 filters contradictory, historical, uncertain or other-experiencer matches; recognized clinical phrases may provide partial support. A bounded rule set cannot resolve every assertion, negation, temporal relationship or clinical synonym, and may reject valid evidence.  The local process has a 90-second timeout; it abstains or returns an explicit unavailable state on insufficient evidence, malformed selection or runtime failure. This is a conservative pilot, not validated clinical comparison or automated fact-checking. The app does not save queries, but prompt text is temporarily passed to the local child process and may be visible to OS process monitoring. Use fictional, non-identifying case descriptions only.

If generation setup or inference fails, run the existing `python scripts/run_local.py --literature --semantic` command. Do not repeatedly download weights; a completed valid local file is reused. See [Phase 3 validation](docs/phase3-validation.md).

## Retrieval quality and evaluation (Phase 4B3)

The live hybrid ranker applies a small phrase-context adjustment and demotes pure explicit contradictions; raw BM25/BGE and the existing offline broad case ranker are retained. Existing federated requests, license/consent/privacy gates and models are unchanged. For both live and offline RAG, source evidence is screened before Qwen selection for matching assertion context, phrase coverage and explicit conflicts. Missing features are not inferred. The UI labels context matches as heuristic, not clinical equivalence. Exact live keyword phrases are still sent to the source APIs; the local context logic is not a remote retrieval expansion.

The author-created diagnostic benchmark contains 12 hypothetical queries and 60 graded passage pairs across neurology, respiratory, cardiology, gastrointestinal and other scenarios, including two no-support pools. The earlier 36 known-target queries were used to compare the ranking adjustment with the existing offline ranker; the latter was retained to avoid a measured regression. Actual local LLM probes and the targeted real-source regression are documented in [Phase 4B3 validation](docs/phase4b3-validation.md). This is an engineering benchmark, not independent clinical accuracy or public-release approval.

Optional reproduction (existing v2 evaluation data and local models required, no remote requests):

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_context.py --llm --output data/casematch-evaluation-v2/context-local.json
```

The committed [synthetic benchmark](evaluation/context_benchmark.json) and [run results](evaluation/context-results.json) contain no new patient narrative or downloaded source text. No need to reproduce for regular application use. See [ADR 0014](docs/decisions/0014-contextual-evidence.md).

## Research workspace (Phase 4C)

The compact interface keeps publication results, selected titles, screening consent, source holds and citations in one workspace. On small screens, the review action moves keyboard focus to the screening panel. Query or ranking edits clear stale results. Local browser protections reject cross-origin API requests, restrict loaded resources, prevent framing and disable forwarded-address trust in the launcher. They are not public authentication or deployment security. No changes to retrieval, models, source checks or stored data. See [Phase 4C validation](docs/phase4c-validation.md) and [ADR 0015](docs/decisions/0015-research-workspace-release-protections.md).

## External retrieval benchmark (F1)

[Development measurements and optional reproduction](docs/f1-benchmark.md) · [Incremental architecture](docs/decisions/0016-flagship-benchmark.md). A private research evaluator checks the 60,406-document R2MED PMC-Clinical corpus and compares BM25 with BGE and RRF on a fixed lexical shortlist. The test partition remains reserved. These documents are separate from the app's searchable corpus. No setup change is needed to run the app.

## Local feature review (F2)

In **Offline cases**, enter and confirm a fictional description, then choose **Review extracted features locally**. Expand a term to check its source wording. The preview does not submit a literature search or change ranking. [Measurements and limitations](docs/f2-validation.md) · [Decision](docs/decisions/0017-local-feature-review.md).

## Candidate and passage retrieval (F3A)

[Measured comparisons](docs/f3a-retrieval.md) · [Experiment plan](evaluation/f3a-plan.json) · [Decision](docs/decisions/0018-candidate-and-passage-retrieval.md). Development-only experiments compare independent candidate generation with later-passage scoring on fixed shortlists. The application and its installation are unchanged.

## Offline conflict review (F3B)

A **Possible conflict** notice identifies a passage that reports the opposite of a recognised symptom in a fictional query. For example, try “Sudden left-sided hearing loss for two days. No vertigo. History of migraine. MRI planned.” In the 21-report preview, inspect PMC9762102-E1. Such reports remain readable and are excluded from offline AI comparison. A missing warning never establishes agreement. No new installation is needed. [Development results](docs/f3b-results.md) · [Decision](docs/decisions/0019-offline-conflict-review.md).

## Explainable comparison (F4)

After an offline search, **Compare findings** shows what each report says about recognised features. Pick a report or follow an E-number to the exact passage. An explicit negative differs from an unmentioned finding. A shared finding can differ in duration, onset or side.

**Show key passages** picks up to three passages across eligible reports without a generator. **Select with Qwen** runs the existing local selector on the same options. In live mode the comparison covers screened excerpts only. [Selection measurements and limitations](docs/f4-results.md) · [Decision](docs/decisions/0020-feature-evidence-alignment.md).

## Frozen evaluation (F5)

[Full measured results](docs/f5-results.md) · [Locked retrieval protocol](evaluation/f5-plan.json) · [Decision](docs/decisions/0021-frozen-evaluation.md). The 87 eligible reserved PMC-Clinical queries did not confirm the experimental BM25 + LSA / BGE best-two pipeline. F1 RRF achieved .1425 test nDCG@10 versus .1280 for the lead. The new fictional evidence challenge also exposed unsupported negative matches from undocumented findings. The working F4 application and existing safety boundaries remain unchanged. The test split is closed to tuning. Private document ingestion is a separate proposed F6A feature; clinical record handling is not authorized by these experiments.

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
