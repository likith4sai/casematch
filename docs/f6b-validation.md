# F6B — Private workspace access, lifecycle and relevance validation

Base: F6A commit `9104f3c`. No new dependencies or weights. Published discovery retains the existing architecture. F6A owner screenshots confirmed four-session-example import, actual BGE hybrid search and the correct auditory case at rank 1; they also showed all three unrelated reports. This phase addresses that behavior without rerunning the F5 frozen benchmark.

## Actual measured fresh development results

Ten original fictional query groups, 29 reports, 9 explicitly eligible report/query pairs covering 8 query groups. The other 20 candidates lack compatible recognized support, including one literally relevant but out-of-vocabulary example deliberately marked unsupported by the conservative policy. Two scenarios have no eligible reports. These are **authored development contrasts**, not clinical relevance labels, independent held-out judgments or suitable estimates of performance on arbitrary case reports.

Same pinned BGE ONNX CPU inference for baseline and candidate, same scenarios, same actual BM25/semantic/hybrid search and rule-based canonical selection. Linux implementation environment, existing F5 seccomp helper blocked creation of sockets/outbound connections during inference (no model download). Results are pre-change F6A versus F6B. No F5 queries, split or score files changed or replayed.

| Measure | BM25 F6A → F6B | Semantic F6A → F6B | Hybrid F6A → F6B |
| --- | ---: | ---: | ---: |
| Eligible reports retrieved (9) | 8 → 9 | 9 → 9 | 9 → 9 |
| Unsupported candidates withheld (20) | 6 → 20 | 0 → 20 | 0 → 20 |
| Top result eligible (8 answerable groups) | 6 → 8 | 4 → 8 | 7 → 8 |
| Correct abstention (2 unsupported groups) | 2 → 2 | 2 → 2 | 2 → 2 |
| Supported emitted links / all emitted links | 12/12 → 13/13 | 9/13 → 13/13 | 13/13 → 13/13 |
| Distinct supported features covered (13) | 12 → 13 | 9 → 13 | 13 → 13 |
| Canonical citation identity/text | 7/7 → 8/8 | 8/8 → 8/8 | 8/8 → 8/8 |

This run does not show hybrid citation support improving over its already-correct baseline on these contrasts. The observed hybrid benefit is withholding unsupported candidates and one extra eligible first result. The literal out-of-vocabulary candidate is withheld by all F6B methods: this is a real limitation rather than a claim of perfect relevance. F5's independent benchmark generalization question remains unresolved. The supplied [development results](../evaluation/f6b-development-results.json) include per-scenario outcomes. Do not use the authored metrics as clinical accuracy or independent benchmark scores. Baseline and candidate per-query elapsed observations were on shared hosted CPU, not a controlled Windows latency study.

## Engineering checks

- Final full regression suite: **120 tests passed** (111 prior plus 9 added). New coverage includes no unauthenticated report access, code and host/origin rejection, token rotation, idle/absolute expiry with injected clock, non-renewing checks and invalid unlocks, end and clear, documentation vs negation, postposed history, synonym-only retrieval, and canonical rule selection. Real 15-minute wall-clock idle delay was not waited out; tested expiry with controlled monotonic time and actual browser end/revocation.
- Final TypeScript and Vite 7.3.8 build passed.
- Actual Chromium browser smoke against private mode with existing BGE: bad code rejected, correct code unlocks, four sample reports import, hearing-loss/vertigo query shows the one supported auditory case and withholds three unsupported candidates, rule selector returns canonical passage, direct report view, prior browser token revoked on second unlock, reload requires unlock and collection retained, 390px viewport no horizontal overflow, end clears and re-unlock empty. Verified no localStorage or sessionStorage entries. Browser external requests blocked by test harness. The final small documentation-cue and stale-check callback change was covered by final API tests/build, after this browser smoke. A separate final-build browser smoke opened the existing fictional workspace on port 8000 and completed BM25 search without the private unlock. Browser UI timing is not a security audit.

## Owner acceptance

Apply the F6B patch after F6A. Stop any existing CaseMatch process. Run:

```powershell
python scripts/run_local.py --private --semantic
```

Use http://127.0.0.1:8001. The terminal displays **Private workspace access code**. Copy the code into the unlock form only, never into chat, screenshots, Git or a URL. Select Load 4 fictional examples. Search for `Sudden left-sided hearing loss and vertigo`; the desired example is first and three unsupported cases are withheld. Open a citation or any collection row's View report. End session and confirm End and clear; unlock again and the collection should be empty. Reload requires unlock. The code is valid for the current server launch only. BM25-only launch remains available without --semantic.

The existing published workspace still starts with `python scripts/run_local.py --literature --semantic --rag --live` on port 8000 and is intentionally not protected by this local-only capability. F7 must isolate public discovery from the private upload route and non-approved evidence.

## Remaining limitations

Actual Windows owner acceptance, independent review, and larger adjudicated clinical-context examples are pending. These restrictions cannot make real patient uploads safe: the private code is a single-owner local capability, not hospital identity, and clearing references is not secure erasure. No persistent records, PDF/OCR, clinical diagnosis, medically validated matching, remote deployment, real patient data, or Qwen usage in private mode. The fixed vocabulary and surface assertion heuristics may still misinterpret complex context, unsupported aliases, mixed timing, side/onset/duration or split passages. Published retrieval's candidate recall limitations from F5 remain. See [ADR 0023](decisions/0023-private-access-and-supported-retrieval.md).
