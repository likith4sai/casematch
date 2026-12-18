# CaseMatch engineering rules

- Objective: a maintainable, independently deployable flagship portfolio project at ₹0; not a race or a research novelty claim.
- Before any technical decision, check whether comparable implementations succeeded. Use a targeted web search of authoritative docs, current issues or real implementations proportional to risk. Record sources and reasoning for material decisions in ADRs; a documented precedent is not proof in this environment. If verification is unavailable, label the decision provisional.
- Prefer minimal useful components, understandable code, pinned versions, and reproducible experiments. No speculative dependencies, fabricated results, generic filler UI, or unnecessary abstractions.
- Research literature only; no diagnosis or treatment recommendation, no genuine patient records, no fabricated references. Do not persist submitted descriptions. Verify individual article reuse permissions; exclude uncertain/restricted records. Never expose secrets.
- Perform bulk data processing on hosted CPU and bulk ML workloads on hosted GPU; do not require local GPU training. Test small samples before expensive work. Persist versioned checkpoints off the ephemeral notebook VM after batches, verify hashes, and test recovery in a fresh session.
- Measure and compare BM25, dense and hybrid retrieval using held-out judgments. Do not tune against test data or treat unjudged results as proven irrelevant. Record failure cases as well as successes.
- Use canonical evidence with server-side ID validation; citation existence does not establish factual support. Test evidence grounding separately; abstain when unsupported.
- Do not deploy, provision paid features, or publish data/repositories without user authorization and free-plan verification. Search must work when generation is unavailable.
- Each milestone: review actual tests, document evidence and limitations, update the checklist, then commit. Do not claim implementation, measurement, or deployment before it happens.
