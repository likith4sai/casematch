# F3A — Finding more cases and testing later passages

[Experiment design](decisions/0018-candidate-and-passage-retrieval.md) · [Fixed plan](../evaluation/f3a-plan.json) · [Aggregate results](../evaluation/f3a-development.json) · [Frozen comparator](../evaluation/f1-development.json)

**Decision.** Carry BM25 + LSA candidate fusion and BGE best-two passage averaging into the next research comparison. Retain head-only fusion as a cheaper control. Keep the application unchanged. Only one more query had a known match at 20, and the estimated gains vary by query. The 21 eligible descriptions are a development set. The 90 reserved test queries have no rankings from this work.

## What changed

The fixed-budget candidate lead is **BM25 + LSA with reciprocal rank fusion**. At 20 it retrieved known matches for 8 of 21 queries, up from 7. Two previously missed queries gained coverage and one previously covered query lost it. Macro recall improved on three queries and declined on one, for a net gain of 0.0516. Across 45 known positive pairs it found three new pairs and lost one. Thirteen queries still had no known positive. Candidate ordering alone had slightly lower MRR@10 than BM25 and lower nDCG@10 than the frozen F1 RRF. Better coverage alone does not guarantee better first-page results.

**F2 expansion** added 14 terms across five queries. Four top-20 orders changed. No positive pairs were added or lost, and the primary BM25 metrics were unchanged. Adding expansion to the fused lead tied on candidate recall and slightly reduced nDCG. Keep F2 in descriptive feature review.

**Dense retrieval** surfaced 322 of 420 top-20 positions outside the matching BM25 pools. LSA alone traded two covered queries for two missed ones and had lower nDCG. The fused candidate pools contained 209 new positions. Expanding the depth from 20 to 100 using BM25 alone raised hits from 7 to 13, with 0.5040 macro recall. At 100 the fused lead reached 14 with 0.5198. Scoring five times as many candidates is a separate cost decision. This study did not rerank 100 documents per query with BGE.

**Segmentation** hurt first-stage macro recall for both document representations. On the original 420 BGE occurrences (411 distinct records), 291 exceeded the model limit. The evaluator scored 292 additional segments, so every original document position was covered. A later segment exceeded the first score in 50 occurrences. A higher similarity score does not mean a passage supports a clinical claim. Late-segment scoring cannot recover a missing document.

**On the frozen pools**, BGE averaging the two strongest segments and RRF using the strongest segment passed the predefined shortlist gate. The latter achieved 0.1058 nDCG@10 versus 0.0910 for F1 RRF. Only two queries improved, 19 tied and none declined on this metric. The highest nDCG was 0.1245 for RRF using the best-two average, but its Recall@10 fell from 0.1627 to 0.1468. It failed the recall requirement. This is why a single headline score would be misleading.

## Candidate generation

All rows scan the same corpus. The last two columns are larger-budget diagnostics. New and lost pairs count judged query–record pairs relative to BM25 at 20.

| Ranking | Hits@20 / 21 | Recall@20 | New / lost pairs | Hit@1 | MRR@10 | Recall@10 | nDCG@10 | Hits@100 / 21 | Recall@100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BM25, F1 | 7 | 0.1984 | 0 / 0 | 0.0000 | 0.0833 | 0.1349 | 0.0853 | 13 | 0.5040 |
| BM25 + F2 aliases | 7 | 0.1984 | 0 / 0 | 0.0000 | 0.0833 | 0.1349 | 0.0853 | 13 | 0.5040 |
| Passage BM25, max | 7 | 0.1587 | 1 / 4 | 0.0000 | 0.0345 | 0.0952 | 0.0477 | 12 | 0.4167 |
| Passage BM25, best two | 5 | 0.1667 | 2 / 3 | 0.0476 | 0.1131 | 0.1190 | 0.0915 | 11 | 0.4048 |
| TF-IDF cosine | 6 | 0.1468 | 0 / 4 | 0.0476 | 0.1052 | 0.1230 | 0.0889 | 13 | 0.4960 |
| LSA dense | 7 | 0.2103 | 3 / 4 | 0.0000 | 0.0433 | 0.0952 | 0.0500 | 13 | 0.4762 |
| Passage LSA, max | 5 | 0.1190 | 2 / 5 | 0.0000 | 0.0095 | 0.0119 | 0.0072 | 12 | 0.4167 |
| Passage LSA, best two | 4 | 0.0952 | 2 / 8 | 0.0000 | 0.0544 | 0.0952 | 0.0531 | 9 | 0.2738 |
| RRF BM25 + LSA | 8 | 0.2500 | 3 / 1 | 0.0000 | 0.0779 | 0.1627 | 0.0859 | 14 | 0.5198 |
| RRF expanded BM25 + LSA | 8 | 0.2500 | 3 / 1 | 0.0000 | 0.0770 | 0.1627 | 0.0855 | 14 | 0.5198 |
| RRF both passage maxima | 7 | 0.1825 | 2 / 3 | 0.0000 | 0.0505 | 0.1230 | 0.0606 | 14 | 0.4563 |
| Alternate BM25 and LSA | 7 | 0.2063 | 2 / 3 | 0.0000 | 0.0671 | 0.1825 | 0.0886 | 12 | 0.4246 |

