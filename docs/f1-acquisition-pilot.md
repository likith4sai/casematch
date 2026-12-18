# F1A — Live acquisition micro-pilot

This is an additive source update to the local CaseMatch project. It does not
replace existing files or the user's feasibility record.

1. Extract the update into the repository root. Run npm.cmd run check (Windows)
   before using network access. All fixture tests are synthetic.
2. Make a private Kaggle Python notebook with CPU, enable Internet if available,
   attach this exact code ZIP via a private input. No paid service.
3. Run the local/mocked tests from the input code root; then import
   pipelines.acquisition.f1_pilot and call run_pilot with limit=20 and a private
   developer contact email (getpass). Use a new output directory under
   /kaggle/working. No API key required for this deliberately small rate.
4. Review counts and rejection reasons. Each fifth record and final/failed
   record gets a ZIP containing payload/search.json, records.jsonl, summary.json,
   review.csv and manifest.json; checksums are verified after writing.
5. Download final or partial checkpoint, save the notebook version with output
   files, check persistence, then stop the session. Do not publish artifacts.
   Intermediate checkpoints are only local until explicitly persisted.
6. Return the final ZIP and output log. A candidate is not a human-approved case.
   If no candidates, invalid query translation, network failure, or unusual JATS,
   diagnose before scaling. The prototype stops on a fetch error and has no
   automatic resume; the full pipeline will include verified resume semantics.

F1 remains unpassed until at least 100 individually reviewed, eligible,
deduplicated case reports are identified. Review article license statement and
scope, attribution details, links, any retraction/concern/correction and
privacy/third-party exclusions, actual single case structure, and record
approval/exclusion reasoning. No clinical narrative is stored in this pilot.

No raw XML is saved here: raw response hashes identify what was inspected, but
a hash by itself cannot reproduce an article snapshot. For release ingestion
we will retain only permitted, reviewed source material in versioned private
artifacts, and record re-fetch/hash differences. Case parsing and generation
are not validated by a metadata acquisition success.
