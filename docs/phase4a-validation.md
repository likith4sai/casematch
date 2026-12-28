# Phase 4A validation — expanded preview and retrieval quality

Baseline owner commit 417a9a4, branch restart/local-first. No architecture or model changes, new dependencies, remote push or deployment.

## Private corpus
Five prior reports retained unchanged; 16 added (6 respiratory, 4 cardiovascular including pulmonary embolism, 3 gastrointestinal, 3 neurological). Total 21 source-screened reports and 63 canonical paraphrased observations. Bounded Europe PMC discovery returned 72 metadata rows; 21 shortlisted, five excluded (linked preprint, XML request failure, two representative/ambiguous consent records, one sensitive background). Nineteen XML documents retrieved in 20 individual requests, no retry. Metadata/JATS screening and manual assistant review of the new source text, adult/single case, publication consent and article-level CC BY 4.0. Exact hashes and reasons are in the private package's manifest-bound ledger. Five v1 records retain original limitations. No raw source XML retained in the supplied artifact, no new independently reviewed or publicly approved records. Status screen is limited to metadata and JATS; privacy and downstream publication consent are separate from article copyright permission. See ADR 0011.

## Actual inference and known-target pilot
Used the pinned local BGE ONNX model and CPU inference, producing a 21 x 384 document index in 4.919 s on the Linux workspace. Query-disjoint development (6 queries) and held-out (30 queries) with known source targets, plus six unrelated/no-covered-case probes. Queries were frozen before evaluating ranking; hash 912ad1ec606613924f3d88e4dbbf73b1bfd9338cc019d5ededc77c53878feefd. One dense inference per query; original BM25, dense and RRF compared with fixed terminology-normalized RRF. Dev all methods 6/6 top-1 and MRR@5=1.0. The selection rule retained original hybrid on ties before held-out evaluation.

| Held-out method | Hit@1 | Hit@3 | MRR@5 | Hit@8 |
|---|---:|---:|---:|---:|
| BM25 | 29/30 | 30/30 | .9778 | 30/30 |
| BGE semantic | 29/30 | 30/30 | .9833 | 30/30 |
| Original hybrid | 28/30 | 30/30 | .9667 | 30/30 |
| Terminology hybrid (experiment) | 28/30 | 30/30 | .9667 | 30/30 |

Hybrid was not the best top-1 ranker. Both hybrid misses placed the known target second, among similar pneumothorax/reexpansion cases. No alias promotion or tuning using held-out results. The same source documents underlie the queries; this is not source-disjoint or an independent clinical benchmark, and all other query/document pairs remain unjudged. No claims about diagnostic accuracy, calibrated similarity or generalizability. Private evaluation artifact contains full ranks, model/corpus hashes and split definitions.

On five of six unrelated probes, BM25 returned no candidates; the sixth had two lexical matches. Dense and original hybrid ranked all 21 for each of the six. The post-hoc v2 hybrid no-positive-BM25 rule would exclude five of six without changing known-target rankings in this specific pilot (all 30 held-out had literal hits); one unrelated query still passes. This is not a validated OOD detector; a relevant synonym-only query may be excluded. Semantic-only exploration remains available. Display limit of eight is not a relevance threshold.

## End-to-end integration and evidence relevance
28 API/application/corpus tests passed before the final RAG refinement, including v1/v2 integrity, failure on invalid v2 and guard regressions. Vite/TypeScript production build passed. Live HTTP on loopback served the compiled frontend; v2 status reported 21 cases, both models ready. A neurological hypothetical query ranked the expected report first and displayed eight of 21 candidates. Actual Qwen inference (10.031 s) initially selected two appropriate source observations and one weak unrelated chest-report passage based on generic imaging terms; each citation resolved to canonical evidence. Unrelated weather probe produced no hybrid candidates, semantic-only results with an uncertainty warning, and comparison abstention.

Tightened the shared lexical evidence gate: two distinct non-generic overlaps in a case with at least one per candidate passage. Eleven focused RAG/4A tests passed after this fix, including a new regression for generic imaging overlap (the entire baseline suite was not rerun). One targeted direct actual-model comparison on the failing hypothetical returned grounded status and exactly the two intended canonical evidence IDs, with no unrelated chest passage, in 7.585 s (Linux CPU; not a Windows latency guarantee). These checks establish integration and a specific corrected failure, not independent relevance/clinical validity or universal hallucination prevention. No valid synonym-only or imaging-only guarantee.

## Owner acceptance
Run the existing Windows command with the supplied v2 corpus and evaluation directories. No repeated setup/model download or evaluation necessary. Confirm 21 published reports and both models ready, search a hypothetical case and generate one evidence comparison. Windows execution of this Phase 4A package remains pending. Private artifacts stay outside Git. Independent human source rights, privacy, accuracy and status review, product release preparation and deployment remain separate gates.
