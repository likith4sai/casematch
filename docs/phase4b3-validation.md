# Phase 4B3 — retrieval quality and evidence evaluation

Baseline b69d121 (Phase 4B2). Owner Windows live search and evidence comparison reported successful; historical hearing-impairment citation issue identified in owner acceptance. No remote push, public deployment, new dependency/model or corpus expansion.

## Measured before/after: original author-created hypothetical challenge
12 diverse scenarios, five fully graded candidate observations per scenario (60 query–passage pairs, 20 positive/partial and 40 non-support). Ten answerable pools; two all-non-support pools. Grade 2 direct and compatible, 1 partial and compatible, 0 conflict/history/uncertain/other experiencer/phrase mismatch/unrelated. These scenarios were authored for this implementation, not blinded or independently clinically judged. Scores represent this controlled set only.

| Metric | Phase 4B2 | Phase 4B3 |
|---|---:|---:|
| Eligible pair precision | 9/33 (27.27%) | 20/20 (100%) |
| Eligible pair recall | 9/20 (45%) | 20/20 (100%) |
| False eligible pairs | 24 | 0 |
| Evidence Hit@1 (10 answerable) | 4/10 | 9/10 |
| MRR@3 | 0.566667 | 0.933333 |
| nDCG@3 (graded) | 0.506559 | 0.920329 |
| Correct no-support gate abstentions | 0/2 | 2/2 |

Eligibility comparison isolates old one-passage-case lexical predicate and new assertion-aware gate before rank limits. It is not measured LLM citation precision. Hybrid ranking comparison uses same existing BM25 and BGE score lists with/without the context adjustment. No-support pools excluded from rank metrics, included in per-pair metrics. Complete per-case orders, acceptances, grades and fingerprints in evaluation/context-results.json. Actual local LLM probes: auditory history two valid citations (grades 2,1), explicit absence two valid citations (grades 2,1), unrelated pool abstained with no citations.

## Previous source-known regression check (six development + 30 prior held-out)
Re-ran prior frozen queries against the installed 21-record v2 corpus with the same BGE model and original RRF search guard. Compared hypothetical broad offline context-rerank variant, not shipped for broad offline search.

| Split / metric | Original | Context variant |
|---|---:|---:|
| Development Hit@1 | 6/6 | 5/6 |
| Development MRR@5 | 1.000000 | 0.916667 |
| Prior held-out Hit@1 | 28/30 | 27/30 |
| Prior held-out Hit@3 | 30/30 | 29/30 |
| Prior held-out MRR@5 | 0.966667 | 0.940000 |

The earlier known-target benchmark was query-disjoint, not source-disjoint; other records remain unjudged. Therefore context adjustment is limited to live titles/screened evidence, not offline broad case ranking. Context-aware passage selection applies to both RAG paths.

## Real-source regression (actual providers, BGE and Qwen, Linux)
One live search: hearing loss, vertigo, vertebral artery dissection. Six Europe PMC hits and six PubMed hits, all six unique after merge; 9.78 s. Selected known PMID 36536304 / PMC9762102 from fresh results, source gate passed, actual ASGI HTTP 200, Qwen2.5-0.5B-Instruct Q4_0 state grounded, one source citation PMC9762102-E1 matched vertigo; 11.23 s including PMC retrieval and inference. The history-of-hearing sentence was not included in extracted observations or citations. No claim that hearing loss or vertebral artery dissection was established by the selected observation. Running offline corpus fictional-v1 (five cases), so no cached private record drove the result. This is a targeted regression known from before, not novel live accuracy evidence. No raw source text/XML saved or packaged.

## Verification and next
57 application tests passed (47 existing, 10 new), covering assertion/window/phrase behavior, negative and ambiguous matches, source extraction/LLM gating, ranking opt-in and synonym guard, synthetic fixture. Initial ranking test found the original penalty did not demote pure contradiction above lexical/dense fusion; fixed using a pure-conflict tier and reran final checks. TypeScript/Vite production build passed. Windows application acceptance is pending for this patch. The rule list and synthetic benchmark do not establish clinical sensitivity/specificity, actual live ranking accuracy, clinical diagnostic validity, correctness of privacy/consent automation or public release readiness. No further model or network requirements.

Owner test once using the same Hearing loss example as Phase 4B2, choose PMID 36536304 only, confirm and screen. Expect partial vertigo source comparison (or explicit hold/unavailability if upstream state changed), not historical hearing impairment as support. No repeat of earlier checks needed. Next: final usability and release-readiness review; independent validation and lawful public scope still pending.
