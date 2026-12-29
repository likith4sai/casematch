# F5 — Frozen test evaluation

**Decision:** retain the currently shipped retrieval and model configuration. The development-selected BM25 + LSA / BGE best-two research lead did not generalize on the primary metric or candidate coverage. Its first-hit rank improved slightly on average. The paired interval does not establish an overall improvement. Do not promote MedCPT, the LSA research index or the full-report passage experiment. Keep the test split closed to tuning.

The [frozen retrieval plan](../evaluation/f5-plan.json) was committed before test ranking at b85ce85. The [fictional context plan](../evaluation/f5-context-plan.json) and its labels were committed at 5d6e5be before that inference. The scoring and group bootstrap implementation was committed at a781646 before the test qrels were joined to the completed rankings. The application remains F4 (675fbef). [Decision and sources](decisions/0021-frozen-evaluation.md).

## External held-out test

The pinned R2MED PMC-Clinical revision has 60,406 documents, 114 queries and 248 known positive pairs overall. The [F1 split](../evaluation/f1-split.json) reserved 90 queries. Three have no known other-publication positive after removing every sibling of the query publication. These do not constitute negative examples. The test denominator is 87 queries in 84 connected groups, with 167 known cross-publication positive pairs. All 87 were ranked and scored. The candidate top-20 budget, source exclusion, BM25 formula, pinned BGE-small index and reciprocal rank fusion remain fixed. Only corpus text fits the unsupervised LSA index. No source labels, answer strings or body-system labels enter either ranker.

| Fixed configuration | Test Hit@1 | Test MRR@10 | Test Recall@10 | Test nDCG@10 | Test Recall@20 | Queries with hit@20 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| F1 BM25 | .0805 | .1490 | .1753 | .1331 | .2634 | 34/87 |
| F1 BGE head over BM25 | .1264 | .1599 | .1830 | .1338 | .2634 | 34/87 |
| **F1 RRF over BM25 (primary baseline)** | .1149 | .1581 | .1810 | .1425 | .2634 | 34/87 |
| F3A BM25 + LSA candidate RRF | .0575 | .1145 | .1513 | .1037 | .1983 | 26/87 |
| F3A candidate + BGE head RRF | .0460 | .1190 | .1466 | .1052 | .1983 | 26/87 |
| **F3A BGE best two over candidate RRF (primary lead)** | .1264 | .1661 | .1638 | .1280 | .1983 | 26/87 |

Macro recall divides known positives returned by all remaining known positives per query, then averages over queries. Hit@20 is the number of queries with at least one known positive among the 20. MRR is reciprocal rank of the first known positive. Binary nDCG discounts the ranks of known positives. Unjudged documents get zero gain for scoring; they are not confirmed irrelevant.

### Generalization and paired differences

| Primary measure | F1 RRF dev (21) | F3A lead dev (21) | F1 RRF test (87) | F3A lead test (87) |
| --- | ---: | ---: | ---: | ---: |
| Recall@20 | .1984 | .2500 | .2634 | .1983 |
| MRR@10 | .0707 | .1303 | .1581 | .1661 |
| Recall@10 | .1627 | .1667 | .1810 | .1638 |
| nDCG@10 | .0910 | .1204 | .1425 | .1280 |

On test, F3A lead minus F1 RRF changed nDCG@10 by −.014431 (−1.44 percentage points), Recall@20 by −.065134 (−6.51 points), and MRR@10 by +.008014 (+0.80 points). Dev gains cannot be claimed as held-out gains.

| Paired test metric | Lead minus baseline | 95% group bootstrap interval | Wins / ties / losses |
| --- | ---: | ---: | ---: |
| nDCG@10, primary | −.014431 | [−.057300, .026885] | 10 / 60 / 17 |
| MRR@10 | +.008014 | [−.044692, .060045] | 10 / 65 / 12 |
| Recall@10 | −.017241 | [−.074510, .039683] | 5 / 73 / 9 |
| Recall@20 | −.065134 | [−.132576, .000000] | 5 / 65 / 17 |
| Hit@20 | −.091954 | [−.186047, .000000] | 5 / 69 / 13 |

