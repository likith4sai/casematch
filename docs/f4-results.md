# F4 · Explainable findings and source selection

## Using the comparison

1. Run the existing app and search offline using a fictional description. In **Compare findings**, pick a report. Each E-number opens the exact passage. **Not found** means the extractor found no mention in the available text.
2. **Show key passages** selects across eligible reports, independently of the report picker. **Select with Qwen** is available when the existing model is ready. Both selectors can withhold citations. A supported feature may describe only one part of a query.
3. Live evidence maps appear only for successfully screened excerpts after the usual explicit consent steps. A missing mention in these excerpts says nothing about the rest of the paper.

## What was measured

The [existing synthetic challenge](../evaluation/context_benchmark.json) has 12 scenarios with five passages each. Treat each passage as a separate report and hold the input order fixed. The [project-authored annotations](../evaluation/f4-support.json) specify which query features each acceptable passage can support. The evaluator checks the positive IDs against existing grades, verifies that Qwen receives the same options as the rules, and treats a model failure as an error.

| Measure | Coverage rules | Local Qwen |
| --- | ---: | ---: |
| Answerable scenarios with a selection | 10/10 | 10/10 |
| Unsupported scenarios withheld by shared gate | 2/2 | 2/2 |
| Selected passages with an acceptable ID | 10/10 | 19/19 |
| Feature links supported by their own passage | 19/19 | 28/28 |
| Distinct expected scenario-feature pairs covered | 19/20 | 19/20 |

Repeated mentions count toward link checks but only once per scenario for coverage. Both missed “target lesions” outside the recognised vocabulary. Two unsupported pools had no eligible options, so Qwen was never called on them. This measures the shared gate on negatives. It gives no evidence about the model's independent refusal ability.

The ten actual Qwen2.5-0.5B-Instruct Q4_0 calls ran through the local CPU comparison path. Median elapsed time for those paths was 2.23 seconds, ranging from 1.75 to 2.61 seconds on the evaluation worker. These timings include candidate processing and exclude real retrieval. They do not predict laptop latency. Rules need no model inference.

The [recorded output](../evaluation/f4-results.json) includes input digests and per-scenario measurements. With the existing local Qwen setup, optional reproduction from the repository root uses `python -m scripts.evaluate_f4` in the activated environment. No new model or data setup is needed to apply this patch. The reserved retrieval test split was not evaluated.

## Application checks

- The API suite passed all 100 tests, including passage identity, conflicting side, two explicit negatives, contextual mentions, withholding unsupported citations, model-free selection and simulated live consent holds. The TypeScript and Vite production build passed.
- With outbound connections blocked, actual local hybrid search on the 21-report preview returned PMC9762102 first for “Sudden left-sided hearing loss for two days. No vertigo. History of migraine. MRI planned.” The comparison showed shared hearing loss, opposite vertigo, missing migraine and planned versus performed MRI. Both paths withheld citations. For “Sudden one-sided hearing loss and vertigo”, rules selected E1 and Qwen selected E1 and E2.
- A local Chromium check with BM25 and generation disabled exercised passage focus, report switching, abstention and successful rule selection. The 390-pixel viewport had no horizontal overflow. Live providers were simulated in tests. No new provider or Windows run was performed.
- Automatic approval review rejected an initial startup attempt after a Microsoft telemetry connection attempt with unknown payload. The API now sets ONNX Runtime and Hugging Face telemetry opt-outs before importing model libraries. Subsequent hybrid inference used process-level outbound blocking in the test environment. This isolation is separate from the application configuration.

These are regression checks with authored labels, no independent clinical review. The approach can miss synonyms, scope, timing, mixed findings and evidence outside the available passages. The results measure selection on a small fixed pool. They cannot establish real-world accuracy, higher retrieval recall, or readiness for clinical use.
