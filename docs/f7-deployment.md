# F7 — Public deployment validation (30 December 2026)

## Live public link

**https://casematch-research-demo.vercel.app/**

Vercel project `casematch-research-demo`, owner's verified Hobby team; production deployment `dpl_bVoaqajJkrgmex7ZMTYDn8Lf6x4e` reported READY. Source-file upload (27 items); not a Git-linked automatic deployment. No paid plan or paid add-ons enabled. Hobby allowances and upstream availability still apply.

## Actual verification

| Check | Observed result |
| --- | --- |
| API regression suite | 125 tests passed (F7 added 5, prior suite 120) |
| TypeScript + Vite | Production build passed (32 modules) |
| Vercel remote build | Python 3.12; downloaded and hash-verified pinned model; build completed in 8 seconds; reported bundle 270.89 MB before dependency optimization |
| Public homepage | HTTP 200, built frontend with restrictive headers |
| Hosted status | HTTP 200, `semantic_state: ready`, all 3 retrieval modes, five fictional fixtures, Qwen unavailable, Europe PMC |
| Browser hybrid search | "Acute fever" authored query: FIC-002 ranked #1, explicit shared fever/productive cough |
| Browser comparison and citation navigation | Rule-selected FIC-002-E1, exact text in fixture, clicked citation focused original passage |
| Browser live discovery | "hearing loss, vertigo, vertebral artery dissection": 6 returned screened metadata records / 6 distinct PMIDs; PubMed/PMC original links; hybrid ranking; provider state Returned |
| Local actual semantic smoke | BGE ready; fever query FIC-002 #1; negated cough sample FIC-004 #1; unsupported abdominal sample abstained with zero citations. Local status init 4.414 s, searches 0.092–0.111 s, rule comparisons 0.127–0.156 s (single implementation-host run; not cloud latency) |
| Local API public boundaries | Disallowed inputs, missing consent, private and live evidence routes, source IDs, origin, exact citation support and fixed-topic cache covered by tests |

Actual public browser flow was tested without a Vercel login. Hosted title ranking remains bibliographic relevance, not validated clinical similarity. The six-result example is live discovery, not a benchmark score. The F5 frozen test was not rerun/tuned. This is a bounded portfolio demo; not hospital-ready or a privacy/security certification.

## Run the full local app (Windows)

Existing setup/data remains unchanged.

```powershell
python scripts/run_local.py --literature --semantic --rag --live
# Separate private import workspace in a different invocation:
python scripts/run_local.py --private --semantic
```

The local workspace stays loopback-only and fictional input only. The public deployment excludes Qwen weights/runtime, local private corpora, user reports, evaluation data and credentials. Public evidence comparison is rule-based using invented passages; no public text from actual reports. Europe PMC metadata discovery supports six fixed topics, with original PubMed links. Full two-provider metadata acquisition and source-screened Qwen comparison remain on the local install.

## Reproduce the hosted release

Run from the repository root in PowerShell (after the existing setup). Build a fresh directory **outside** the repository; choose a different path if one already exists.

```powershell
npm.cmd --prefix apps/web run build
python scripts/export_public.py ..\casematch-public-release
cd ..\casematch-public-release
npx.cmd vercel@69.10.0 --prod
```

Only select the existing `casematch-research-demo` project on the verified Hobby account; do not enable paid enhancements. For later deployments, keep the production project stable; never deploy the original working directory. The already deployed release does not require these commands. Confirm free-plan limits at deployment time. No API keys are required. See [ADR 0024](decisions/0024-public-portfolio-deployment.md).

## Remaining

- F8 final repository presentation, release review, production branch and portfolio documentation/recorded demo.
- Public mode is intentionally narrower: fixed scenarios/topics, no uploads, no dynamic real-source evidence, no Qwen. Source rights, clinical review, genuine patient-data authorization and enterprise identity remain unresolved and are not part of the portfolio deployment.
- Per-instance limits and topic caching cannot guarantee a global quota, scalability or availability. Do not advertise unlimited use. Observe Hobby usage; if quota is exhausted the demo may stop. No automatic deployment from GitHub yet.