Sample the 84 connected groups with replacement, using 10,000 replicates and seed 42. Each sampled group contributes its eligible queries to the paired macro difference. Intervals are descriptive, not multiplicity-adjusted significance or clinical bounds. The nDCG interval spans both positive and negative effects. On matched lead pools, best-two passage aggregation had higher nDCG than candidate + head RRF (+.022833, interval [−.002955,.049454]), but this comparison also changes use of candidate rank fusion. It does not isolate the passage-window effect.

### Candidate coverage and failure analysis

- F1 BM25 top 20 retrieved 47 of the 167 known positive query/document pairs. BM25 + LSA retrieved 36. It added 10 and lost 21 relative to BM25, newly covering five queries and losing coverage on 13. Both missed all labeled positives on 48 queries.
- F1 RRF lacked a known positive in the candidate pool for 53/87 queries. Ten more had a known positive somewhere in the pool but none in the top ten. The chosen research lead missed 61 at the pool stage and three at the ranking stage.
- At 100 candidates, BM25 covered 58/87 queries with macro recall .5230. BM25 + LSA covered 57/87 with .5029 recall. This larger-depth diagnostic did not execute BGE on 100 candidates or evaluate its latency. It motivates a future separately budgeted experiment on fresh development data.
- The example below uses positions within the frozen eligible-query order and reports structural failure only. No benchmark text, diagnoses, patient facts, query IDs or relevant document IDs are exported.

| Eligible query ordinal | Known positives | First label rank F1 RRF | First label rank research lead | Failure structure |
| ---: | ---: | ---: | ---: | --- |
| 1 | 3 | 15 | Outside top 20 | Candidate lost |
| 2 | 1 | Outside top 20 | Outside top 20 | Neither retrieved a known positive |
| 3 | 3 | Outside top 20 | 5 | Candidate recovered |
| 6 | 2 | 13 | 19 | Lead failed at top 10 despite pool hit |

The dominant bottleneck is candidate membership. The benchmark does not explain all failures attributable to diagnosis reasoning or terminology. The dataset's labels, shared corpus, possible pretraining exposure and incomplete knowledge of all equivalent cases limit interpretation.

### Actual compute

The existing pinned runtime ran on hosted Linux CPU. Candidate generation over 60,406 records took 38.45 seconds (two scientific-library threads). Three concurrent BGE workers, two threads each, scored the F1 and lead shortlists for 87 queries. No new weights, training, GPU, paid services or model API calls.

| Inference-path measurement | F1 head | Research lead head + later windows |
| --- | ---: | ---: |
| Document occurrences | 1740 | 1740 |
| Over 512-token limit / multi-window | 1232 | 1129 |
| Additional windows scored | 0 | 1140 |
| Median per 20 candidates | 6.13 s | 8.36 s |
| Nearest-rank p95 | 7.00 s | 11.14 s |
| Summed path times across workers | 529.83 s | 731.24 s |

Zero prefixed test descriptions exceeded 512 tokens. For 140 lead occurrences a later window scored above the head. These times include neural embedding/ranking work and the lead window processing. Workers shared CPU with one another and with the separate context test for part of the run; these are not Windows, provider, single-user or deployment latency estimates. No BGE index for the entire research corpus was built.

[Aggregate results, including all comparisons and order fingerprints](../evaluation/f5-test-results.json).
## New fictional context and evidence challenge

A separate pre-inference [protocol](../evaluation/f5-context-plan.json) freezes 18 newly authored queries and 54 short fictional reports. Each report has passage-level expected support and feature-level wording relations. The independently frozen text and labels are authored by this project, not a clinician or external annotator. None of the passages comes from R2MED. Run the actual F4 hybrid engine on each three-report group, compare ordering before and after offline review, then run both extractive selectors with the reviewed ranks. Include unsupported scenarios and missing recognized features when computing scores.

| Measure | Observed |
| --- | ---: |
| Correct alignment labels (includes missing expected rows as errors) | 108/114 (94.7%) |
| Explicit polarity conflicts flagged | 20/21 |
| False conflict flags | 0 |
| First result from a report with an eligible passage, before review (13 answerable) | 4/13 |
| First result from a report with an eligible passage, after review (13 answerable) | 8/13 |
| First result with an explicit polarity or side conflict, before review (all 18) | 8/18 |
| First result with an explicit polarity or side conflict, after review (all 18) | 4/18 |

