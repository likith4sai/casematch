# ADR 0005 — Versioned conservative JATS extraction (v0.4.0)

Date: 2026-12-19. Status: implemented and author-offline-tested; owner Windows
and Kaggle verification pending. No release approvals.

## Audited input

The supplied F1D-1 metadata-only audit reports recorded canonical hash
matches for all ten new articles. Source audit file digests:

- audit-01.json:
  749ab458231fb93c7fd0327a57659e8e220909abd25bd89f791ec4f67cd07981
- audit-02.json:
  b91bb9097be113c065446696428e2ac6f0984e7ab5a0fd1a121ceedc1e7ce519

The first batch showed recognizable Observation and Methods and case
presentation sections, standard case sections and a five-section numbered
case series; the second showed an uppercase case report section, an untitled
opening section in a letter and three Chinese-language entries with CC BY 3.0
evidence. These are metadata observations, not actual narrative extraction,
permission or single-patient validation. Article type alone is insufficient
to identify a case.

## Decisions and supporting precedent

- Use JATS/XML structure and a narrow normalized heading allowlist, plus
  recognized semantic sec-type values. NLM's Publishing Tag Library describes
  optional sec-type and nested sections; unheaded sections may occur. Do not
  treat one exact heading taxonomy as universal, or accept the entire body
  as a case. The audit is our direct local evidence for the two additional
  headings. Observation needs a case-report context or explicit case type.
  https://jats.nlm.nih.gov/publishing/tag-library/1.4/attribute/sec-type.html
  https://jats.nlm.nih.gov/publishing/tag-library/1.4/element/sec.html
  https://jats.nlm.nih.gov/archiving/tag-library/1.4/element/sec.html
- Recognize multiple-patient structural signals and hold them rather than
  merging or splitting patients automatically. A single recognized root is
  only a heuristic; it cannot establish how many patients a text describes.
  Untitled/general letters and unknown nested content are deferred until
  evidence supports reliable extraction. Preserve paragraph order and source
  locators. No character truncation to meet a future model context window.
  Remove embedded media, tables, citations, supplementary and nonclinical
  sections. Paragraph-only V1 may omit relevant facts in other elements.
- English-only V1; missing language held, non-English out of scope, selected
  mixed-language paragraphs held. This is metadata-based screening rather
  than language detection. Preserve the original strict CC BY 4.0/CC0
  whitelist and publication-notice caution. CC BY 3.0 is not intrinsically
  forbidden; it is outside the approved V1 whitelist. Archive availability
  and a license signal are not complete rights, attribution, privacy,
  consent, correction or retraction checks. Review exact sanitized content
  and third-party rights before release.
  https://pmc.ncbi.nlm.nih.gov/tools/textmining/
  https://creativecommons.org/licenses/by/4.0/
- Reuse the existing bounded, safe batch parser and canonical SHA-256
  identity contract. Require independently trusted hashes and exact ID set
  before any extraction; separate source-version integrity from clinical
  similarity. No network path, dependencies, raw data writes, acquisition
  ledger mutations, publishing or automated approval. Use stable explicit
  metadata projection, not recursive dataclass serialization. The default
  repr omits narrative, but the caller remains responsible for not dumping
  objects or raw XML. Python ElementTree is already the established parser.
  https://docs.python.org/3.12/library/xml.etree.elementtree.html
- Keep the new module separate from fingerprinted acquisition code. This
  avoids invalidating the previous source-specific checkpoints. Do not
  change the query, legacy screening dispositions, retry ledger or budgets
  for the extraction experiment. Keep the existing notebook, reuse mounted
  sources and verified artifacts; patch once, stage in writable temporary
  directory, test offline, then verify the bounded real cohort.

## Evidence at implementation

Authoring environment Node v24.24.0 and Python 3.12.16. All 122 automated
tests passed: existing 87 plus 35 new extractor tests. Fixtures use only
artificial article IDs, XML and text; no real case narrative. The ten-shape
synthetic fixture tests replicate audit structural patterns and yield 5
STRUCTURED_CANDIDATE, 1 MULTI_CASE_HOLD, 1 MANUAL_REVIEW_HOLD and 3
OUT_OF_SCOPE. All ten remain release_approved False. The suite also covers
license/language/notice gates, deterministic paragraph order, nested
section handling, citation/media exclusion, metadata-only projection,
fingerprint mismatch, malformed/unsafe XML, missing/extra/duplicate ID,
size/depth limits and compatibility.

Existing acquisition source fingerprints unchanged:

- F1C-1:
  29bd4b12c5651c8835fa6a1bd2502e9a1ba446314fede9e4b9ff15dd5d77d4af
- F1C-2:
  d40c589d78629ab56211ee0f31b420a086a8ce21fb686332ca97c1476e31354f

The four actual user acquisition archives live-000 through live-003 were
independently restored with the expected run and parent digests using the
combined source tree; request counts 0, 1, 2, 3 respectively. Final
acquisition state remains 4 new candidates, 6 screened out, 0 pending, 0
release approvals. This confirms restoration, not clinical extraction. No
network request or raw source narrative processed in this authoring step.

## Acceptance checklist

- [x] Add versioned extractor with no changes to legacy acquisition code.
- [x] 122 author-offline tests passing, including audit-shape synthetic tests.
- [x] Actual four prior acquisition archives remain restorable.
- [x] Owner Windows regression; inspect and commit additions.
- [x] Existing private Kaggle notebook overlay/source and regression checks.
- [x] Bounded real extraction of the frozen 10-article cohort; trusted source
      hashes, real disposition counts, metadata-only evidence persisted and
      restored, old acquisition state unchanged.
- [ ] Verify patient separation, completeness, article-level and individual
      reuse rights, notice status, privacy and attribution; review exact
      sanitized payload before approving any real case.
- [ ] F1: 100 eligible human-reviewed cases. No release approval at present.

Scope decisions: narrower English, CC BY 4.0/CC0 paragraph-first extraction
is intentional for portfolio V1. It is not a general-purpose JATS parser,
patient splitter, translation system, data de-identification system or
medical reasoning tool. No retrieval, RAG or deployment result claimed.
