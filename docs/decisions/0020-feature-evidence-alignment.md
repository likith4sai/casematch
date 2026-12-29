# 0020 · Passage-linked comparison

## Decision

Keep the F3B retrieval order. Explain the evidence for each recognised query feature separately from the search rank. Reuse F2 extraction, the local corpus, F3B conflict review and the existing screened live excerpts. Never infer absent findings from missing text.

[ConText, Harkema et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC2757457/) motivates separating negation, temporality and experiencer. [ALCE, Gao et al.](https://aclanthology.org/2023.emnlp-main.398/) motivates evaluating citation support and coverage separately. The implementation and small synthetic evaluation here are project-specific.

## Scope and safeguards

- Align recognised concepts per report. Keep explicit positive, explicit negative, conflicting, different side, mixed, contextual and missing findings distinct. Show recognised modifiers as written. A shared finding establishes neither identical timing nor matching laterality when one side is unspecified.
- Only the report passages supply evidence. Titles, retrieval scores and generated text cannot supply citations. Each link resolves to a server-owned passage ID. Display a report with opposing evidence for inspection even when it is ineligible for selection.
- Intersect existing context checks with passage-specific support. An opposite or different-side row excludes the report from selection. Mixed or contextual rows receive no credit. A matching negative requires explicit absence in both texts. Other eligible features can still support a partial comparison.
- Keep provider discovery metadata separate. Live alignment runs only after existing licensing, identity, consent and excerpt screening. The screen favours matching sentences, so the view can miss conflicts elsewhere in the article. No new provider requests, query storage or model downloads.
- Offline, offer a greedy selector which adds the most new recognised findings until coverage stops increasing or three passages are chosen. Ties follow existing candidate order. Both selectors use the same bounded candidate pool, ID validation and abstention checks. Keep Qwen as the default for existing API callers and the live workflow. No automatic substitution on failure.

## Evidence and limits

[The fixed-pool experiment](../f4-results.md) found equal synthetic coverage with fewer passages using rules. That supports offering a short selection without loading a generator. It does not support changing retrieval weights or claiming clinical accuracy. The independent support review remains open.

Set runtime telemetry opt-outs before importing the ML stack and retain the [ONNX Runtime Python](https://onnxruntime.ai/docs/api/python/api_summary.html) disable call. A network-isolated test demonstrates local inference capability. Application settings alone cannot guarantee network isolation on every platform.
