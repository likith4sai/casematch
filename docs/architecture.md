# V1 architecture

Status: selected direction, conditional on feasibility gates; not yet implemented.

## Offline
Use supported NCBI APIs to acquire published case reports; individually check license, attribution, privacy and source IDs. Extract case sections into token-aware passages (no blind truncation). Deduplicate by article and case. Build BM25 and normalized embedding artifacts, with deterministic case/passage/row identifiers. Bulk processing runs in Kaggle CPU/GPU, Colab backup. Baseline MiniLM; record model/tokenizer revision, quantization, pooling and normalization.

## Online
React + TypeScript + Vite, Tailwind and shadcn/ui. A Web Worker will run query inference and retrieval with Transformers.js/ONNX WASM; optional WebGPU only after benchmarking. BM25 case ranks and dense passage ranks grouped by case combine via reciprocal rank fusion. Return up to ten unique cases; scores are relevance ranks, not probabilities.

Hono + Zod API (Node locally; Cloudflare Workers in production). Static assets and API share an origin on Workers with Static Assets. API receives bounded case input and selected passage IDs with release ID; load canonical evidence from the matching static release, never trust client-supplied passages. Build bounded context, call a provider adapter (mock fixtures first; Workers AI GPT-OSS 20B candidate), validate structured output and citation IDs before displaying. Never persist user-submitted case text. No private patient data allowed. Retrieval remains usable on quota exhaustion or inference errors; lexical-only fallback clearly labeled if dense search fails.

## Release formats
Offline: XML source, JSONL acquisition and judgment records, Parquet cases/passages, NumPy arrays (checkpoint). Browser: versioned JSON metadata and sharded evidence, Float32 little-endian matrix, explicit passage-row ID mapping, serialized BM25 index. Manifest records corpus and model revisions, schema, dimensions, tokenizer/pooling/normalization, provenance, pipeline commit, file sizes and hashes. Exact index format to be tested before freezing.
Canonical release manifests and search evidence must refer to the same version; reject unknown release/IDs. Publish only eligible artifacts. The hosting file/count budget includes model and WASM assets, not just corpus files.

## Planned structure
`apps/web`, `apps/api`, `packages/retrieval`, `packages/contracts`, `pipelines`, `notebooks`, `evaluation`, `artifacts/manifests`, `tests`, `schemas`, `scripts`, `docs`, `.github/workflows`. Add directories when actual code needs them. Dependency pins and CI configuration are Phase 1 work.

## Deferred
No database, accounts, institutional workspaces, custom model training, reranker, multimodal analysis or agent framework in V1. Revisit only if evidence supports a change or in V2.
