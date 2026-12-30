# Phase 4B2 validation — dynamic source-screened extractive RAG

Baseline Phase 4B1 scratch commit 18a3ae4. Owner Windows Phase 4B1 startup, BGE hybrid PubMed search (97 reported hits, 20 candidates) and Europe PMC timeout with usable partial results documented in conversation. No architecture rewrite, new dependency/model, new persistent dataset, remote deployment, or GitHub push.

## Actual live checks (Linux CPU, real providers and models)
Discovery and compare are separate endpoints. Tested against actual Europe PMC/PubMed and official PMC OAI-PMH XML. No source XML, source prose, real patient information or model weights are packaged. Times are observations, not Windows performance promises.

| Search | Discovery | Evidence outcome |
|---|---|---|
| syncope, atrial myxoma | 78 EPMC / 80 PubMed hits; 38 distinct candidates in pool; 9.98 s | Two selected Cureus records held (explicit CC BY 4.0 not verified); no full text requests/citations; 7.35 s |
| chest pain, epipericardial fat necrosis | 26 EPMC / 28 PubMed hits, 25 distinct candidates; 7.81 s | Two selected reports held (OA status and license gate); 6.46 s, no citations; actual ASGI API, fictional-only offline mode |
| persistent fever, pseudomonas fluorescens | zero hits from exact-phrase search; 5.03 s | no full text request; demonstrates recall limitation of strict query |
| hearing loss, vertigo, vertebral artery dissection | six hits each provider, six distinct candidates; 7.43 s | Selected PMID 36536304 / PMC9762102. Front + full XML screened successfully. Actual BGE hybrid and Qwen2.5-0.5B-Instruct Q4_0 inference via ASGI /api/live/compare, HTTP 200, grounded, two distinct citation IDs resolving to two source observations, 10.09 s including acquisition and generation. Offline corpus remained fictional-v1 (five fixtures). |

The successful smoke source is a known previously reviewed **private-preview** article from v2, not an independent held-out result. The successful test started the app in fictional-only mode, and fetched its source through PMC OAI on demand; there was no private literature record in the running index and no fallback to offline RAG. Both providers responded in this test; no guarantee of Windows connectivity. No claim of clinical correctness, broad coverage or public legal clearance. Negative live attempts held records as designed; explicit refusal is not proof those articles are legally unusable in other settings.

## Focused application verification
47 application tests: 40 existing regression tests plus 7 new tests covering exact citation mapping and numeric/identifier exclusion, front gate with no full-text request, wrong identity/changed license/ambiguous consent/age/structure/unsafe XML and no overlapping observations, partial timeout with surviving eligible result, invalid/absent/abstaining model, invalid/stale search selection/no network, API opt-in/privacy and offline isolation. All synthetic (no network); actual successful and held-source tests above used real providers. Production TypeScript/Vite build passed. Browser interaction and Windows are not tested here.

Owner smoke: launch with --literature --semantic --rag --live, choose Live literature, select Hearing loss sample and the two search confirmations. Select only PMID 36536304 if returned and confirm private screening, then Screen & compare evidence. Eligible citations or explicit hold/unavailability may appear depending on live provider state. No need to re-download models or rerun earlier phases. This is not deployment or independent human approval.