## Passage scoring on the original 20 candidates

Every row has the same seven hit queries and 0.1984 macro Recall@20 by construction. Wins, ties and losses measure per-query nDCG@10 against F1 BM25.

| Order on F1 shortlist | Hit@1 | MRR@10 | Recall@10 | nDCG@10 | Wins / ties / losses |
|---|---:|---:|---:|---:|---:|
| BM25, F1 | 0.0000 | 0.0833 | 0.1349 | 0.0853 | 0 / 21 / 0 |
| BGE first segment, F1 | 0.0000 | 0.0496 | 0.0992 | 0.0521 | 2 / 16 / 3 |
| RRF first segment, F1 | 0.0000 | 0.0707 | 0.1627 | 0.0910 | 3 / 17 / 1 |
| BGE max | 0.0000 | 0.0802 | 0.1349 | 0.0736 | 3 / 15 / 3 |
| BGE best two | 0.0000 | 0.1008 | 0.1706 | 0.0990 | 3 / 15 / 3 |
| RRF BM25 + BGE max | 0.0000 | 0.0946 | 0.1746 | 0.1058 | 4 / 17 / 0 |
| RRF BM25 + BGE best two | 0.0952 | 0.1452 | 0.1468 | 0.1245 | 4 / 16 / 1 |

## Exploratory combination on changed pools

This follow-up used the same development queries after selecting the strongest first-stage lead by Recall@20 then nDCG@10. It was **outside the initial plan**. It tests whether improvements combine. [Aggregate follow-up and paired counts](../evaluation/f3a-combined.json)

Each new pool consists of the fused 20 documents. We rescored those pools with the existing quantized BGE model, because 209 of the 420 query–document pairs were new. The 275 long occurrences needed 275 additional segments, with 39 later scores above the first segment. The head and maximum fusion rows use RRF with the candidate order and the indicated BGE order. The best-two row sorts by the average passage score alone within that same shortlist.

| Method | Hits@20 / 21 | Recall@20 | Hit@1 | MRR@10 | Recall@10 | nDCG@10 |
|---|---:|---:|---:|---:|---:|---:|
| F1 RRF on original BM25 candidates | 7 | 0.1984 | 0.0000 | 0.0707 | 0.1627 | 0.0910 |
| BM25 + LSA candidate order | 8 | 0.2500 | 0.0000 | 0.0779 | 0.1627 | 0.0859 |
| New pool, RRF with BGE head | 8 | 0.2500 | 0.0952 | 0.1240 | 0.1746 | 0.1059 |
| New pool, BGE best two | 8 | 0.2500 | 0.0952 | 0.1303 | 0.1667 | 0.1204 |
| New pool, RRF with BGE max | 8 | 0.2500 | 0.0952 | 0.1192 | 0.1627 | 0.1006 |

The maximum-passage fusion lost to head-only fusion on the new pool. The best-two order led this follow-up on nDCG and MRR, while head-only fusion had the higher Recall@10. Relative to F1 RRF, best-two nDCG improved on 4 queries, tied on 13 and fell on 4. Two queries had a known match in first place. These are noisy, selection-dependent results. They do not demonstrate a gain on unseen queries or establish accuracy for the 21-report app, live titles or clinical evidence.

### Cost and next step

One hosted Linux CPU run took 141.28 seconds for candidate generation including feature extraction, corpus processing, fitting and scoring. The 21 timed BGE pool comparisons took 336.73 seconds in the primary arm and 229.84 seconds in the follow-up, excluding model startup and checkpoint I/O. The primary arms ran concurrently. These are batch measurements with different loads and inputs, unsuitable for estimating interactive latency. No peak-memory or GPU performance claim is made.

For F3B, reuse the exact saved pools to isolate the next reranker from retrieval changes. Compare with head-only fusion and best-two aggregation at matched budgets. Investigate missing candidates before adding more expensive ranking stages. Test short, hypothetical descriptions and explicit contradictions separately. Passage similarity may favor a conflicting observation. No app promotion, evidence policy change or clinical claim is justified from this study alone.

## How to read the scores

