# ADR 0016 — Evaluation boundary for CaseMatch

Accepted for F1. Application baseline [6b481c5](https://github.com/likith4sai/casematch/commit/6b481c5e497dfd42b7d4c3ce7c208973b1ec68c4). Evaluation code imports the existing rankers. The app does not import the evaluator, load benchmark records, or send benchmark queries to providers. No new package, server, model, private corpus release or API.

## Task boundaries

| Question | Evaluation | What remains unknown |
|---|---|---|
| Can we find another case with a related diagnosis? | R2MED PMC-Clinical, other-publication protocol | Feature agreement, consent, medical correctness |
| Can we still retrieve the small private corpus? | Existing v2 known-target regression and unrelated probes | Broad relevance or true negative rates |
| Is a sentence explicitly compatible with the query? | Existing 60-pair assertion challenge plus new separately judged examples | Generalization beyond authored examples |
| Can the providers discover a desired article? | Future frozen, hypothetical keyword suite with known PMIDs and dated provider results | Recall across all relevant literature |
| Can final citations support the displayed comparison? | Future independent review of each displayed feature against the exact passage and locator | General clinical utility |

A full report reranker sees different data from a live title ranker. Never feed external benchmark narratives or answers to remote providers. Never use the benchmark to bypass the existing publication, identity, license, consent or privacy gates. The current clinical UI accepts shorter inputs than R2MED. This benchmark bypasses the UI and measures research retrieval on full input records.

## Incremental architecture

1. F2 adds local extraction of asserted, negated, historical and uncertain features with character offsets and optional duration, onset and laterality. Preserve raw text in memory. Encode missing as unknown. Evaluate span F1 and assertion errors on separately labeled hypothetical text. Only reviewed, non-identifying phrases may be sent after explicit consent.
2. F3A measures candidate generation before reranking. Start with the pinned BM25 reference. Evaluate controlled lexical expansion or an independent dense candidate list against the same corpus and the same total candidate budget. A future full dense index requires a separate hosted batch experiment. Keep full-corpus, shortlist and live-provider measurements separate. In live testing freeze the test phrases, dates, IDs, provider order and failure states where permitted. Preserve bounded requests and compare known-target recovery per provider and after fusion.
3. F3B can compare a biomedical reranker to the shipped rankers on identical pools. Reuse the existing RRF implementation. Record nDCG@10, recall@10, latency, peak memory, model revision, truncation and failures. Promote only a repeatable development improvement over the best simple baseline with acceptable resource costs and no identified safety regression. No automatic production promotion from small samples.
4. F4 uses feature-level support, conflict and missing states with source locators on screened evidence. Compare deterministic selection with the Qwen selector on identical eligible passages. Evaluate support and abstention separately from retrieval. Keep original evidence text server-owned.
5. F5 freezes one candidate, baseline, cutoffs and evaluation code before scoring test. Report paired differences by connected group with uncertainty, show failure examples without private excerpts, and disclose exclusions. A change after test inspection needs fresh confirmation data. Report complete-corpus benchmark scores separately if computed later.
6. Deployment work is independent. Keep benchmark inputs, private reports, evaluation traces and local models out of public build assets. Public demo data and hosting require their own checks.

## Decisions and sources

- [Zhang et al., R2MED, EMNLP 2026](https://aclanthology.org/2026.emnlp-main.2138/) and [published PDF](https://aclanthology.org/2026.emnlp-main.2138.pdf), sections 3.2–3.3 and source-license appendix. The clinical task uses diagnosis-linked labels, pooled retrieval, GPT-4o relevance assessment and expert review. Our split and exclusion policy are project-specific. The benchmark authors' published scores are not directly comparable.
- [R2MED data](https://huggingface.co/datasets/R2MED/PMC-Clinical/tree/812829522f7eaa407ef82b96717be85788a50f7e), [PMC-Patients](https://huggingface.co/datasets/zhengyun21/PMC-Patients), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Restrict to private, noncommercial evaluation because the upstream terms are more restrictive. Preserve attribution. No benchmark text redistribution. Recheck provenance and permissions before any wider use.
- [BioASQ](https://participants-area.bioasq.org/datasets/) lists CC BY 2.5 with NLM source conditions. Its questions, gold article links and snippets suit secondary biomedical QA retrieval. They do not directly label similar cases. No BioASQ files required here.
- PMC-Patients supplies patient-patient and patient-article citation graph associations. Those are weak relevance proxies and overlap R2MED provenance. Do not count it as independent validation.
- [MedCPT](https://pubmed.ncbi.nlm.nih.gov/37930897/) is a candidate comparison in F3B. No weights or third-party implementation were added.
