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

## F2 feature evaluation

External test examples adapted from [negspacy build_med_docs](https://github.com/jenojp/negspacy/blob/d5f322450b60f07ec9d93dbcb01f4ab6113740b3/tests/test_scispacy_dep.py). Medical target spans and binary labels retained. Cue-only, subject/verb and commented targets excluded. [License](https://github.com/jenojp/negspacy/blob/d5f322450b60f07ec9d93dbcb01f4ab6113740b3/LICENSE) follows.

MIT License

Copyright (c) 2019 Jeno Pizarro

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

[medspaCy](https://github.com/medspacy/medspacy) 1.3.1 and spaCy 3.8.21 were used in an isolated comparison environment only. No dependency, model, or terminology resources from these packages are distributed.

## F3A optional research environment

The unlabelled-corpus comparison used [scikit-learn](https://scikit-learn.org/stable/modules/generated/sklearn.decomposition.TruncatedSVD.html) 1.8.0, [NumPy](https://numpy.org/) 2.3.5, [SciPy](https://scipy.org/) 1.17.0, joblib 1.5.3 and threadpoolctl 3.6.0. These projects use BSD-style licenses. See their distributions for bundled third-party terms. No library binaries, fitted vectors, data or neural weights are distributed. The earlier R2MED and BGE notices apply.

## F3B evaluation only

Jin et al., [MedCPT](https://pmc.ncbi.nlm.nih.gov/articles/PMC10627406/), Bioinformatics (2023). The [NCBI model card](https://huggingface.co/ncbi/MedCPT-Cross-Encoder/tree/71caf65d4927987813984f54c284405a13fcca49) labels the model public domain. The linked LICENSE file was empty. The [third-party Q8 ONNX export](https://huggingface.co/datagodzilla/MedCPT-Cross-Encoder-ONNX/tree/df98c9787f19058d557407b362beff54e608c0b0) points to the NCBI terms. Used privately for research only. No conversion code, tokenizer or model parameters are redistributed. R2MED restrictions in the F1 notice still apply.

## F8 public distribution

The compiled browser bundle incorporates React, React DOM and Scheduler under their MIT license; the build preserves their full distributed copyright and permission notice in the emitted JavaScript. The public source export checks it before deployment. The pinned BGE model is acquired and hash-verified during the hosting build, not included as a repository weight file or offered as a browser download. See the existing BGE model notice above and [pinned model specification](apps/api/model_spec.json). NumPy, already a dependency of the optional local inference stack, is also pinned in the no-model regression-test environment. Third-party terms apply separately from the owner's as-yet unspecified CaseMatch source license.

## F9 optional remote inference

[IBM Granite 4.0 H Micro](https://developers.cloudflare.com/workers-ai/models/granite-4.0-h-micro/) is available through Cloudflare Workers AI according to its provider catalog. This source release includes no Granite weights, code or tokenizer; provider/model terms and [data usage](https://developers.cloudflare.com/workers-ai/platform/data-usage/) apply to remote inference. Only authored fictional fixtures are sent upon explicit consent. No new third-party runtime dependency or clinical article release.
