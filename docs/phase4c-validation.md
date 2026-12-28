# Phase 4C — Local research workspace refinement

## Implemented
- Compact typography, neutral surfaces and simple navigation; removed phase badges, decorative icons in empty states and large hero padding. Kept existing brand. No UI framework, external fonts or images.
- Live search results and screening in one workspace. Explicit selection, visible two-report limit, title-based selected list, remove controls, sticky review action and keyboard-focus target. Distinguish metadata, screened material, held reports, AI-selected citations and unselected screened observations. Preserve source attribution and links. A new search/edit invalidates stale selections; a 409 expires the selection and requires fresh remote consent.
- Offline search and evidence remain available; query edits and ranking changes discard stale results; comparison inputs are locked during generation.
- Responsive layout, focus-visible rules, skip navigation, status announcements and no decorative animation.
- Same-origin browser API guard, CSP, X-Frame-Options, Permissions-Policy, no-referrer, nosniff, no-store HTML/API, and no forwarded-address trust in launcher. Original local-only, input, licensing and inference gates retained.

## Executed checks
- Python unittest application suite: 61 passed (57 existing and four new release-protection tests), no model or remote calls needed.
- TypeScript type check and Vite 7.3.8 production build: passed.
- Installed Uvicorn CLI confirmed --no-proxy-headers; server started successfully on test loopback port.
- Browser smoke attempt blocked before navigation: Chromium executable is missing in this execution environment (wrapper points at nonexistent binary). No rendered desktop/mobile or end-to-end browser validation is claimed. Windows owner acceptance pending.
- No dependency, corpus, model, ranking or license/consent-rule changes; no repeat inference, benchmark or live source requests.

## One owner acceptance flow
Start the existing launcher with --literature --semantic --rag --live. Switch to Live literature, choose Hearing loss, confirm both search checkboxes, search; select a returned report with PMC and DOI (PMID 36536304 if still returned), click Review selection, confirm private evidence screening and Screen & compare evidence. Verify the selected title and the source disposition/citation or a truthful hold. The review button should take focus to the screening panel. Existing offline mode remains available. Provider availability and eligibility may change; a hold is not a failed transport test.

The prior Windows Phase 4B3 output provided by owner showed one screened report (36536304), a held report (40291325, publication consent not confirmed), and the local Qwen-selected vertigo observation. This supports the already implemented comparison workflow, not independent clinical correctness.

Public release is not authorized. Private preview automation does not establish consent/privacy, clinical validity or reuse rights for public deployment. No real patient details; no public exposure via tunnel or reverse proxy.
