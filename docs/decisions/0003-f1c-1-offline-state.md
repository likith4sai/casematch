# ADR 0003 — F1C-1 offline acquisition state and checkpoint foundation

Date: 2026-12-19. Status: implemented, authoring workspace verified.
Owner-side Windows verification pending; no live NCBI access in this update.

## Decisions

- Preserve F1A as the working single-article pilot. Import its complete
  metadata checkpoint and preliminary review ledger with independently
  known SHA-256 values, exact allowlisted archive members and corroborated
  cohort/status/counts. Reject partial pilot import for this milestone.
  Store row-level digests and preliminary decisions, retain source files
  separately. No approval or release/export capability.
- Single-run SQLite DB, bounded frozen cohort of up to 150 unique PMCIDs,
  explicit transaction around reservation and completion, three simulated
  attempt reservations per record. Persist reservation before mocked I/O;
  after interruption explicit recovery consumes that attempt. A result and
  its attempt disposition commit together. Terminal block stops whole run.
  One writer, not distributed scheduling. No real clinical content stored.
- Python stdlib only. Exact code fingerprint and explicit schema version
  make incompatible restore fail rather than migrate automatically. F1C-2
  will require a deliberate migration/versioning decision if code changes.
- SQLite backup API for consistent DB snapshot; no direct copy of
  possible journal files. Verified ZIP contains DB, frozen config, ID list,
  summary plus file manifest. SHA-256 pinned independently at restore.
  Publish verified file without replacement using a hard link on local
  same filesystem; if unsupported fail safely. Parent digest optional,
  not automatic chain authentication. No ZIP extraction of arbitrary paths.
- Only synthetic runner callable through provided CLI, never live API.
  Existing 24 F1A tests validate mocked HTTP/parser behavior; batch mapping,
  fresh publication status check, global rate limits and real API recovery
  require F1C-2/3. No credentials, new downloads or model training.

## Established precedents

- Python sqlite3 transactions and backup:
  https://docs.python.org/3.12/library/sqlite3.html
- SQLite transactional implementation and integrity checks:
  https://sqlite.org/atomiccommit.html
  https://sqlite.org/pragma.html#pragma_integrity_check
- Python ZIP bounds/path caution:
  https://docs.python.org/3.12/library/zipfile.html
- Python hard-link API:
  https://docs.python.org/3.12/library/os.html#os.link
- PMC API guidelines, reviewed in earlier ADR:
  https://pmc.ncbi.nlm.nih.gov/tools/developers/
  https://www.ncbi.nlm.nih.gov/books/NBK25501/

## Authoring environment evidence

Linux Python 3.12.16, SQLite 3.55.0, Expat 2.11.0, Node 24.24.0,
npm 11.21.3 (existing environment proxy-config warning). Actual
`npm run check`: 58 tests passed (33 previous, 25 new). Includes
transaction rollback, interrupted reservation, independent restore,
retries exhausted across checkpoints, stale attempt, wrong ID, unsafe
XML, 403/429, no duplicate work, altered archive, invalid members,
changed config/cohort, no overwrite, no release approval. Faults injected
in fixtures; no actual network throttling or denial in this phase.

Real saved F1 inputs verified locally:
- pilot ZIP: 4bfa6e1faad64664fa824b4253180ea7163a89a17b3244de4c83bed36ca0401b
- F1B CSV: 0d88f61c529f6ff1974c1d89b916287cd08d1b0223eb427a1433537e666b0260

Actual import through CLI created 20 unique IDs: 19 candidates,
1 screened out; review states pending 14, provisional source pass 2,
hold 3, excluded by pilot 1. Release approvals zero. Backup and restore
through separate CLI processes preserved every candidate row and summary.
Synthetic 5+5 run restored into a fresh DB via separate CLI processes,
resumed only IDs 6–10, total 10 attempts, 10 synthetic candidates and 0
release approvals, matched uninterrupted logical fixture results. Parent
digest verified on final restore. No private data or clinical narrative
is bundled in the source deliverable. Windows/Kaggle filesystem and
fresh-session persistence tests still required; no claim of F1 pass.

## F1C-1 checklist

- [x] Synthetic and historical metadata import, no elevation.
- [x] Single-writer SQLite state/attempt transactions and offline CLI.
- [x] Verified backup/restore and failure regression tests in authoring environment.
- [x] Separate-process local historical import and mock restore.
- [ ] Owner Windows regression and commit.
- [ ] Hosted CPU persistence validation of new checkpoint format.
- [ ] F1C-2 hardened batch API/JATS handling before live test.
- [ ] F1 100 human-reviewed eligible reports.
