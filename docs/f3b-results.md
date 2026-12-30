# F3B — Biomedical reranking and offline contradiction checks

**Keep MedCPT out of the application.** Offline search now identifies specific opposing findings, promotes an explicitly agreeing alternative when available in hybrid mode, and excludes flagged cases from AI comparison. No model change or new dependency is needed.

## Fixed development pools

The experiment reused all 21 F3A BM25 + LSA pools of 20 distinct documents each. Source hashes, candidate orders and all four reference order fingerprints matched. No rerunning BGE on the large corpus, training, candidate expansion, or reserved test scoring. All 90 reserved queries stay unscored. Same-article exclusion and F1 binary known positives still apply. Thirteen pools have no known match. Recall@20 is fixed at 0.2500. The 21 queries have already influenced model choices, so these are development comparisons.

| Order within the same pools | Hit@1 | MRR@10 | Recall@10 | nDCG@10 |
|---|---:|---:|---:|---:|
| Candidate order | 0.0000 | 0.0779 | 0.1627 | 0.0859 |
| F3A candidate + BGE head fusion | 0.0952 | 0.1240 | 0.1746 | 0.1059 |
| F3A candidate + BGE max fusion | 0.0952 | 0.1192 | 0.1627 | 0.1006 |
| F3A BGE best two | 0.0952 | 0.1303 | 0.1667 | 0.1204 |
| MedCPT Q8 | 0.0476 | 0.0975 | 0.1389 | 0.0772 |
| MedCPT + candidate fusion | 0.0000 | 0.0616 | 0.1746 | 0.0835 |
| MedCPT + BGE best-two fusion | 0.0476 | 0.1116 | 0.1825 | 0.0991 |

The strongest new fusion gained Recall@10 on one query and tied on 20 versus BGE best two. Its nDCG improved on three queries, tied on 16 and declined on two, with a mean decrease of 0.02136. No method cleared the [fixed gate](../evaluation/f3b-plan.json). The best-two and candidate fusion references are research orders, separate from live titles and the app's short offline case descriptions.

### Inference and costs

One NCBI MedCPT cross-encoder in a third-party Q8 ONNX conversion, 420 pairs, 2 CPU threads and batches of 4. The tokenizer matched the original NCBI tokenizer blob. Hashes check the conversion files, without establishing equivalence to unquantized weights. One 256-token pair per report limits cost. Keep up to 112 query tokens, taking its first and last halves when longer. Choose the earliest document window with maximal distinct lexical query overlap using 32-token overlap. A pair logit determines order. The two equal-weight reciprocal rank fusions use k of 60 and original candidate order for ties.

The cap shortened 17 queries and 416 report occurrences. A later document window was chosen 183 times. This is a limitation of this particular CPU setting. It cannot tell us whether full-length MedCPT would improve. The same-pool comparison controls membership, while model input coverage varies.

| Hosted Linux CPU measurement | Observed |
|---|---:|
| Initial load including file checks and imports | 2.08 s |
| Median per 20 candidates after warm-up | 4.76 s |
| Nearest-rank p95 per 20 candidates | 5.60 s |
| Preselected p95 budget | 2.00 s |
| Total timed reranking / model execution | 102.49 s / 101.31 s |
| Peak process RSS across both processes | 362.6 MiB |
| Model and tokenizer files | 111,040,621 bytes |

Timings include tokenization, passage choice, forward passes and sorting. They exclude candidate acquisition, prior BGE work, network requests and generation. RSS includes the interpreter and runtime. This does not measure Windows performance. The first two private checkpoints survived an automatic telemetry rejection. The remaining 19 ran in a fresh network-blocked process with telemetry disabled. No payload was available for inspection. No paid service was used. [Measured aggregates](../evaluation/f3b-development.json)

## Application check

The separate [synthetic challenge](../evaluation/f3b-context.json) has 12 pairs of reports and 24 queries, reversing polarity for each target symptom. One candidate agrees and the other explicitly conflicts. Actual BGE + BM25 put the opposing case first in 12 of 24 comparisons. The review rule reduced that count to zero, flagging all 24 opposites and none of the 24 agreeing alternatives. Mean rule time was 0.47 ms per two-case comparison. On the six archived v2 development queries, Hit@1 and MRR@5 both stayed at 1.0. These small authored examples favour the known vocabulary. They are neither independent clinical validation nor a performance guarantee. [Context results](../evaluation/f3b-context-results.json)

The original hearing-loss example still placed PMC9762102 first, since no alternative explicitly agreed on the disputed symptom with equal coverage. The offline engine flagged vertigo in PMC9762102-E1 and abstained with no citations. A separate affirmative hearing-loss and vertigo description returned a grounded local Qwen selection of E1 and E2. This checks the response path and source IDs only. The real-model checks ran directly against the application engine under network isolation. The full API suite used fixtures and model doubles. All 92 tests passed, and TypeScript and the production Vite build succeeded. Browser appearance and a Windows run were not verified.

## Optional research reproduction

No reproduction is needed to use the app. The [decision](decisions/0019-offline-conflict-review.md) explains applicability and safeguards. Use a private Linux host, pinned application ML environment and [F3A private checkpoints](f3a-retrieval.md) including the combined pools. No checkpoint data is distributed. Keep the benchmark under the F1 private noncommercial conditions.

1. For a research rerun only, stage the two verified files with `python -m scripts.f3b_model --prepare` if missing.
2. Disconnect networking before inference. Run `python -m scripts.evaluate_f3b`. This resumes checked private ranking files in the ignored data directory. Timing uses Linux resource counters.
3. Run `python -m scripts.summarize_f3b` for aggregate metrics without further inference. The summarizer verifies the saved F3A controls.
4. For the optional application challenge, `python -m scripts.evaluate_f3b_context` uses installed BGE, the private v2 corpus and original v2 development orders. No reserved query is ranked.
