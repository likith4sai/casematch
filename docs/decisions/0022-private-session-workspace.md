# ADR 0022 — Separate private session workspace (F6A)

**Status:** implemented as a fictional research prototype. No clinical or production approval.

## Context and decision

Live published-literature discovery and a user's own document collection solve different retrieval tasks. A separate loopback-only process on port 8001 loads no published corpus and disallows live providers and Qwen, including via direct API calls. The published-literature application on port 8000 remains intact. The existing Qwen runner passes a prompt to a child process; excluding it avoids exposing imported report content in process arguments. No new model or dependencies.

Accept UTF-8 TXT (one report) or CSV (exact header `title,text`, one report per record). Read with the browser File API and fatal UTF-8 decoding; submit JSON to the local service. The FastAPI multipart UploadFile implementation can spool files to disk, so we deliberately avoid multipart uploads. This decision also avoids native PDF parsers, OCR, archive extraction and trusted filesystem paths. File names are constrained metadata, not paths to open. See [FastAPI request files](https://fastapi.tiangolo.com/tutorial/request-files/) and [MDN TextDecoder](https://developer.mozilla.org/en-US/docs/Web/API/TextDecoder).

Batch import is atomic. Limits are 5 files of up to 64 KiB in the browser (65,536 decoded characters per file on the API), 2 MiB JSON request body, report length 20–12,000 characters, 50 reports, 600 passages. Duplicate report bodies are identified by SHA-256 of case-folded, whitespace-normalized text. The local collection, IDs, text and indexes remain in RAM; no database, persistent index or data export. Mutations serialize through a lock and replace indexes only on success. Revision IDs reject requests from stale views. Exiting the server discards app-owned references. Deletion removes app access to reports and their indexed vectors, not original files.

Reuse the pinned BGE CPU inference runtime ([FastEmbed](https://qdrant.tech/documentation/embeddings/fastembed/)), BM25, reciprocal rank fusion, F3B conflict review, F2 feature extraction and F4 comparison. Chunk report text at paragraph/sentence or whitespace boundaries with a 540-character maximum; preserve exact decoded text substrings. Every citation has a report ID, passage ID and filename, logical CSV record number (including the header) or TXT record, and 1-based inclusive Unicode character offsets in the decoded report text after removal of a leading BOM. BM25 indexes full report text; dense search scores each report by maximum passage cosine. New imports embed only new passages; removal does not re-embed remaining passages. This is a pragmatic approach to long documents, not a measured improvement to the frozen external benchmark.

Use the existing rule-based evidence selection and passage-linked feature comparison. No unsupported generated narrative. F5 found scope and missing-documentation failures in those heuristics; F6A inherits them and displays a warning. Source IDs and offsets establish provenance, not medical support. No tuning on F5. Further improvements require fresh development examples and untouched assessment.

## Boundaries

Fictional, non-identifying reports only. A checkbox and syntactic checks cannot detect all sensitive information. Loopback binding and origin/host guards are protections against accidental external access, not authentication, OS isolation or protection from local malicious programs. All tabs on the same server share the same in-memory collection. The browser, Python allocator, OS swap, caches, screenshots, crash dumps or monitoring may retain data. Clear/remove are not secure erasure. No real-patient upload, remote hosting, multi-user access, encryption-at-rest claim or hospital compliance claim. No PDF, DOCX, OCR, persistence, or clinical decision support in F6A.

Further work requires independent privacy/security review, explicit authorization and threat model, access control, OS/process isolation, secure lifecycle and independently evaluated evidence behavior before any wider scope. Keep the working fictional demo and live research feature usable.
