# F1C-2 — Bounded live acquisition implementation

This additive source patch requires the committed F1C-1 foundation. It
does NOT modify its prior modules, private checkpoints, package dependencies,
or owner feasibility log. All current tests are offline.

## A. Windows (only first step)

Download CaseMatch_F1C2_Live_v0.3.0.zip. In the existing repository:

```powershell
Set-Location "$HOME\Projects\casematch"
git status
Expand-Archive -LiteralPath "$HOME\Downloads\CaseMatch_F1C2_Live_v0.3.0.zip" -DestinationPath .
npm.cmd run check
```

Expect 87 tests, OK. Do not use -Force. If any errors, stop; do not execute
live commands. Only commit after the owner's test passes. Add the actual
new evidence (date, environment, measured test count, limitations) to
docs/feasibility.md, update the ADR's owner-verification checkbox, then
stage the five new live modules, test, two docs and feasibility note.

## B. Existing private Kaggle notebook (after Windows gate)

Reuse CaseMatch - F1C1 Acquisition Recovery. Do not create a notebook for
this step; add a Markdown section "F1C-2 — Live acquisition". Keep existing
rec-ds source and casematch-f1c1-checkpoints inputs attached. Upload ONLY
the new additive patch as private input (not the entire old source or
historical data again). If Kaggle unpacks the source ZIP, copy its allowed
new modules and test into a new writable source directory together with
existing mounted source. If retained ZIP, verify exact allowed members
before unpacking. Do not mutate mounted files or old source in place.
Verify old fingerprint, new fingerprint (ADR), and run 87 tests BEFORE
enabling Internet. CPU only. Do not Run All old milestone cells. Follow
the next verified cell-by-cell instructions rather than guessing input
paths.

Use the existing verified pilot-checkpoint.zip or its already attached
pilot-checkpoint.zip.b64.txt; reconstruct original bytes if necessary
and compare the known SHA-256. Do not use demo-005/010 as a seed. Those
are synthetic recovery proof, never historical data. Init creates a new
live ledger with the 20 exact historical records, not a replacement
of their source metadata. Maintain one logical live run in one notebook.

## C. Operator interface (reference; first live run requires explicit go-ahead)

CLI module: python -m pipelines.acquisition.live_cli

```text
init DATABASE SEED --seed-sha256 HASH --seed-run-id RUN --year 2024 --count 10
status DATABASE
checkpoint DATABASE ZIP --parent-sha256 HASH
discover DATABASE --allow-network
fetch DATABASE --allow-network --limit 5
recover DATABASE --previous-writer-stopped
restore ZIP DATABASE --expected-sha256 HASH --expected-run-id RUN [--expected-parent-sha256 HASH]
```

Network commands prompt for private contact email, no API key or secret
in source. Use a registered tool identifier if applicable (see NCBI
guidance). For Kaggle use direct Python API with getpass in the notebook,
not contact passed on CLI or saved in environment output:

```python
from pipelines.acquisition import live_client, live_runner, live_state, live_checkpoints
# After exact seed hash and source verification, initialize a new run once:
# result = live_state.initialize(db, seed, seed_hash, seed_run_id, year=2024, count=10)
# Save initial checkpoint with verified seed parent; persist output before network.
# Contact entered privately; choose the appropriate tool identifier.
# adapter = live_client.LiveClient(getpass("NCBI developer contact email: "))
# result = live_runner.run_once(db, "SEARCH", adapter)
# Check and persist verified discovery snapshot BEFORE fetching.
# result = live_runner.run_once(db, "FETCH", adapter, limit=5)
# Save checkpoint again, with previous archive SHA as parent.
```

Each call makes at most one request; no auto-retry or loop. Observe
not_before_ms (UTC epoch milliseconds); do not retry early. Normal
completion sets 1.1 s minimum interval after response. A retryable
outcome persists a longer cooldown (>=60 s, Retry-After honored);
stop for inspection and save current checkpoint. BLOCKED stops
the entire cohort, including HTTP 403/401, malformed/missing/duplicate
batch identity, unexpected status or encoding, or exhausted retry budget.
Do not change config or reduce wait to bypass the block. A reserved
request after interruption must be explicitly recovered only after old
writer stopped; this consumes its attempt. Use a single writer.

Store verified initial/discovery/partial/final archives as named outputs
in the existing notebook version, independently download backups at major
milestones and verify hashes. A locally written archive isn't durable
until saved outside VM. Use attached original ZIP or already available
Base64 transport only when necessary; never repackage the original bytes.
Because a VM crash before durable persistence can lose its most recent
local writes, a restored earlier snapshot cannot promise exact network
attempt counts across lost state. A live restore will exercise this
boundary with a controlled interruption and a durable checkpoint.

## D. What to check in first live experiment

- 20 historical records and review totals unchanged, release_approved=0.
- Discovery returns up to 10 new PMCIDs, no overlap with the seed, exact
  frozen IDs, query and count logged. Do not silently select new results on
  resume. If fewer or blocked, report actual result; inspect query semantics.
- Batch one requests <=5 IDs; strict returned identity before committing
  results; successful candidate/eligibility rejects accounted for separately
  from request-level failure. New candidates always need manual review.
- Report real request attempts, article-level attempt count, returned counts,
  blocked/retryable reasons, response and candidate metadata digests. No
  raw article XML, full clinical narrative or credentials in artifacts.
- Save verified checkpoint and restore independently, then process only
  unfinished IDs. Never reset the run to bypass cooldown or retry budget.
- First experiment does not itself prove acquisition of 100 approved
  papers. Recheck publication notices, license scope, consent and privacy
  before actual release preparation. Raw extraction, final human approval,
  clinical text deduplication and export are deliberately not implemented.

See ADR 0004 for verified precedents, test evidence, and limitations.
