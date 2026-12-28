# ADR 0009 — Optional local semantic retrieval

Use the existing local FastAPI/React app and corpus. BGE-small-en-v1.5 is an English embedding model (384 dimensions); FastEmbed provides CPU ONNX inference. Use the Qdrant quantized ONNX model at revision `aa8f8b060edb00e03bfdd08813a2949946c8ba55`, with the exact six runtime files and versions in apps/api/model_spec.json. Model files are fetched once from Hugging Face and checked by SHA-256; no weights are redistributed. The upstream LFS SHA-256 for the weight file matched the actual downloaded bytes. Both the BAAI model card and Qdrant conversion identify MIT licensing. The user downloads the model locally; distribution notice review remains a release gate.

Precedents:
- https://huggingface.co/BAAI/bge-small-en-v1.5 — model, dimensions, query instruction.
- https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q/tree/aa8f8b060edb00e03bfdd08813a2949946c8ba55 — pinned ONNX conversion.
- https://qdrant.github.io/fastembed/ — local ONNX inference.
- https://research.google/pubs/reciprocal-rank-fusion-outperforms-condorcet-and-individual-rank-learning-methods/ — rank fusion precedent.

Embed the same case text used by BM25 (title, summary, tags, passages); add the BGE retrieval instruction to queries only. Normalize and compare exact cosine over the in-memory index; two CPU threads, one model instance and serialized query inference. RRF combines ranks, not incommensurable raw scores, with fixed k=60 and equal weights. No database, training, API credentials or persisted query index. Use hybrid by default in the UI if ready, BM25 otherwise. Default API method remains BM25 for backward compatibility. Local semantic setup is optional; initialization or inference failure explicitly falls back to BM25, preserving the source corpus and canonical evidence path.

This pilot compares known targets, not independent clinical relevance. All unrelated probes ranked by dense/hybrid; no threshold tuned on the pilot, no clinical confidence claim. Maintain source-screened private mode, no generation or deployment.
