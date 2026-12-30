# Provenance requirements

The repository includes authored fictional cases, authored evaluation examples, split metadata and aggregate benchmark results. No clinical narrative corpus, provider XML, external relevance lists or model weights are bundled. Choose original permitted PMC case reports, initially CC BY or CC0 with individual article license confirmation; reject unclear rights and identifiable or sensitive material. Automated downloads only through supported PMC APIs, honoring their limits. Source: https://pmc.ncbi.nlm.nih.gov/tools/openftlist/

Future per-article manifest: PMCID, PMID/DOI when available, title, authors, date/journal, source URL, retrieved UTC, license URI/text evidence, attribution, raw SHA-256, eligibility decision/reason, case IDs, parser/pipeline version, retraction check status. Maintain failure and exclusion records. Do not infer reuse rights from open access alone. Record transformations and preserve attribution; separately review model, embedding weights, and any external dataset license. Data, indices and checkpoints must not contain private patient records.

Judgments: use synthetic/paraphrased queries and article-group disjoint development/test where practical, avoid trivial near-duplicates, document incomplete relevance labels. Never tune on final test data.
