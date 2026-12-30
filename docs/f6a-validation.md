# F6A — Private case workspace validation

Base: frozen F5 checkpoint `5c4d80b`. F6A adds a separate fictional session collection and leaves frozen benchmark results and the published corpus path unchanged. No new runtime dependency, model download, data upload to an external service, or clinical record.

## Engineering checks

- Full API suite: **111 tests passed**, including 8 new private-workspace tests. Coverage includes import, canonical citations, malformed and duplicate files, atomic rollback, revision invalidation, removal, clear, loopback/origin checks, forbidden live/Qwen operations, bounded request bodies and incremental indexing.
- Production frontend build passed (TypeScript and Vite 7.3.8, 32 modules).
- Actual local pinned BGE inference in the Linux implementation environment, with new network sockets and connections blocked through the existing F5 seccomp policy. Imported three fictional TXT reports, semantic and hybrid both ranked the intended hearing-loss report first for a single known-target query, and rule selection returned its exact E1 source passage matching hearing loss and vertigo. Added a fourth report and confirmed existing vector objects were reused. Removal and empty collection verified. Observed importing the first three reports took 0.054 s and semantic/hybrid query each took 0.021 s, measured on this environment with initialized model, not a Windows laptop benchmark. These are smoke tests, not generalization, privacy guarantees or clinical performance metrics.
- Actual headless Chromium browser smoke against local BM25 server: load four examples, import an actual fictional TXT file, search, inspect exact source, rule comparison with passage links, absence of the live and Qwen actions, remove, reload, 390px viewport without horizontal overflow, clear, and disabled search at zero reports. External browser requests blocked. All passed. This does not replace owner Windows acceptance or a full accessibility audit.

## Owner acceptance

After applying the F6A patch to the F5 code, reuse the existing virtual environment and model:

```powershell
python scripts/run_local.py --private --semantic
```

Open http://127.0.0.1:8001. Select **Load 4 fictional examples**; enter a fictional case such as `Sudden left-sided hearing loss and vertigo`, confirm, search with Hybrid, open **View evidence**, and use **Show key passages**. The source locator points to the imported record rather than a publication. An imported TXT file may contain one fictional narrative; CSV files must have `title,text` as their first record and quote fields containing commas or newlines. Use the file chooser and confirm that all text is fictional. Remove a single report or clear the collection with confirmation. Reload the page and the same session remains available; terminate the server to discard it.

If no model is ready, run `python scripts/run_local.py --private` for BM25. Existing literature search still starts at http://127.0.0.1:8000 via `python scripts/run_local.py --literature --semantic --rag --live`. Private mode cannot enable live/RAG/setup flags. No changes to the prior data directories, benchmark splits, or inference downloads are needed.

## Limitations and pending checks

Windows owner smoke pending. Existing clinical context/absence/abstention limitations from F5 remain unresolved, and private indexing is not evaluated beyond authored integration fixtures. No genuine patient reports, independent security review, secure deletion, durable encrypted storage, authentication, OS isolation or production release. Read [ADR 0022](decisions/0022-private-session-workspace.md) for the full boundary.
