# Phase 2B validation

Base: owner Phase 2A commit 8a08208. Same private release (5 published reports, 15 paraphrased passages); no new clinical data or public-release permission.

## Actual model run

FastEmbed 0.10.0, ONNX Runtime 1.32.0, CPU-only, 2 threads; pinned Qdrant BGE-small-en-v1.5 quantized ONNX weights (66,465,124 bytes). Six local runtime files hash-checked; real inference produced normalized 5 × 384 vectors; model/index initialization 2.549 s in the evaluation run. No external query inference or GPU training.

## Fixed known-target pilot

15 hypothetical queries authored from the 5 reports and frozen before running the rankers; 3 unrelated probes. Private query SHA-256: `5a3ddb54758103edc8695cbccbc0bfae93f8fb17f0caf406bbb5a83e57f9ba06`. Each query has one preselected target; remaining pairs are unjudged, not established irrelevant. This is not a blinded or independent benchmark, and the pilot is too small for generalization. No tuning against observed results. Detailed rankings, per-query latencies and manifest/model fingerprints in private results.json.

| Method | Intended target at rank 1 | At rank ≤3 | MRR@5 | Known-target nDCG@3 | Median query ms |
|---|---:|---:|---:|---:|---:|
| BM25 | 13/15 | 15/15 | 0.9333 | 0.9508 | 0.044 |
| BGE semantic | 15/15 | 15/15 | 1.0000 | 1.0000 | 20.488 |
| Hybrid RRF | 15/15 | 15/15 | 1.0000 | 1.0000 | 19.548 |

Latency is ranker wall time on workspace Linux CPU, warm after index construction; not Windows/browser latency. Semantic and hybrid tied, not evidence that hybrid universally wins. Top-3 is an easy target in a five-case corpus. Unrelated probes: BM25 returned no candidates for 3/3; semantic and hybrid returned 5 candidates for each of 3/3. No confidence threshold or abstention validated. UI reports candidate ranks, keyword overlap and explicit no-overlap warnings when appropriate. Independent human review and a more representative judged set are pending. No clinical accuracy or medical advice.

## App verification

17 API/corpus unit tests passed, including deterministic fusion and explicit fallback. TypeScript and Vite production build passed. Model setup script's local-cache validation passed; initial files were fetched and verified in this workspace, not from the owner's Windows machine.

One actual Uvicorn HTTP smoke with HF_HUB_OFFLINE=1 passed: compiled root served, semantic ready, all three methods returned PMC8050821 for a fixed target query; canonical source metadata and evidence IDs agreed with the case endpoint. Hybrid unrelated-query warning appeared. Owner Windows installation and browser interaction remain pending.
