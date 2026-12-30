# 0025 — Final release and maintainability

Status: accepted for the portfolio release; not clinical deployment approval.

**Decision:** keep the F7 isolated public entrypoint and F6B private mode, without new models, changes to frozen evaluation data, persistent storage or expanded public access. Current README and architecture describe the three actual workflows and both positive and negative benchmark results. Keep detailed historical local commands separately. Pin the existing NumPy version in the test environment and exercise both regression suites, the frontend build and the public export in CI. Preserve the browser runtime's full MIT notice in the production bundle and verify it before exporting.

**Why:** the old CI only covered legacy acquisition tests. The prior documentation still described pre-release plans. The browser bundle redistributed MIT-licensed runtime code with abbreviated license markers. The changes address those issues while leaving retrieval, evidence selection, source eligibility and application access boundaries intact.

**References:** [GitHub Actions Python tests](https://docs.github.com/en/actions/how-tos/writing-workflows/building-and-testing/building-and-testing-python), [React license](https://github.com/facebook/react/blob/main/LICENSE), [BGE model card](https://huggingface.co/BAAI/bge-small-en-v1.5), [F5 benchmark](../f5-results.md), [F7 public deployment](../f7-deployment.md). The release validation records actual checks and any remaining limitations.
