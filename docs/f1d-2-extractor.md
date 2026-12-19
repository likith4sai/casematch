# F1D-2 — Versioned clinical case extractor (v0.4.0)

Purpose: turn source-verified, structured published English case sections into
ordered in-memory paragraphs for subsequent eligibility review and preparation.
This is an offline extraction module, not a release gate, clinical model,
dataset builder, or live acquisition replacement.

## Installation and verification

Add these five files to the existing repository. No earlier acquisition
module, database, source digest, checkpoint format, dependency or root
package version is changed. The module's own version is 0.4.0.

1. Finish any outstanding F1D-1 audit documentation commit; confirm
   `git status --short` is empty. This patch assumes F1C-2 v0.3.0 is installed.
2. Verify the downloaded patch SHA-256 against the delivery receipt.
3. Extract it into the repository root (do not force overwrite existing files).
4. In Windows PowerShell run `npm.cmd run check`. Expected: 122 tests, all OK
   (87 regression tests and 35 new extractor tests).
5. Inspect the five additions. Commit only after the owner verifies the tests.
6. In the same private Kaggle notebook, reuse the mounted v0.3.0 source and
   existing verified live-003 checkpoint. Add only the new patch to a writable
   staged source directory; do not edit the read-only mounts or rerun the
   acquisition cells. Run all 122 tests, offline. Do not run a new live fetch
   until the source and checkpoint are verified and live testing is authorized.

New source SHA-256 values:

| File | SHA-256 |
| --- | --- |
| pipelines/extraction/__init__.py | 409fb5d9e7ae46ede54913ed4434f538099774f0d2443257e5c31d1325653ab6 |
| pipelines/extraction/clinical_sections.py | 384be423e85cd1d50cdeb8ef7235296bdafb987bc6e93ec2b7a13e2bd1c23229 |
| tests/test_clinical_sections.py | 3e29c1e89b17ea7ba28b17777224b5873a6629d7c3436d84a2c43a4f9ccd49b0 |

## Contract

```python
from pipelines.extraction.clinical_sections import extract_batch

# raw: bounded EFetch XML bytes already obtained through the approved adapter.
# expected_hashes: ordered mapping of actual PMCIDs to their independently
# verified F1C-2 canonical article XML hashes from the restored ledger.
# Do NOT build these expected hashes from the newly fetched XML itself.
results = extract_batch(raw, expected_hashes)
metadata_only = [result.metadata() for result in results]
```

This example assumes the two inputs already exist; it does not make a network
request. A complete response must contain exactly the requested IDs (1–5).
All recorded article fingerprints must match before extraction begins.
Malformed, oversized or mismatched batches fail without returning partial
results. Genuine source updates require a new documented review; they must
not be silently accepted by replacing the expected hash.

Each result has a fixed disposition and reason code:

- STRUCTURED_CANDIDATE: a recognized case structure, a supported article-level
  license signal and English language metadata. Still pending review.
- MULTI_CASE_HOLD: plural/numbered case signal, series title, or multiple case
  roots; no combined patient narrative is returned.
- MANUAL_REVIEW_HOLD: uncertain rights, structure, language, publication
  notice, unknown nested content or other specified structural uncertainty.
- OUT_OF_SCOPE: explicitly non-English article.

Candidate paragraphs retain source order, normalized whitespace, and
`body/sec[n]/p[n]`-style locators with same-tag, one-based sibling indices.
Nonclinical sections and embedded figures/tables/references/footnotes are
excluded. Inline cross-references to these elements are removed. This is a
text-only extract, not a claim that all clinical facts are retained. Unknown
nested case sections or mixed-language selected text cause a hold rather
than silently returning only part of that section.

The text is accessible through result.paragraphs[i].text **in memory only**.
Use result.metadata() to persist metadata; do not use dataclasses.asdict,
pickle, print paragraph text, dump the raw XML, or save narrative to notebook
outputs or checkpoints. Metadata has version, PMCID, source URL, language,
screened license, source digest, disposition, paragraph locators, lengths and
individual SHA-256 values. These hashes are provenance, not anonymization or
an assurance of consent. Every result has review_status PENDING and
release_approved False. No code changes prior acquisition decisions.

## Real-data verification plan (not completed)

For the exact ten IDs frozen by live run ade1dba6c7f54951ac60653e40dc9872,
reuse live-003.zip (known SHA-256 below), restore into a separate database
and obtain the trusted canonical hashes. The audit outputs themselves contain
no full narrative and cannot be used for extraction. After explicit live-test
authorization, use the existing NCBI adapter for two bounded batches of
at most five IDs with its required delay/contact policy. Do not repeat
ESearch or original acquisition. Stop on any fetch or integrity failure; do
not substitute newly computed hashes. Preserve only metadata-only validation
reports, hashes, batch completion and source version off-VM at each milestone.
Verify the original live ledger/checkpoint remains unchanged. Run a fresh
restore of the verification evidence before further scale-up. The notebook
orchestration and durable validation-report checkpoint will be verified
during that step; this module alone does not implement persistent job state.

Expected from the audit structure, not asserted for real XML yet:
5 structured candidates, 1 series hold, 1 unstructured hold, 3 non-English
out of scope. This expectation is a diagnostic for the frozen convenience
cohort, not a target to force. The strict license parser or newly discovered
ambiguity may change the counts. Review every discrepancy.

live-003.zip:
c9d0bf9ff5e614e66f79f770c9176ab1e0f1217487d1f19ed6a5de2e6654a6c7

F1 is not complete until 100 distinct eligible, source-verified and
human-reviewed cases are confirmed. An extraction is not a permission,
a de-identification result, a clinical relevance label, or a release decision.
No dataset text is approved for indexing or generation at this step.
