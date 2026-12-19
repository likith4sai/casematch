# ADR 0006 — Human-reviewed minimized corpus gate (v0.5.0)

Date: 2026-12-19. Status: implemented, author-offline-tested; owner Windows
and Kaggle, actual draft review and private corpus export pending.

## Decisions and precedent

- PMC availability does not establish permission. Keep the existing
  CC BY 4.0/CC0 whitelist, require article-specific review of license,
  third-party material, publication consent and residual privacy/reuse
  constraints, and preserve attribution/notices and changes. CC BY requires
  attribution and an indication of changes; privacy and other rights may
  constrain reuse. The gate conservatively requires a DOI and bibliographic
  attribution for V1; legitimate no-DOI cases are deferred rather than
  auto-approved. Consent to participate alone does not establish consent for
  publication or further reuse.
  https://pmc.ncbi.nlm.nih.gov/tools/textmining/
  https://creativecommons.org/licenses/by/4.0/
  https://icmje.org/recommendations/browse/roles-and-responsibilities/protection-of-research-participants.html
- Check publication version/status at review and again before publication.
  Crossmark and publisher notices provide update signals, not a guarantee
  of complete notice coverage. Explicit reviewer evidence URLs are
  retained in the private review, not fetched by the gate.
  https://www.crossref.org/documentation/crossmark/
- Require operator-written minimized paraphrases, no raw narrative
  persistence. A fingerprint proves integrity, not consent, factual accuracy,
  privacy or anonymization. Clinical narrative may contain identifying
  combinations even without obvious direct identifiers. HHS guidance on
  free text is a useful caution here, not a claim that HIPAA applicability or
  compliance has been established. Length/contact/verbatim guards reduce
  accidental copy but do not constitute reliable de-identification. Human
  checks include source fidelity, enough meaningful information, one
  patient, linkability, rights and attribution. Exclude uncertain cases.
  https://www.hhs.gov/hipaa/for-professionals/special-topics/de-identification/index.html
- Keep old acquisition/extraction code byte-identical. Reuse existing
  exact-member ZIP/manifest verifier, SQLite read-only restore and canonical
  SHA-256 hashes. The initial loader handles our existing two-batch
  ten-article F1D-3 checkpoint chain. Future larger cohorts need validated
  report integration; draft/review and corpus builder operate on trusted
  cohort metadata independently of the ten-case pilot. Do not call the
  build API with externally fabricated cohort dictionaries. This is a trusted
  local review workflow, not a security boundary or an authentication
  system. Explicit review is an attestation, not proof of human identity.
- Review the complete canonical minimized draft, including attribution,
  stable case/passage IDs and article/paragraph provenance. A separate review
  record binds the draft digest, eight explicit checks, source evidence,
  pseudonymous reviewer ID and date. Default template is PENDING and all
  checks false; a single incomplete or unmatched review prevents export.
  No automatically generated approval, fabricated evidence, or automatic
  skipping of invalid submitted drafts. Only explicitly selected, valid
  approved drafts are included. Exact draft hash changes invalidate reviews.
- Deterministic canonical JSONL (one record per candidate PMCID) plus a
  corpus manifest and review hashes. Review evidence and reviewer ID remain
  private. Do not include raw XML or original prose in output; exclude exact
  verbatim paragraph matches and conspicuous contact signals. Paragraph-based
  reviewed segments are ordered and carry hashes/locators; token-aware
  chunking and semantic dedup are future work. Private archive is verified
  before atomic no-clobber publication to the local output path; publication
  to a public endpoint is a separate authorization/review decision.
  https://docs.python.org/3.12/library/json.html
  https://docs.python.org/3.12/library/hashlib.html

## Implementation evidence

Authoring environment Python 3.12.16 and Node v24.24.0. 153 automated
tests passed: 122 previous + 31 new review/corpus tests. Synthetic XML,
minimized fixture prose, fictional attribution, and fake approval records
used only within tests. Coverage includes exact parent chain/source,
held/unsupported candidates, provenance order, missing rights attribution,
obvious contact and verbatim safeguards, pending/incomplete review,
review invalidation on modifications, duplicate cases, deterministic output,
no-clobber export, independent checkpoint member verification, and nothing
written when validation fails. No real text, approvals, or live requests
in authoring environment.

Actual metadata-only user archives were loaded with pinned digests:
live-003.zip c9d0bf9ff5e614e66f79f770c9176ab1e0f1217487d1f19ed6a5de2e6654a6c7,
extraction-batch-01.zip 60e5f208eeeefce507c875ef06be5175c5fce1f135511f730343d2ab2f1f64e2
and extraction-batch-02.zip edc08784acf2d2e5cd696dd5b8a9ce72ce495ac57649725a2427a4037b124523.
Ten exact articles, 16 paragraph metadata entries, 5 candidates, 1 multi-case
hold, 1 unstructured hold, 3 non-English exclusions, 0 release approvals.
Empty unreviewed corpus export rejected. Prior acquisition code digests
unchanged (F1C-1 29bd4b12c5651c8835fa6a1bd2502e9a1ba446314fede9e4b9ff15dd5d77d4af;
F1C-2 d40c589d78629ab56211ee0f31b420a086a8ce21fb686332ca97c1476e31354f).
Old extractor source SHA-256 unchanged:
384be423e85cd1d50cdeb8ef7235296bdafb987bc6e93ec2b7a13e2bd1c23229.

## Acceptance checklist

- [x] Implement private draft/review gate and deterministic corpus export.
- [x] 153 author-offline tests passed; actual completed extraction chain restored and unreviewed export refused.
- [x] Owner Windows regression and commit.
- [ ] Existing private Kaggle notebook overlay, offline tests, actual metadata load.
- [ ] Individually review actual source reuse/notice/consent/privacy, patient separation and exact minimized draft; no automatic approval.
- [ ] If actual review passes, privately export, independently restore and confirm useful minimized corpus records.
- [ ] Extend verified acquisition/extraction cohort workflow and complete 100 eligible reviewed cases (F1).
- [ ] Before public deployment, recheck publication status, permissions, privacy and attribution of all release assets.

The first five candidates are not a claim of five approved clinical cases.
No public deployment, retrieval metrics, model training or release claimed.
