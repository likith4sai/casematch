# ADR 0004 — Hardened, bounded PMC live acquisition (v0.3.0)

Date: 2026-12-19. Status: implemented and offline-tested; owner regression
and small live Kaggle test pending. F1 remains open.

## Decisions and precedent

- Continue the officially supported NCBI E-utilities API, not scraping or
  PDF/image acquisition. ESearch takes the already tested title/OA/CC
  filter plus a documented publication-year field and exclusion of linked
  corrections. EFetch accepts a comma-delimited UID list. PMC announced
  its 2026 API update and 10,000-result ESearch limit; a single small,
  frozen response avoids pagination over mutable results.
  https://www.ncbi.nlm.nih.gov/sites/books/NBK25499/
  https://ncbiinsights.ncbi.nlm.nih.gov/2026/01/06/updated-pmc-e-utilities/
  https://pmc.ncbi.nlm.nih.gov/about/userguide/
  https://pmc.ncbi.nlm.nih.gov/tools/developers/
- One year per frozen cohort (2022–2026 supported for initial experiment);
  start with 2024 and at most ten new IDs. Initial full budget at most
  150 total (20 historical + at most 130 new). Discard previously acquired
  PMCIDs from discovery, preserve returned order, record exact query,
  requested/returned count, returned and selected IDs, raw response digest,
  optional query-translation digest. Shortfall is reported, never silently
  backfilled. This is a controlled convenience sample, not representative
  biomedical sampling. Additional years/cohort extension require an explicit
  versioned decision; do not start independent overlapping runs to reach targets.
- One HTTP request per explicit invocation, no internal retry loop or
  redirects, fixed HTTPS API endpoint, 30-second timeout, 8 MiB response
  budget, maximum five IDs per EFetch. Bound request starts conservatively:
  at least 1.1 seconds after the previous completion. NCBI documents 3/s
  without an API key subject to shared IP use. Supply tool identifier and
  private contact email. Existing pilot identifier is reused by default;
  actual registration status is not established; follow NCBI contact/registration
  guidance before distributing or scaling. No API key or paid services required
  by this design. Throttling/authorization on Kaggle remains unverified.
  https://www.ncbi.nlm.nih.gov/books/NBK25497/
  https://www.rfc-editor.org/rfc/rfc9110#section-10.2.3
- A distinct versioned SQLite request journal with an immutable seed and
  replay-derived state is deliberately separate from the six old
  fingerprinted modules. Import a verified v0.2.0 pilot_import checkpoint
  by SHA and known run ID; retain exact candidate rows and source review
  dispositions; reject synthetic seed. Old checkpoint code stays byte-identical.
  Each request is reserved before I/O in a committed transaction. Successful
  batch results and status transitions commit atomically. The journal enforces
  one in-flight request, frozen cohort, terminal block and at most three
  reservations per search or candidate. A persisted retryable failure stops
  the caller; cooldown is at least 60 seconds or the server's larger valid
  Retry-After, including HTTP-date. Excessively large or malformed headers
  stop instead of shortening server delay. A retry can block the whole cohort
  at exhaustion. Explicit recovery marks interrupted reservation consumed.
  https://docs.python.org/3.12/library/sqlite3.html
  https://sqlite.org/atomiccommit.html
- Batch format: exact requested PMCIDs, count and uniqueness; response order
  immaterial. Reject missing/duplicate/extra IDs, error elements and unsafe
  XML. Every article has bounded canonicalized XML fingerprint and size;
  retain whole response digest separately. Reuse conservative pilot license
  and section heuristics; additionally screen out recognized linked
  correction/erratum/concern signals. Zero release approvals, no clinical
  narrative, raw XML, contact details, secrets, or arbitrary exception strings
  stored. This does not determine clinical correctness, consent, or actual
  single-patient structure. Publisher-level rights/privacy/notice status still
  need review against exact sanitized payload before any public index.
  https://docs.python.org/3.12/library/xml.html
  https://docs.python.org/3.12/library/xml.etree.elementtree.html
  https://pmc.ncbi.nlm.nih.gov/tools/textmining/
  https://creativecommons.org/licenses/by/4.0/
- Reuse bounded member verification and SQLite backup; live ZIP schema uses
  live.sqlite3, config, candidate IDs and summary; verify expected archive
  hash, run ID, optional expected parent digest, fingerprint and replay.
  No overwrite. Prior offline ZIP remains independently restorable using
  its own CLI. Hashes are integrity evidence, not authentication.
  No automatic fallback to smaller batches on structural/size failure:
  deliberately stop, inspect actual format, then decide a documented patch
  or bounded new experiment. No third-party backup provider or scraping.
- UTC wall-clock cooldown survives verified restore, subject to correct
  clocks; clock rollback blocks. No multi-session writer lease; require
  exactly one writer. Retry budgets are durable only in surviving DB or
  persisted checkpoint. A hard VM loss before off-VM checkpoint persistence
  can lose recent reservations; GET may be repeated. Do not claim
  exactly-once HTTP or protection across lost state. Save checkpoints before
  and after each bounded live invocation; independently back up each version.
  Real interrupted-workload recovery remains untested.

## Evidence

Authoring environment Python 3.12.16, SQLite 3.55.0, Expat 2.11.0,
Node v24.24.0. 87 tests passed (58 previous + 29 new) from clean source.
Tests use synthetic fixtures only: 403, 429/date cooldown, retry budgets
across restore, exact batch ID set/order, invalid XML, correction and
license exclusions, one request per adapter, blocked/partial/no-clobber
handling, interrupted reserved request, rollback, wrong seed and checkpoint
corruption, source/config compatibility and frozen discovery. No live request
made from authoring workspace.

Actual user's historical checkpoint, known SHA
6757f57f78512ec82e4a2decf70a8eab37952366ef6c09ce4590a5ad60f839ff,
run 039b44b7b2b24257a35454826a14cdda, bridged successfully. All 20 exact
historical rows unchanged: 19 candidates, 1 screened out; review pending
14, provisional 2, hold 3, excluded 1. A temporary isolated MOCK adapter
fixture ran 10 artificial IDs, restored 5+5, no repeated fetch, and verified
parent/child snapshots. Mock data deleted; not part of public corpus.
No actual new article fetched, no dataset release or ML training.

Legacy source fingerprint:
29bd4b12c5651c8835fa6a1bd2502e9a1ba446314fede9e4b9ff15dd5d77d4af
New live source fingerprint:
d40c589d78629ab56211ee0f31b420a086a8ce21fb686332ca97c1476e31354f

## F1C-2 checklist

- [x] Offline implementation and tests; prior fingerprint unchanged.
- [x] Historical bridge and isolated mock checkpoint/resume.
- [x] Owner Windows regression and commit.
- [x] Existing Kaggle notebook: overlay only new code, verify fingerprints/tests.
- [x] One live ESearch: freeze at most 10 NEW IDs (2024 pilot).
- [x] One live EFetch <=5 IDs; confirm raw response format, identity and dispositions.
- [x] Persist checkpoint; recover from durable input and process next <=5.
- [ ] Verify actual response/format, rate/cooldown behavior, article source
      review, and exact-payload release gate before expanding.
- [ ] F1: 100 unique human-reviewed eligible cases; no approvals yet.
