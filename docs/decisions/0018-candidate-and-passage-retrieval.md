# ADR 0018 — Separate finding reports from ranking passages

F3A research decision. The application continues to use its existing offline engine, live title retrieval and evidence checks. [F1 boundaries](0016-flagship-benchmark.md) and [F2 feature review](0017-local-feature-review.md) still apply.

## Why two experiments

F1 found a known cross-publication positive in 7 of 21 top-20 pools. A reranker confined to those pools cannot recover any of the other 14. Separately, 291 candidate occurrences exceeded BGE's input length. Late content might help to rank an available case. The two effects need separate controls.

- Run candidate generation over all 60,406 reports, including a dense channel that never sees a BM25 shortlist. Use corpus-only TF-IDF and 128-dimensional latent semantic analysis (LSA). The [scikit-learn decomposition guide](https://scikit-learn.org/stable/modules/decomposition.html#lsa) describes truncated SVD on sparse text. An exact cosine scan is tractable at this scale. A sparse cosine control separates the effect of projection from term weighting. A CPU-only host with the scientific stack installed made this possible without downloading weights or provisioning a GPU. This measures a different representation from neural BGE.
- Measure lexical expansion as a low-weight addition to the original query. Only F2 findings whose mentions are all marked present can trigger the fixed alias list. Conflicting or historical states block additions. The original terms are still available to BM25, including words in negative clauses. The map is an experiment using existing CaseMatch terminology, with no diagnosis lookup, external terminology service or live query rewrite.
- Score complete passages and collapse to one score per record before ranking. Compare the maximum with the mean of the two strongest passages. Use overlapping 180-word windows for the corpus, and the existing 510-content-token budget for the separate BGE experiment. These are engineering choices. [Dai and Callan](https://arxiv.org/abs/1905.09217) investigated first and maximum passage scores. [Long-document ranking experiments](https://arxiv.org/abs/2207.01262) show why the position of useful material can matter. Neither establishes a gain here.
- Keep [RRF](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf) at the existing k of 60 and compare with alternating unique results. Exclude same-article records from every source before taking its first 100. Fused results still have a primary budget of 20. Retain the first 100 solely for diagnosing recall at higher cost.
- On the frozen shortlist keep the [pinned BGE](https://huggingface.co/BAAI/bge-small-en-v1.5) model, query instruction, batch order, initial segment and tie rules. Embed later windows separately, score each against the same query, then aggregate. Quantized scores can depend on batch composition. Require exact agreement of the original three rankings with archived F1 hashes before interpreting a result.

## Selection

The [fixed plan](../../evaluation/f3a-plan.json) lists each method, parameter and development gate. [Results](../f3a-retrieval.md) describe observed tradeoffs. This experiment evaluates report-level retrieval with sparse positive labels. It cannot establish passage support, clinical equivalence, negation agreement or live provider performance. A benchmark passage is never a source for an app citation. An independent full-corpus neural experiment would require a separate hosted job with compatible weights and private storage. No bulk neural job was submitted. Keep reserved judgments for F5.

## Exploratory combination after selection

After observing the two development tables, take the leading candidate order by the stated sort and apply the two qualifying rerankers with their settings unchanged. Include head-only RRF on that same order as a control. This uses the same 21 queries. It is a feasibility check for interactions between components, with selection bias. Record the result separately and keep the F1 baselines and primary table unchanged. The final test remains reserved.