| Citation and abstention measure | Rules | Qwen |
| --- | ---: | ---: |
| Scenarios with at least one supported feature link (13 answerable) | 11/13 | 11/13 |
| Correct abstention (5 unsupported) | 4/5 | 4/5 |
| Unsupported scenarios given a grounded result | 1/5 | 1/5 |
| Available distinct scenario-feature pairs covered | 22/27 | 22/27 |
| Supported emitted feature links | 22/24 | 23/26 |
| Eligible selected passages | 12/13 | 13/15 |
| Selected passages with exact canonical identity and text | 13/13 | 15/15 |
| Unavailable / inference failure | 0 | 0 |

Twelve real Qwen calls completed. Four unsupported scenarios never reached Qwen because the shared gate or retrieval withheld eligible options. The fifth was erroneously offered evidence. On the 12 called scenarios, concurrent hosted CPU median selection-path time was 16.69 seconds for Qwen and about 1.6 ms for rules; these timings were measured while the benchmark workers were active and are not a standalone latency measurement. The test compares support against authored wording judgments and does not establish clinical safety.

**Failures to address on fresh development examples before any wider use**

- In `unknown-not-negative`, “There was no mention of dyspnea or vomiting in the available note” was misread as explicit absence. Both selectors emitted two unsupported negative links. All passage IDs resolved correctly, demonstrating that source identity alone is insufficient.
- In `history-vs-current`, “Chest pain was a remote history” became a current shared finding. Qwen selected an extra unsupported link. The rules covered the legitimate feature with a shorter selection.
- `partial-synonyms` had eligible passages using syncope/diplopia where the query used fainting/double vision. The existing keyword guard returned no results, so the conflict review never saw the explicit opposite report, and both selectors abstained despite available evidence.
- In `experiencer`, hybrid review put the compatible report first, but the downstream conservative candidate gate withheld its support. Alignment correctly identified the two matching features. This is a false abstention.
- Photophobia is outside the extractor vocabulary in `vocabulary-gap`. Three report-level feature judgments were missing and one expected feature was not covered.
- The ranking review promotes only explicitly polarity-compatible replacements. In `different-side` and `modifier-ambiguity`, an opposing side still ranked first despite correctly detected side differences. Both selectors withheld the conflicting reports. In `no-support-other` and `no-support-side`, a conflicting first result remained possible because there was no compatible alternative.

The full synthetic [results](../evaluation/f5-context-results.json) preserve each assertion and link outcome, including these failures. No post-test rule fixes or regrading.

## Release and next steps

The 103 API and evaluation tests passed, including three added synthetic checks for group resampling and shortlist constraints. No runtime application source, UI, model specs, dependencies or private literature corpus changed. No UI rebuild, repeat F1/F3 development inference, held-out tuning, live API testing or deployment. Windows was not run in F5.

F5 consumes the reserved benchmark split. Use new development examples for future changes and seek fresh independently judged data before claiming improvements. Keep F6A local private-document ingestion separate. Gate that work on fictional examples and actual privacy controls; do not offer uploads of confidential clinical records to a public demo. The "absence of documentation" problem must be addressed before any wider evidence comparison release. Retrieval quality is still limited and independent clinical support judgments remain outstanding.

## Optional research reproduction

The benchmark has private noncommercial terms, with the source details in [F1](f1-benchmark.md). The patch includes no dataset files, private rankings or models. The completed evaluation is already preserved in the aggregate JSON files. There is no need to rerun it to use the application or apply F5.

For an intentionally separate reproducibility run on a private Linux x64 host, use the pinned F1 inputs, F3A scientific runtime and existing .venv model files. The evaluator blocks new sockets and outbound connections via libseccomp before runtime import. Keep the verified checkpoints in ignored data/f1/f5-test-v1. Do not overwrite them. To reproduce with a new workspace, stage the original inputs and existing weights as documented in F1, F3A and F4, then run:

```bash
# Candidate-only lab (existing pinned scientific dependencies)
OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 python -m scripts.f5_candidates
# Private checkpoint writer; one worker is sufficient on a single CPU.
OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 .venv/bin/python -m scripts.f5_neural
.venv/bin/python -m scripts.summarize_f5
OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 .venv/bin/python -m scripts.evaluate_f5_context
```

The recorded run used three shards of the same neural script. Resume only incomplete shards if interrupted, retaining SHA sidecars. The summarizer rejects incomplete rankings. Exact scores may vary with a different CPU/runtime; record differences rather than adapting methods to reproduce a headline. Use fresh data for new optimization.