- The same 21 of 24 development queries retain at least one known match after publication exclusion. The other three have no usable reference. All 90 reserved queries stay out of scoring and fitting. The document collection is shared with F1. Unsupervised estimation uses document text alone.
- Hits count queries with at least one known positive at the cutoff. Recall averages the fraction of each query's known matches found, giving each query equal weight. MRR rewards getting the first known match early. nDCG rewards getting multiple known matches early. Unjudged records receive zero gain and may still be relevant. No confidence, clinical correctness or true-negative claim is implied.
- Document BM25 uses the F1 tokenizer, IDF and length normalization with a term-restricted postings list for speed. All F1 orders are fingerprinted, including ties. F2 aliases add a weight of 0.35 once per new term. A negative or uncertain mention never triggers an addition. The method still keeps the original query, so it cannot by itself prevent a report mentioning vertigo from ranking for a description saying “no vertigo”.
- LSA learns a 128-dimensional space on the full document TF-IDF matrix using randomized truncated SVD, seed 42 and five iterations. It ranks all documents by cosine, independent of BM25. Passages are projected into that same space. The dense vectors in this arm are statistical text representations. No full-corpus neural retrieval was measured.
- Corpus passages use 180 whitespace-delimited words with 30 repeated at each boundary. There were 143,570 passages, with 51,366 multi-passage records. BM25 passage statistics use the passage collection. For each record, take either the strongest score or the average of the two strongest available scores. A single passage keeps its score. Full-corpus fusion uses two lists of 100, RRF with k of 60 or alternating unique results starting with BM25. Scores at 20 always use 20 unique records.
- In the separate BGE control, each original head uses the same quantized ONNX model, batching and query instruction as F1. Later text starts at a token boundary with at least 64 tokens of overlap. The 510-token content limit reserves two special tokens. Extra segments are checked after re-tokenization. Report-level RRF uses the original BM25 positions to break ties. The neural and corpus experiments vary both representation and window size. Compare within each experiment to interpret changes.

## Reproduction and boundaries

The code does not change the UI or API. No benchmark record is loaded at app startup. No live query, published case excerpt, answer key, embedding, or per-query ranking is included in the patch. The research corpus is subject to the [F1 private noncommercial conditions](f1-benchmark.md). F1 and this experiment use document IDs as the unit of retrieval, excluding all siblings of the query article before cutting a shortlist. All passages for a given record share one candidate slot.

The runner checks the dataset, source, split and protocol fingerprints. Only text rows for eligible development IDs are decoded from the query file. No answer, system label or relevant ID enters a ranker. The candidate and passage jobs do not use relevance judgments. The summarizer reads eligible development pairs after validating the runs. File checksums cover the original files, including mixed-split files. There is no test switch in F3A.

### Optional hosted reproduction

Skip these steps to use the application. The complete experiment was run here. If reproducing it on a private CPU host, use Python 3.12, a copy of the pinned F1 inputs in the ignored data/f1 folder and the existing verified BGE environment in .venv. See [F1](f1-benchmark.md) for the opt-in preparation step if those files are absent. Use a separate environment for scikit-learn because the BGE runtime pins a different NumPy build. From the repository root on Linux run the following commands once.

```bash
python -m venv data/f3a-lab
data/f3a-lab/bin/python -m pip install -r evaluation/requirements-f3a.txt
OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 data/f3a-lab/bin/python -m scripts.f3a_candidates
.venv/bin/python -m scripts.f3a_bge
.venv/bin/python -m scripts.summarize_f3a
# Exploratory follow-up, after matching the candidate ranking hash.
.venv/bin/python -m scripts.f3a_bge --combined
.venv/bin/python -m scripts.summarize_f3a --combined
```

The BGE job can also take `--archive data/f1/development.json` to run alongside candidate generation when the original private F1 ranking file exists. This was the route used for the recorded run. Otherwise it takes the verified BM25 pools from the candidate job. All three original order hashes must match. A different CPU or runtime can shift quantized scores or SVD ties. Investigate a mismatch before comparing runs.

Both jobs store only private ID orders, counts, run information and SHA-256 sidecars in ignored `data/f1/f3a-v1/`. The candidate file is exclusive-create. Skip that job if it already completed. Rerunning the passage command checks and resumes complete pools, one file per query. Preserve this directory privately with its checksums for recovery. The summarizer runs separately and needs no inference. Compare order hashes and metrics when reproducing results. Timings are machine-specific. The only fitted index used TF-IDF and truncated SVD. No full-corpus BGE index, neural training, paid service or external compute account was used.

```bash
.venv/bin/python -m unittest apps.api.tests.test_f3a apps.api.tests.test_f1_benchmark
```

The synthetic checks cover F2 assertion filtering, BM25 parity and alias weighting, late tokens, overlapping and singleton passages, document aggregation, stable ties, same-publication filtering, fixed candidate budgets, development-only row selection, checkpoint corruption and paired metrics. No evidence quality or safety approval follows from passing these tests.

All 85 API and evaluation tests passed on the hosted Linux workspace. A separate process recovered the original 21 pools without loading the embedding model and reproduced the primary aggregate file byte for byte. The optional Windows research environment was not exercised. The patch contains no web or API runtime changes.
