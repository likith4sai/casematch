# Third-party notices

This foundation contains original documentation and a dependency-free Python verification tool; no external source code, pretrained weights, images or clinical data are redistributed.

Comparable projects credited for ideas: Digital Twin Retriever, MedLink, PMC-Patients, and MedRAG; links in ADR 0001. Before incorporating any dependencies, model weights, code or data, record exact version, license, attribution and required notices. Project source license has not yet been selected by the owner.

## Phase 1B local application
No external clinical data, model weights or upstream application source copied. All fixture text is invented. Direct dependencies declared in apps/web/package.json and apps/api/requirements*.txt; npm transitive dependencies and versions are locked in apps/web/package-lock.json. Python runtime direct and transitive dependencies are pinned; test-only transitive dependencies are resolved by pip.

| Dependency | Version | License (package metadata) |
|---|---|---|
| React / React DOM | 19.2.3 | MIT |
| Vite | 7.3.8 | MIT |
| TypeScript | 5.9.3 | Apache-2.0 |
| @types/react | 19.2.7 | MIT |
| @types/react-dom | 19.2.3 | MIT |
| FastAPI | 0.141.1 | MIT |
| Uvicorn | 0.52.1 | BSD-3-Clause |
| Pydantic | 2.13.4 | MIT |
| HTTPX (tests) | 0.28.1 | BSD-3-Clause |

These licenses were read from installed package metadata. Complete transitive license review and distribution notices are a release gate. No third-party dependencies or built bundles are redistributed in the Phase 1B source patch.

## Phase 2A
No new third-party code or dependencies. Private literature preview data is delivered separately outside Git; per-record complete attribution, source links and CC BY 4.0 license are visible in the app and recorded in the private package. No public data release approval.
