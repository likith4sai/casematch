# F1C-1 — Offline resumable acquisition foundation (v0.2.0)

Status: implementation and authoring-workspace verification complete,
owner Windows verification pending. F1C-2/live acquisition remains pending.
No application, model training, live API usage or release approval.

## Prerequisites

Install the F1A pilot v0.1.0 patch into the existing CaseMatch foundation.
This additive patch has only five new Python modules, one test file and
two docs; it intentionally does not replace the existing F1A code, README,
checklist, package lock, or owner feasibility notes. No pip/npm dependencies.
Use the Python 3.12 toolchain already installed. Code fingerprints include
the existing unchanged pilot source. Git config keeps Python files LF.

## Windows verification (metadata-only, no network or bulk processing)

Download the patch into Downloads and extract it into the existing repo
without `-Force`. If any file already exists, stop and inspect rather than
overwrite uncommitted work. Run the existing regression suite:

```powershell
Set-Location "$HOME\Projects\casematch"
git status --short
Expand-Archive -LiteralPath "$HOME\Downloads\CaseMatch_F1C1_Offline_v0.2.0.zip" -DestinationPath .
npm.cmd run check
```

Expected: 58 tests (33 existing plus 25 new). npm may emit its existing
config warnings; check actual exit status and test count.

There is no real acquisition command in F1C-1. The only executable runner
is a deterministic synthetic demo, with identifiers PMC1...PMC10 treated
solely as fixture IDs (not looked up, never exported). The pilot import is
read-only against the input archive/CSV, and creates a new metadata ledger.
No API email/token is needed.

## Import actual preserved F1 evidence

Use the exact pilot archive and review ledger saved earlier, not a regenerated
or spreadsheet-resaved copy (their bytes matter). The source CSV is the
AI-assisted source screen, not human approval. Keep both private.

```powershell
$pilot = "$HOME\Downloads\casematch-f1-pilot-020.zip"
$ledger = "$HOME\Downloads\CaseMatch_F1B_review_ledger_v0.1.1.csv"
Get-FileHash -Algorithm SHA256 $pilot
Get-FileHash -Algorithm SHA256 $ledger

python -m pipelines.acquisition.cli import-pilot $pilot $ledger data/f1c1/pilot.sqlite3 --archive-sha256 4bfa6e1faad64664fa824b4253180ea7163a89a17b3244de4c83bed36ca0401b --ledger-sha256 0d88f61c529f6ff1974c1d89b916287cd08d1b0223eb427a1433537e666b0260
```

If paths differ, adjust paths only. If hash mismatch, STOP and use the
verified original, never replace a known digest to suppress a failure.
Do not rerun into an existing destination; use a fresh folder or inspect
existing state with status. Expected selected 20, CANDIDATE 19,
SCREENED_OUT 1, review PENDING 14, PROVISIONAL_SOURCE_PASS 2, HOLD 3,
EXCLUDED_BY_PILOT 1, release_approved 0. attempt_count 0 means there
were no NEW simulated requests; the imported historical raw response
hashes and cohort evidence are retained. It does not mean the pilot had
no HTTP requests. Full source CSV and archive remain separate original
evidence, referenced by digests; the DB keeps preliminary decision, date,
row digest and automated screening metadata, not the source CSV's prose.

```powershell
python -m pipelines.acquisition.cli checkpoint data/f1c1/pilot.sqlite3 checkpoints/f1c1/pilot.zip
$pilotDigest = (Get-FileHash -Algorithm SHA256 checkpoints/f1c1/pilot.zip).Hash.ToLowerInvariant()
python -m pipelines.acquisition.cli restore checkpoints/f1c1/pilot.zip data/f1c1/pilot-restored.sqlite3 --expected-sha256 $pilotDigest
python -m pipelines.acquisition.cli status data/f1c1/pilot-restored.sqlite3
```

The counts must be unchanged. Keep the original SHA independently when
moving a checkpoint to a new session/computer; do not derive the expected
digest from an untrusted restored file.

## Synthetic recovery smoke test

