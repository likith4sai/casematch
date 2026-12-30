# F8 — technical audit and portfolio release

Scope: the isolated portfolio research product, not a clinical or hospital deployment. The F7 checkpoint is `3380094` on `restart/local-first`. Review preserves the validated retrieval, local inference, research test split and private-mode architecture.

## Findings and disposition

| Finding | Disposition |
|---|---|
| CI exercised only the old acquisition path | Run both regression suites, production UI build and isolated public export smoke; pin existing NumPy in test requirements. No model download in CI. |
| Root README and architecture still described obsolete pre-release plans | Replace with a current project overview, three separate workflows, runnable commands, full frozen results and their limitations. Preserve local reproduction detail in a separate guide. |
| Browser bundle held abbreviated third-party license markers | Retain full installed React/React DOM/Scheduler MIT notice through minification; enforce presence before public export. |
| Public release risk from private inputs and data | Keep the separate F7 entrypoint, fixed scenarios and metadata topics, and the explicit source export. No clinical narratives, imported records, evaluation corpus, secrets or Qwen weights in deployment. |
| Research lead failed held-out quality criteria | No new retrieval/model change, no replay or tuning of the frozen test. Retain baseline and disclose recall/support failures. |

## Actual validation

A clean source snapshot of the F7 tree plus F8 changes was exported without ignored data, weights or local build files. Python regressions used the existing implementation-host environment; fresh npm dependencies came from the lockfile. Tests did not download models or query live providers.

| Check | Observed result |
|---|---|
| Historical acquisition/eligibility regression suite | 153 passed |
| Application, evaluator, context and public/private boundary regression suite | 125 passed |
| React/TypeScript production build from clean snapshot | Passed; Vite 7.3.8, 32 transformed modules |
| npm vulnerability advisory audit (existing lockfile) | 0 reported vulnerabilities |
| Public allowlisted export | Passed; 27 source files including full browser license notice |
| Isolated API without weights or private data | Five fictional cases; explicit BM25 fallback; generation unavailable; private import and live evidence endpoints returned 404 |
| Git whitespace check | Passed |
| Tracked source/history path exposure check | No tracked private data directory, model weights, `.env` or common key-pattern matches found in scanned current source. Scoped heuristic, not a comprehensive secret scan or penetration test. |

The separate F7 actual hosted CPU inference and browser demonstration validated BGE, hybrid retrieval, canonical evidence navigation and Europe PMC metadata search. See [F7 deployment](f7-deployment.md). The F8 changes do not alter the AI runtime or ranking behavior.

On 30 December 2026, the new allowlisted production package was deployed to the existing verified Vercel Hobby project (deployment `dpl_65i9zd7dNoyM3jMr7eCzz3QTrxJv`). Vercel reported READY and assigned the existing [production alias](https://casematch-research-demo.vercel.app/). Direct production homepage and status requests returned HTTP 200. The homepage referenced the license-preserving new asset `index-DbZrzdHZ.js`; status reported BGE-small-en-v1.5 ready, BM25/semantic/hybrid available, five fictional cases, generation unavailable and Europe PMC live discovery enabled. Restrictive response security headers were present. The unchanged F7 browser interaction sequence was not repeated.

## Portfolio claims and limitations

- The application is built around BM25, BGE ONNX embeddings, hybrid fusion, structured feature/context checks and source-linked comparison. Qwen/llama.cpp is optional in local literature mode only. Public demonstration runs rules on fictional passages, not public clinical RAG.
- Reproducible research used a 60,406-document corpus and 87 eligible frozen queries. The baseline RRF nDCG@10 was 0.1425; the experimental candidate/passage lead achieved 0.1280 with lower Recall@20 (0.1983 vs 0.2634). The experimental model was not promoted. See [F5](f5-results.md) and its data limitations.
- F5 supported links were 22/24 (rules) and 23/26 (Qwen), despite exact citation identities in all 13 and 15 emitted citation instances respectively. Both abstained correctly 4/5 times. These are small authored evaluation cases, not clinical accuracy.
- F6B reduced unsupported private candidates on an authored development challenge; no generalization claim. The workspace is a single-owner fictional-data session, not secure hospital software.
- Source approval, real-patient processing authorization, independent clinical/privacy validation, comprehensive legal and security review, and production-scale service guarantees are outside this release. The owner's software license remains undecided. Public source visibility is not a software-license grant. Free hosting has quotas and may be unavailable.

## Reproduce the demonstration

Start with the [portfolio README](../README.md), use the supplied acute-fever, negation and unsupported scenarios, inspect the evidence map and exact source passages, then choose a live topic and open the bibliographic results. The local private workspace shows a different capability: imported fictional documents remain in a bounded RAM-only local session. Keep these workflows distinct when presenting the project.
