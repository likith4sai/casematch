# ADR 0021 — Single held-out evaluation and next-stage scope

F5 measures the application-era research configurations fixed at F4. The running application stays at F4. Test results cannot promote a new ranker or tune a parameter.

## Before scoring

- Use the pinned F1 input files and unchanged connected-component split. The three reserved queries with no remaining other-publication label are excluded from the primary denominator, not counted as negative cases.
- Primary hypothesis is the F3A BM25 + LSA shortlist followed by BGE best-two passage aggregation versus F1 BM25 shortlist + BGE head rank fusion. Keep the budget at 20 and preserve the separate head and first-stage controls.
- Use the original F3A full-corpus term statistics and unsupervised TF-IDF/SVD representation. Fit on corpus text only. No query labels enter the rankers. Use the original 100-depth candidate lists and same-source exclusion. Count native query truncation and report approximation scope.
- Keep MedCPT out of this test pass because its development comparison failed the frozen quality and cost gate.
- Write private ranking checkpoints first. Review every order for budget, identity, uniqueness and same-publication exclusion before reading qrels for scoring. Use macro known-label metrics and paired 10,000-draw percentile intervals by connected group. This is a project-specific held-out split, not the benchmark authors' leaderboard protocol.
- Freeze a second set of fictional wording examples and passage-feature judgments independently of the retrieval scoring, before running either selector on them. Keep them out of the retrieval corpus. Report false support and withheld correct evidence, including missing features and source context. No tuning after evaluation.

## Research basis

- [R2MED paper](https://aclanthology.org/2026.emnlp-main.2138/). Its PMC-Clinical task is diagnosis-related retrieval, which differs from feature-by-feature evidence compatibility. A known positive is a useful retrieval reference, not an assertion label.
- [Buckley and Voorhees, Retrieval Evaluation with Incomplete Information](https://www.nist.gov/publications/retrieval-evaluation-incomplete-information). Sparse labels complicate information retrieval scoring. Treat unjudged items as zero gain for comparability without claiming they are clinically irrelevant.
- [Koehn, Statistical Significance Tests for Machine Translation Evaluation](https://aclanthology.org/www.mt-archive.info/00/EMNLP-2004-Koehn.pdf) motivates paired resampling on common examples. F5 adapts resampling to the F1 connected groups and preserves the macro-by-query estimand.
- [F1 benchmark protocol](../f1-benchmark.md), [F3A](../f3a-retrieval.md), [F3B](../f3b-results.md), and [F4](../f4-results.md) establish the frozen comparator and experimental limits. The chosen research engine is distinct from live title search and current application retrieval.

## Privacy and release

Existing private noncommercial benchmark inputs and ID orders stay in ignored data/f1. Only aggregate results, non-identifying failure structure, source hashes and project-authored fiction may accompany the patch. Model inference takes place under Linux process-level network isolation, with existing model files. No patient uploads, cloud API requests or clinical decisions.

The proposed F6A private document workspace remains separate. Design local ingestion, indexing, artifact lifecycle and network separation around synthetic reports. A public demo must not invite confidential uploads to a hosted backend. Any handling of actual clinical records needs appropriate institution-controlled security, authorization, review and legal assessment. F5 does not establish or grant those permissions.
