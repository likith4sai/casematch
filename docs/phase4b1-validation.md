# Phase 4B1 validation — federated live metadata discovery

Baseline working Phase 4A patch content (scratch commit 25d87f2, derived from owner 417a9a4). Owner's Windows startup and 21-report retrieval were demonstrated previously. No cloud deployment, new dependency, new model, raw XML, abstract content, or private corpus modification.

## Actual local HTTP and real network/model inference

Used the existing integrity-checked BGE ONNX model in Linux CPU environment, running Uvicorn on loopback with literature-preview-v2 and opt-in live mode. Two distinct hypothetical keyword searches, official Europe PMC REST lite and PubMed ESearch/ESummary, no paid credentials, no upstream retries. Actual timing includes the upstream calls and local title-only hybrid ranking; not a Windows latency guarantee.

| Query | EPMC reported hits / returned / accepted | PubMed reported hits / returned / accepted | Distinct PMIDs | Ranked / visible | Wall time |
|---|---|---|---:|---:|---:|
| target lesions, erythema multiforme | 46 / 20 / 20 | 49 / 20 / 20 | 32 | 32 / 8 | 8.519 s |
| syncope, aortic stenosis | 93 / 20 / 20 | 97 / 20 / 20 | 37 | 37 / 8 | 9.022 s |

Both provider states ok in each query. Initial run checked compiled root, live status, actual local BGE/Hybrid inference and offline query after live (PMC8050821 first, same private v2 release). First run preceded the final cross-provider notice veto change; second, distinct query executed the final code with zero detected identifier conflicts or status notices. Final response checked unique visible PMIDs, canonical links matching IDs and evidence_available=false. The first run's initial loopback process was inaccessible from a separate command environment; running server and HTTP client in the same environment resolved it without an upstream retry.

Provider counts overlap; distinct counts refer to the bounded candidates in a single request, not number of clinically relevant or licensable reports. No independently judged relevance, benchmark comparison or public right/privacy review. No full-text acquisition or new evidence comparison in this phase. PubMed and Europe PMC both respond, but no guarantees about provider availability, total capacity or current publication status. Crossref enrichment and evidence eligibility remain next-phase work.

## Tests and build

40 application/corpus tests passed in one final run: 29 prior tests and 11 new tests. New synthetic fixtures cover query syntax/consent, provider adapter contracts, deduplication plus crosswalk conflict, type and identity screening, cross-provider status veto, partial/no results, 429 cooldown and fixed endpoints, invalid summary identity, single-search admission, model fallback, disabled endpoint, local-only gate and offline isolation. Tests do not contact providers. Actual HTTP probes are separately documented above. Initial failing test was a fixture construction error (overrode both IDs rather than creating a mismatch); corrected and final suite passed. Vite production and TypeScript build passed. No actual Windows or browser click test was performed here. The production frontend includes separate live workspace, explicit remote opt-in, actual source per result, provider status and candidate counts, with no live comparison button. User acceptance is one live search and switching back to offline.

## Known limitations and next step

Title-only ranking cannot incorporate findings absent from bibliographic title; dense ranking may return unrelated candidates. Source status checking is limited to returned metadata, not complete retraction/license verification. OA flag is not evidence authorization. A controlled syntax and consent are not PHI detection. Full queries are not stored by CaseMatch, but upstream providers can process/log keyword requests. No guaranteed absolute hard network cancellation; cooperative timeout and size cap are used. Contact email optional for development; register genuine tool/email per NCBI policy before public deployment. No public deployment or actual patient queries authorized. Next phase 4B2 adds bounded manual/automatic screening of authorized source XML, separately preserving the independent human review gate for public evidence.