```powershell
python -m pipelines.acquisition.cli init-demo data/f1c1/demo.sqlite3 --count 10
python -m pipelines.acquisition.cli run-demo data/f1c1/demo.sqlite3 --limit 5
python -m pipelines.acquisition.cli checkpoint data/f1c1/demo.sqlite3 checkpoints/f1c1/demo-005.zip

$digest = (Get-FileHash -Algorithm SHA256 checkpoints/f1c1/demo-005.zip).Hash.ToLowerInvariant()
python -m pipelines.acquisition.cli restore checkpoints/f1c1/demo-005.zip data/f1c1/demo-restored.sqlite3 --expected-sha256 $digest
python -m pipelines.acquisition.cli run-demo data/f1c1/demo-restored.sqlite3 --limit 5
python -m pipelines.acquisition.cli checkpoint data/f1c1/demo-restored.sqlite3 checkpoints/f1c1/demo-010.zip --parent-sha256 $digest
```

Check that the resumed batch contains PMC6...PMC10 only, CANDIDATE 10,
PENDING 0, attempt_count 10, release_approved 0. Both checkpoint archives
are immutable by no-clobber publication. Do not mix demo artifacts with
real case data. A fresh invocation on the completed demo must return no IDs.

## Optional hosted CPU verification (following Windows regression)

The only actual data used in F1C-1 is existing metadata. Bulk processing
will remain on Kaggle CPU; no GPU is needed here. To reproduce on Kaggle,
assemble private source input from repository source and tests ONLY
(no .git, data, checkpoints, secrets, unrelated files). Attach the exact
pilot ZIP and review CSV privately. Use a private CPU notebook with Internet
disabled; no packages are required. Run from the source root or add it to
sys.path. Use subprocess calls with `sys.executable, "-m",
"pipelines.acquisition.cli"`; set cwd to the source root. Replace the Windows
paths with exact mounted /kaggle/input paths and writable paths under
/kaggle/working. The commands above accept absolute paths from the notebook.

1. Run unittest discovery before any actual article work.
2. Import pilot and create checkpoint; create demo, process first five,
   create demo-005.zip, capture its digest separately.
3. Save a **private** notebook version with output persistence, verify ZIP
   in saved output, download independent backup; stop the writer/session.
4. Fresh CPU session, attach that saved output and identical source revision.
   Restore to new writable path using independently recorded SHA. Resume only
   last five synthetic IDs and checkpoint with prior parent digest.
5. Verify final archive, output counts and save a new private version. This
   proves persistence in a fresh Kaggle environment for this new scheme, not
   real clinical acquisition. If save/restore fails, retain existing evidence;
   do not scale.

## Recovery semantics and limits

A reserved attempt is committed BEFORE mocked I/O. A process death after
reservation consumes one attempt even if the result never arrived. Use
`recover-demo DB --previous-writer-stopped` only when the prior writer
has definitely stopped; it records an interrupted attempt. Resume then
retries subject to the persisted cap of three. A terminal block stops the
entire synthetic run; no bypass or automatic unblock path.

Use exactly one writer per working database. This is not a distributed
queue or multi-writer orchestration service. CLI does not enforce a
cross-session writer lease; never run parallel CLI commands on the same
working DB. SQLite transactions are short and explicit. Mock adapter
accepts injected functions in test code; it does not call NCBIClient in
the supplied CLI. The existing pilot HTTP retry function remains unmodified.
No live batching, new query execution, automatic retry scheduler, text
preparation or eligibility approval. Database/ZIP caps are conservative
F1C-1 limits, not final corpus limits.

Snapshot uses SQLite backup API, file-size/manifest and independent
SHA-256 checks, DB integrity/foreign key checks, exact cohort/config/code
digest and redundant summary checks. It reads only bounded, allowlisted ZIP
members without extracting paths. Hard-link publication (same filesystem)
prevents accidental overwrite; local Windows NTFS or Kaggle filesystem
support must be confirmed by the actual owner's test. No unsafe fallback.
An archive hash is an integrity check, not authentication; a parent digest
is a user-supplied chain reference and optional restore expectation, not an
automatically verified off-site history. Separate-process tests and synthetic
interruptions do not prove all hardware/power-loss scenarios.

## Record and commit after owner verification

```powershell
git add pipelines/acquisition/state.py pipelines/acquisition/checkpoints.py pipelines/acquisition/pilot_import.py pipelines/acquisition/runner.py pipelines/acquisition/cli.py tests/test_f1c_1.py docs/f1c-1-offline.md docs/decisions/0003-f1c-1-offline-state.md
git diff --cached --stat
git status --short
git commit -m "feat: establish resumable acquisition ledger and checkpoints"
```

Commit only source/tests/docs; data/ and checkpoints/ remain ignored.
Add actual owner results to existing docs/feasibility.md and checklist
after tests, not before. Do not mark F1 passed; zero cases are release-approved.
