# F1E — Explicit eligibility review and private minimized corpus (v0.5.0)

Status: implementation and author-offline regression verified. Actual records
are still pending; no real case approved, no private corpus of real text
created, and no public release or model training.

## Why this gate exists

A structured candidate is not an eligible case. A license signal, a
publication-consent statement, a matched fingerprint, and one section alone
cannot establish all reuse permissions, privacy, patient separation or
clinical completeness. The operator must look at the exact source version
and exact minimized draft; exclude uncertain rights, source changes,
unresolved status, unsupported summaries or residual identification risks.
If the reviewer lacks the needed expertise, keep the item pending or exclude
it. This is not medical or legal certification or an anonymization system.

No raw clinical narrative, raw XML, genuine patient record, consent form,
contact email or patient-identifying details should be entered into a saved
notebook cell, output, Git or review file. Review original permitted literature
privately using the source links and verified source version. Create only
privacy-minimized paraphrases supported by that source. Do not add invented
symptoms, findings or conclusions. Remove identifying and unnecessarily
specific details, consider combinations and linkage to source, and exclude
a case when sufficient minimization is impossible. Even approved minimized
text remains private until an independently authorized release.

## Owner installation

The patch contains five additions only. It does not alter the prior
acquisition, extraction or application foundation code. No dependencies.

1. Confirm repository is clean and the F1D-3 verification commit exists
   (owner reported fdd07ae).
2. Verify archive SHA-256 against the delivery receipt; extract into the
   existing repository root without forcing overwrites.
3. Run Windows `npm.cmd run check`. Expect 153 tests, all OK (122 earlier
   tests plus 31 review/corpus tests).
4. Inspect and commit only after verification. In the existing private
   Kaggle notebook, reuse the earlier source and checkpoint inputs. Attach
   the F1E patch once, verify the source and run all tests offline. Do not
   repeat acquisition or F1D-3 live cells. Real review starts only after
   this is verified.

New code SHA-256:

| File | SHA-256 |
| --- | --- |
| pipelines/corpus/__init__.py | c41493a5f604cf5d3195fc11e31edc7b7b1284c2462fc73fe2c1e528c63767c0 |
| pipelines/corpus/eligibility.py | 3ed021e58d24e865cebe50bbf861b202320c3eb46e92c94317044c218ac2dea4 |
| tests/test_corpus_eligibility.py | 6fdcfa2c6f5a458a036d0bb4223606e2c09ecddb379599161715591e20951e49 |

## Workflow and API

The pilot loader takes three existing, independently verified archive paths:
the acquisition ledger, first extraction checkpoint, final extraction
checkpoint. It verifies their manifest members, hashes, run ID, ancestry,
source version, original article hashes, complete ordered cohort, timestamps,
paragraph locators and explicitly pending review statuses, using a separate
read-only restored acquisition copy. The two-batch input protocol is the
existing ten-article pilot. For future scaled acquisition, a separately
verified loader for larger cohorts may be needed; the draft/build logic
is not tied to a ten-article limit.

```python
from pipelines.corpus.eligibility import load_review_cohort

# Paths are the already available archives, not new downloads.
cohort = load_review_cohort(
    acquisition_archive,
    first_extraction_archive,
    final_extraction_archive,
    acquisition_sha256="c9d0bf9ff5e614e66f79f770c9176ab1e0f1217487d1f19ed6a5de2e6654a6c7",
    acquisition_parent_sha256="0bc9a9b23764028c7f7eda8f0a9e19b9ffebb3d1b2430a29f82ec8f11fdd5cc6",
    run_id="ade1dba6c7f54951ac60653e40dc9872",
    first_sha256="60e5f208eeeefce507c875ef06be5175c5fce1f135511f730343d2ab2f1f64e2",
    final_sha256="edc08784acf2d2e5cd696dd5b8a9ce72ce495ac57649725a2427a4037b124523",
)
```

The arguments above must refer to verified existing paths. The returned
cohort is metadata only; safe to inspect dispositions/locator counts. Five
structured candidates, one multi-case hold, one unstructured hold and three
non-English exclusions. Zero real approvals. Do not override held dispositions.

