# F1 — Reproducible external retrieval benchmark

Source checkpoint 6b481c5 on restart/local-first. The remote branch and the local source blobs used for retrieval.py, semantic.py and evaluate_context.py matched. [Protocol decision](decisions/0016-flagship-benchmark.md) · [Frozen inputs and groups](../evaluation/f1-split.json) · [Development results](../evaluation/f1-development.json)

## Input audit and use

Private, noncommercial research only. The R2MED PMC-Clinical card lists CC BY 4.0. The published R2MED paper and upstream PMC-Patients card identify CC BY-NC-SA 4.0 for the source. The permissive card alone does not establish downstream redistribution rights. See [notices](../THIRD_PARTY_NOTICES.md). Neither source attribution nor a research benchmark establishes independent permission to publish clinical narratives.

Only three evaluation inputs are needed, totaling 129,062,053 bytes. Query-expansion variants and unrelated corpora were skipped. No article text, query text, answer strings, model weights or external code are included in this patch. The checked-in split contains public benchmark IDs and checksums. Full run traces remain under ignored data/f1.

The pinned inputs contain 60,406 documents, 114 queries, 248 unique positive pairs and 246 distinct positive documents. Each external label has integer score 1. All IDs resolve. Query doc_id lists match the qrels exactly. No repeated document IDs, query IDs, or exact whitespace/case-normalized texts within either collection were detected. Counts of queries with 1, 2, 3 and 4 known positives are 31, 45, 25 and 13. Unlisted documents are unjudged. Scores give them zero gain, which can undercount useful matches. A miss does not prove clinical irrelevance.

## Locked evaluation policy

- Use query text alone for scoring. Ignore answer, doc_id and body_system during ranking. The case descriptions in this dataset were constructed for diagnosis-linked retrieval. They may be much longer than app inputs.
- Join queries transitively by shared article IDs derived from q_PMC... and PMC..._N identifiers across queries and positive documents, and by exact case-folded, whitespace-normalized answer strings. Sort components by a fixed SHA-256 key and greedily fill 24 development slots. Reserve all remaining queries. A single shared search corpus is used. This guards known article and answer overlap, but cannot remove every synonym, paraphrase, unknown link or pretraining exposure.
- 111 connected groups, 24 development and 90 reserved test queries. The test split was audited for data integrity only. No model selection or scoring on it. No overlap between the old v2 known targets and query/positive parent IDs was found. The earlier v2 splits shared six target articles.
- Identifier check found 32 query publication IDs represented in the corpus and 36 positive links with a matching parent ID. These could be separate cases from one report. This is a shortcut risk, not proof of duplicate patients.
- Report raw BM25 with released labels as a diagnostic. For the main comparison, remove every same-parent document from the ranked list and labels before the cutoff. Global BM25 IDF and length statistics stay fixed. Six queries have no known positive left, three in each partition. Exclude those from the main metric denominator. They do not become negative examples. The remaining 21 development and 87 test queries have cross-publication references.
- Rank the entire corpus using existing CaseMatch BM25 (k1=1.5, b=0.75, original stopwords). Reuse the same top 20 eligible documents for the pinned CPU BGE model and equal-weight reciprocal rank fusion (k=60). BGE embeds the complete input string subject to the existing 512-token model limit. Longer texts can lose information. Existing rankers break ties by input order. No answer expansion, LLM inference, training, tuning or fallback.
- Macro-average over queries. Hit@1 counts a first-ranked labeled positive. MRR@10 uses the first labeled rank within ten, otherwise zero. Recall@10 divides found positives by all remaining labels, including positives outside the shortlist. Binary nDCG@10 uses log2(rank+1) discount and the ideal ordering of all remaining positives. Pool recall@20 measures the upper bound on recall attainable by reranking that pool. Unjudged results prevent claims of true precision or clinical validation.

## Optional reproduction on Windows

The app needs none of these files. Use the existing Phase 2B environment and installed BGE weights. Run from the repository root only if the private research conditions apply to you. The first command fetches the three pinned files once, verifying SHA-256. Existing valid files are reused. No Hugging Face token or new package is needed.

```powershell
.\.venv\Scripts\python.exe -m scripts.prepare_f1 --private-research
.\.venv\Scripts\python.exe -m scripts.evaluate_f1 --output data/f1/local-development.json
```

The evaluator has no network calls. It rejects input or split drift and never overwrites an output. Use a fresh output name for an intentional repeat. Optional --audit-only skips scoring, --lexical-only skips BGE. Keep --split test reserved for the final frozen comparison. Scoring here used Linux Python 3.12.16 and the pinned CPU runtime. Windows runtime and exact floating-point agreement have not been measured.

## Measured development results

One Linux CPU run using CaseMatch BM25, pinned BGE-small-en-v1.5 ONNX and RRF. Evaluation is offline and uses full corpus documents for BM25. The BGE and RRF rows are limited to BM25's eligible top 20 candidates. No test rankings were computed.

| Protocol | n | Hit@1 | MRR@10 | Recall@10 | nDCG@10 |
|---|---:|---:|---:|---:|---:|
| BM25, original labels | 24 | .2500 | .3229 | .2951 | .2580 |
| BM25, original labels on paired queries | 21 | .1429 | .2262 | .1944 | .1590 |
| BM25, other articles | 21 | .0000 | .0833 | .1349 | .0853 |
| BGE reranking, other articles | 21 | .0000 | .0496 | .0992 | .0521 |
| RRF, other articles | 21 | .0000 | .0707 | .1627 | .0910 |
| Ideal label-aware ordering within that pool, diagnostic only | 21 | .3333 | .3333 | .1984 | .2299 |

Seven of 21 pools have a known positive. Fourteen have none. Macro pool recall is .1984. RRF changes nDCG@10 by +.0057 against lexical on average (3 wins, 17 ties, 1 loss), while first relevant rank performance declines. BGE changes it by -.0331 (2 wins, 16 ties, 3 losses). The small sample does not establish an overall winner. A label-aware upper bound uses reference answers only after scoring and is never served.

A separate tokenizer length audit using the installed tokenizer.json with padding and truncation disabled found 291 of 420 candidate occurrences over 512 tokens (411 unique IDs across pools), and zero of 21 prefixed queries over the limit. BGE may miss late information. This does not isolate the cause of its lower scores. Compare candidate expansion and passage windows in independent experiments before changing model weights.

The earlier private v2 results were checked against saved orders and hashes, without rerunning them. That known-target pilot measured 28/30 hybrid Hit@1 with only 21 reports and source-aware query construction. Its results cannot be compared directly with this task. The new measurements do not estimate the performance of live discovery, citation support or patient care.

After an optional local run, reconstruct the aggregate JSON without inference using:

```powershell
.\.venv\Scripts\python.exe -m scripts.summarize_f1 data/f1/local-development.json
```

This checks per-query orders against the same pool, recalculates primary metrics and the label-aware upper bound, and reports paired wins/ties/losses. The two unfiltered BM25 diagnostics are carried through from the original run. Model and ranking code digests are in the JSON. The first-stage ranking never sees labels. The other-publication policy uses document identifiers, and the judged denominator is determined separately.

## Validation record

Four synthetic unit tests exercised metric cutoffs, duplicate/invalid labels, publication exclusion and deterministic transitive grouping. The actual run verified all pinned inputs and the partition lock and exercised real BGE inference. The optional download helper was checked on existing verified files. Initial transfer used the same revision via HTTPS directly. The fresh Windows download path was not exercised. The prior UI and API were untouched.
