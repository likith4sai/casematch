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

## Phase 2B
Optional local inference dependencies: FastEmbed 0.10.0 (Apache-2.0), ONNX Runtime 1.32.0 (MIT), NumPy 2.5.5 (BSD-3-Clause and bundled component licenses, see package metadata), Hugging Face Hub 2.8.0 (Apache-2.0), Tokenizers 0.23.3 (see upstream package notices). Runtime versions pinned in requirements-ml.txt; remaining dependencies are resolved by pip. The MIT-identified BAAI/bge-small-en-v1.5 model and Qdrant/bge-small-en-v1.5-onnx-Q conversion are credited in ADR 0009. Download is user-side at a pinned revision with exact file hashes; no model weights or third-party code redistributed in this patch. Complete transitive and model distribution notices remain a release gate.

## Phase 3
Qwen/Qwen2.5-0.5B-Instruct-GGUF (Apache-2.0), revision 9217f5db79a29953eb74d5343926648285ec7e67, Q4_0 model file. llama.cpp b6500 CPU x64 prebuilt runtime (MIT; retain bundled third-party notices in local runtime directory). See ADR 0010 and rag_model_spec.json for official source links, exact SHA-256, and versioned runtime files. Model and runtime are downloaded locally, not redistributed in the source patch. No new Python or npm packages. Third-party dependency/security and distribution review remains required before public release.


## Phase 4A
No new third-party code, inference models or runtime dependencies. Sixteen additional article-text records were individually source-screened for explicit CC BY 4.0. Private v2 data retains per-article attribution, source and license links, modification information and a manifest-bound screening ledger. CaseMatch does not distribute original article XML, images or private patient records. Article copyright permission is not comprehensive privacy or public-release authorization; independent review is pending for all 21 records.


## Phase 4B1
No new dependencies, model files or third-party code copied. Europe PMC and NCBI PubMed are credited as live metadata sources; provider terms, [NCBI disclaimer](https://www.ncbi.nlm.nih.gov/About/disclaimer.html) and individual article rights apply. See ADR 0012. Search returns bibliographic title and citation facts plus original publication links, not abstracts, clinical text or newly licensed source observations. CaseMatch does not assert rights over returned publications.

## Phase 4B2
No new third-party dependencies, model files or copied code. The official [PMC OAI-PMH API](https://pmc.ncbi.nlm.nih.gov/tools/oai/) is the optional live evidence source; [PMC developer terms](https://pmc.ncbi.nlm.nih.gov/tools/developers/) and article-specific licensing apply. Every displayed source excerpt must pass article-specific [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) screening and carries source URL, title, authors, citation, copyright notice, license link and excerpt/modification notice. Images, tables, supplements and raw XML are not distributed or stored. Copyright permission does not establish patient privacy, independent consent, public-release approval or clinical accuracy.

## F1 evaluation sources

Xiangxu Zhang, Lei Li, Zheng Liu and Xiao Zhou, [R2MED: A Benchmark for Reasoning-Driven Medical Retrieval](https://aclanthology.org/2026.emnlp-main.2138/), EMNLP 2026. [PMC-Clinical](https://huggingface.co/datasets/R2MED/PMC-Clinical/tree/812829522f7eaa407ef82b96717be85788a50f7e) card lists [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its upstream [PMC-Patients](https://huggingface.co/datasets/zhengyun21/PMC-Patients) source lists [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), also identified in the R2MED paper. Respect those upstream conditions. CaseMatch generated its own query grouping, alternate same-publication exclusion and aggregate results. No upstream narratives, answer text, relevance lists or model weights are bundled. For any adapted dataset material in the split metadata, retain attribution and apply CC BY-NC-SA 4.0. This is separate from any software license. Private research evaluation only pending further rights review.