After individually confirming bibliographic facts and permitted reuse,
prepare only the operator-written minimized segments (one short passage
may refer to multiple consecutive source paragraph locators). V1 requires
a verified DOI, bibliographic title, authors, formatted citation, and any
supplied rights/attribution/disclaimer/previous-modification notices. An
empty list of notices is suitable only when there are none to retain.
Source IDs, license, hashes and paragraph locators come from the verified
metadata rather than from a generated citation. If required attribution
itself creates an unacceptable privacy risk, exclude the record.

```python
from pipelines.corpus.eligibility import make_draft, review_template

# Variables below must be supplied by the operator after source review.
# segments is a list of {"text": minimized paraphrase,
#                        "source_paths": [trusted paragraph locator, ...]}.
# attribution has title, authors (list), doi (bare DOI), citation, notices (list).
draft = make_draft(cohort, pmcid, attribution, segments)
review = review_template(draft)
```

This template always has decision PENDING, all eight checks false, no
reviewer/date/evidence. It is not an approval. The exact canonical draft must
be inspected including attributes, provenance, changes and all text.
An affirmative review is an operator attestation, not automated truth or a
signed identity. Do not use a script to fill all checks true for real cases.
If any check is unresolved, keep it PENDING; only submit approved subsets to
the builder. Use a pseudonymous reviewer ID; no personal email. Supply review
date (ISO YYYY-MM-DD), and verified HTTPS evidence page URLs for license,
publication consent and publication status. Review evidence links are not
fetched by this module. The exact draft SHA includes bibliographic metadata,
case and paragraph digests and every output passage. Changing any of them
requires a fresh review. Omitted source paragraphs are allowed for privacy
and must be considered in the completeness check.

After real review, the separate review record must have the same draft hash,
decision APPROVED_FOR_CORPUS, every check explicitly true, and all review
identity/date/evidence fields. This does not permit clinical recommendations
or public deployment. Approval records and evidence links stay private.
Keep them in a private checkpoint only after checking they contain no raw
clinical narrative; the export contains only review hashes/dates.

Finally:

```python
from pipelines.corpus.eligibility import export_private_corpus

# approved_drafts and corresponding_reviews must each be nonempty and exact.
# Keep the target private; never export raw narrative or a pending review.
receipt = export_private_corpus(
    target_path, [cohort], approved_drafts, corresponding_reviews
)
```

The verified ZIP contains manifest.json, payload/cases.jsonl and
payload/corpus.json. One case per PMCID; each case includes passages,
stable per-case passage IDs, source paragraph locators and hashes,
explicit changes, public bibliographic attribution and source hashes.
Corpus digest binds the canonical JSONL bytes. Review bindings contain
draft/review hashes and date only. Drafts and reviews must be one-to-one;
reject missing reviews, duplicate IDs/identical minimized case bodies,
provenance or digest mismatches and incomplete checks. Fail before writing
if any supplied item is invalid. Persist and independently verify the
ZIP and its SHA-256 before reuse. No automatic upload, publication, or
overwrite. A new private corpus version uses a new destination path.

The module requires normalized nonempty text, bounded passages, provenance
order, and rejects exact verbatim paragraph digests and some conspicuous
contact/record-number patterns. These checks cannot reliably identify
all names, dates, addresses, rare combinations, unsupported clinical
claims or re-identification risk. They are only accidental-copy guards.
There is no semantic deduplication yet. The JSONL is an initial offline
corpus input, not a passage-tokenizer, embedding index or deployment asset.

## Next acceptance step

Use existing inputs and source, run offline regression and load actual
verified metadata. Privately review a small subset of the five candidates
one at a time; document held/excluded decisions without clinical narrative.
Only if human review passes on the exact minimized payload, export a small
private corpus, verify its content digest and independent restore, and
assess whether the minimized text remains useful for retrieval. If no case
passes, stop and resolve the scope/rights issue rather than forcing approval.
The requested 100 reviewed cases remain open; five candidates are not five
approved cases. Do not treat an approval for corpus preparation as consent
to publicly publish the artifact.
