# Current architecture

[Portfolio overview](../README.md) · [Local workflows](local-workflows.md) · [Decision records](decisions/)

CaseMatch is a local-first clinical literature research prototype with a deliberately narrower public portfolio deployment. All three workflows share React/TypeScript and Python retrieval/context modules, but the public API has a separate entrypoint and a fixed source allowlist.

| Execution mode | Source scope | Evidence scope | Boundary |
|---|---|---|---|
| Public demo | 5 fictional cases and fixed-topic Europe PMC search | Rules or optional hosted Granite selection over fictional canonical passages only | Hosted FastAPI; no arbitrary descriptions, private import or live evidence routes |
| Local research | Default fictional cases; optional 21-report private preview; opt-in Europe PMC and PubMed | Canonical fictional or screened local observations; optional individually screened PMC excerpts | Loopback, explicit remote consent, no real patient data |
| Private workspace | User-imported fictional TXT/CSV | Exact imported spans; rules only | Separate loopback port, local access code and expiring RAM session |

## Retrieval and comparison

- The corpus loader validates the manifest, shape, provenance and stable case/evidence IDs. The optional local BGE-small-en-v1.5 model produces normalized 384-dimensional embeddings with pinned ONNX files. BM25, exact cosine and reciprocal rank fusion (k=60) provide the selectable rankings. Inference failure is explicit; lexical retrieval remains available.
- Structured feature extraction uses a limited vocabulary and contextual cues for polarity, uncertainty, history, onset, timing, laterality and investigations. The alignment view separates supported shared findings from detected contradictions and unknowns. Its labels are wording-based heuristics, not clinical probabilities.
- The private workspace indexes bounded imported reports, retains source offsets and suppresses ranked candidates without supported recognized findings or with detected polarity/side conflict. A valid match may be withheld.
- Passage comparison returns bounded canonical source observations, not free-form clinical answers. Optional **local-only** Qwen selects passage IDs using constrained output; invalid IDs and unsupported output fail closed. Rules remain available when generation is unavailable. F9 adds only an optional public hosted Granite transport: exact permitted label choices are sent with the fictional passages; the existing canonical validator and explicit abstention remain in effect. Authenticated preview and production inference were verified with owner-confirmed Workers Free. The server uses the pinned Cloudflare Workers AI Chat Completions endpoint. Citation text/identity and factual support are evaluated separately.
- Public live discovery ranks publication titles and links to original records, without clinical-text acquisition. Local federated discovery queries the official Europe PMC and PubMed APIs; returned metadata is screened and deduplicated by identifiers. Optional local dynamic comparison separately screens selected PMC records for documented eligibility; failed screens are not citations. License and consent screening are not clinical/privacy approval.

## Deployment and lifecycle

- The local launcher binds to loopback. The separate private mode uses an access code and expiring single-owner session, in-memory collection and explicit remove/clear/end operations; it has no remote providers or Qwen. It does not offer hospital identity management, secure erasure or permission to process real patient data.
- The public deployment uses an allowlisted source export and a pinned model downloaded and verified at build time; the repository, private corpus, uploaded documents, evaluation datasets and Qwen artifacts are not uploaded. The separate public entrypoint accepts only supplied hypothetical scenarios and topic phrases. The provider metadata route is bounded and cached; hosting quotas and provider availability still apply.
- There is no application database or query persistence. Provider and hosting logs are outside the application's control. See the release audit, F9 online RAG notes and F7 deployment notes for the actual validation scope.

## Research configuration versus deployed configuration

The R2MED PMC-Clinical benchmark evaluated full-corpus candidate retrieval, passage segmentation and reranking. It is **not** a benchmark of title-only discovery or the small public fixture corpus. The F3A research lead did not generalize across the frozen F5 metrics; neither the experimental candidate pipeline nor the additional biomedical reranker was promoted. The app retains the measured, bounded architecture; the F6B private gate was evaluated separately with fresh authored examples.

See [F5 results](f5-results.md), [F6B validation](f6b-validation.md) and [F7 release boundary](f7-deployment.md). Earlier implementation history is retained in the decision records. No public clinical dataset, hospital deployment, clinical validation or general-purpose clinical answer generation is claimed.
