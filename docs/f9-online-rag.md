# F9 — Optional online RAG

## Scope and provider feasibility

30 December 2026. The F8 production deployment remains functional; this release candidate adds hosted LLM evidence selection only to the existing fictional case comparison. Live Europe PMC results remain bibliographic metadata, not public full-text RAG. Local Qwen, all private modes and the frozen F5 benchmark are unchanged.

| Provider | Feasibility | Decision |
|---|---|---|
| Cloudflare Workers AI | Official [Free allocation](https://developers.cloudflare.com/workers-ai/platform/pricing/) 10,000 neurons/day; errors include 429/3036 upon exhaustion. Use the current [Granite 4.0 H Micro](https://developers.cloudflare.com/workers-ai/models/granite-4.0-h-micro/) model. | Selected subject to verified Workers Free account and real API smoke. |
| Vercel AI Gateway | [Free credits](https://vercel.com/docs/ai-gateway/pricing) $5/month for eligible models, but [valid payment method required](https://vercel.com/docs/ai-gateway/getting-started). | Not selected; avoid payment dependency. |
| Groq / Gemini | Potential free plans with account-specific limits, separate credentials and policies. | Not tested or integrated; no claim of access. |

The Granite model's listed rates are $0.017 per million input tokens and $0.112 per million output tokens (pricing units apply to Workers AI usage; no paid services requested). Use Workers Free only, with no upgrade, prepaid credits or paid gateway. The quota is shared across the account, not reserved for CaseMatch.

## Actual hosted-model feasibility (not production API validation)

Cloudflare's official unauthenticated [AI Playground model mode](https://playground.ai.cloudflare.com/models?model=%40cf%2Fibm-granite%2Fgranite-4.0-h-micro) was used for two real text-generation requests on one F7 authored acute-fever example. Retrieved labels were limited to A, representing exact fever/productive-cough source text.

| Prompt | Observed model response | Contract interpretation |
|---|---|---|
| Existing local-Qwen instruction containing static A,C example, plus one eligible record | `A,C` | Invalid; C was not retrieved. Shared validator would abstain. |
| Revised hosted instruction explicitly listing allowed outputs A and NONE, with same fictional data | `A` | Valid label; canonical passage FIC-002-E1 supports fever and productive cough. |

The second test motivated the hosted-specific prompt with exact allowed outputs; it is a single development smoke, not a benchmark or generalization finding. The playground combined messages in one chat input. Authenticated REST transport from the actual Vercel function and account-specific quota are not verified until the owner configures credentials. No inference count or latency comparison with Qwen is claimed.

## Regression and release package validation

Clean snapshot of the F8 release with the F9 candidate files, using the implementation-host Python environment and fresh npm lockfile install:

- 153 historical discovery/acquisition regressions passed.
- 137 application regressions passed, including 12 new hosted-selector/transport tests. The tests use controlled doubles for authenticated transport and do not claim actual API access.
- TypeScript/Vite production build succeeded; 32 compiled modules.
- Allowlisted public package export succeeded (28 files); browser license notice preserved. With no weights or credentials, isolated API reported BM25 fallback, five fictional cases, hosted generation unavailable, and explicit rule fallback for a consented hosted comparison. Private-import and live-evidence routes returned 404.
- No frozen F5 rerun, new dependency, model download, private data export or change to local Qwen.

## Enable hosted RAG (maintainer, no paid setup)

1. Open [Cloudflare Workers AI](https://dash.cloudflare.com/?to=/:account/ai/workers-ai). Confirm the account uses **Workers Free**, not Paid; do not enable billing or purchase credits.
2. Under **Use REST API**, create the prefilled scoped Workers AI token (Workers AI Read + Edit), and copy the account ID. Follow the [official setup](https://developers.cloudflare.com/workers-ai/get-started/rest-api/).
3. In the existing [CaseMatch Vercel project settings](https://vercel.com/likithsais-projects/casematch-research-demo/settings/environment-variables), add `CASEMATCH_CF_ACCOUNT_ID` and `CASEMATCH_CF_AI_TOKEN`. Mark them Secret/Sensitive where available; scope to Production and Preview for controlled deployment validation. Never enter a real token in chat, source control or a frontend variable.
4. Rebuild and export with the existing F7 allowlisted export process. First deploy a preview, verify `/api/status` reports configured (not proof of working inference), then select Acute fever, search with hybrid retrieval, and click **Compare with hosted AI**. Verify actual response `selector: hosted`, `hosted_state: completed`, model label, grounded canonical citation, and no cache on the first call. Verify Unsupported example abstains without a provider call. A fallback alone does not establish actual deployed inference.
5. Only after actual authenticated success promote the preview or deploy the exact validated package to the existing production project, verifying production status and one real comparison. If access fails, leave the existing production deployment intact; never charge or switch providers automatically.

## Runtime policy

Only the public API imports the hosted adapter. The explicit consent flag is required before sending any text; only fixed hypothetical scenarios and canonical fictional passages pass the gate. The model gets no uploaded text, arbitrary query, published observations, metadata search results, credentials from the browser or tools. Cloudflare processes supplied fictional content under its [data usage policy](https://developers.cloudflare.com/workers-ai/platform/data-usage/); we do not promise legal/privacy compliance for real records.

The JSON contains exact allowed labels; the server returns canonical IDs, text and matched features only. Model NONE and invalid labels/prose abstain. Rule fallback is transparent when provider transport fails, account quota/rate limit is reached or configuration is absent. A 429 never causes automatic retries or upgrade. Successful canonical responses and explicit NONE outcomes are cached for one hour per warm instance, maximum fifteen fixed scenario/method keys. Error cooldown and a courtesy interval reduce repeated requests. These controls do not provide distributed rate limiting; monitoring account quotas is necessary.

Initial candidate activation was pending owner-provisioned Workers Free credentials and authenticated inference; see subsequent deployment validation below. No real patient data or public article-text claims.

## Authenticated preview follow-up

The owner confirmed Workers Free and provisioned both Vercel secrets. The initial preview built with hosted BGE ready, retrieved FIC-002 first for Acute fever, and returned the canonical FIC-002-E1 passage through the rule fallback. The first response was not a verified hosted inference. A subsequent diagnostic preview exposed the sanitized category `invalid_response`; no authorization failure or quota exhaustion was reported. This does not identify the precise provider envelope or prove successful model generation.

The adapter now uses the documented [Cloudflare Workers AI OpenAI-compatible Chat Completions endpoint](https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/) with the same fixed @cf Granite model and token, no SDK or paid gateway. The adapter requires a single completed assistant text response, rejects tool calls and truncated output, retains the canonical citation validator, and exposes only bounded diagnostic categories. Thirteen targeted hosted tests passed (mock transport), including the additional fallback-message test. A live preview smoke succeeded on the revised transport: Acute fever with hybrid retrieval displayed “Hosted Granite selection” and model IBM Granite 4.0 H Micro, with the canonical FIC-002-E1 passage, fever and productive cough. The unsupported example (abdominal distension and vomiting) abstained with no sufficient context-matched source observations and no citations. This is a bounded, authenticated functional smoke, not a general clinical benchmark. The revised commit's GitHub Actions CI passed.

## Production activation — 30 December 2026

The exact revised 28-file public release package (runtime source commit `cf85d87620e763041e2623515edd2b3bbdb7f9ae`) reached Vercel READY and was assigned to [the public portfolio demo](https://casematch-research-demo.vercel.app/). Verified in the public browser without login: Hosted BGE ready, hybrid retrieval ranked FIC-002 first, and **Compare with hosted AI** returned **Hosted Granite selection**, IBM Granite 4.0 H Micro, canonical `FIC-002-E1` with supported fever and productive cough. No rule fallback or cache label was displayed for that comparison. The preview's unsupported example abstained. The earlier live fallback was observed, and quota-specific behavior remains verified via controlled tests, not deliberate exhaustion of the account allowance.

Production deployment: `dpl_8PXtaRW2mem56miuEhvF5Upj3kS9`. This establishes live end-to-end inference for a supplied fictional example only. The live literature search remains metadata-only, private imported data remains local, and free-tier availability depends on the provider quotas and owner maintaining Workers Free. No paid plan was added.
