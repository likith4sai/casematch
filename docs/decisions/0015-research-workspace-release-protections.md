# 0015 — Research workspace and local release protections

## Decision
Keep React, Vite, FastAPI, all retrieval logic and inference unchanged. Use a restrained, compact publication-oriented interface: neutral surfaces, existing green identity, text links, a two-column results/screening workspace and one-column narrow layout. No imagery, ornamental gradients, dependency or model changes. Live selection starts empty, supports at most two current reports, shows their titles, requires a new screening consent, and displays outcomes next to metadata. The sticky review control leads to the screening heading; expired snapshots require a new discovery request. Editing the query or ranking method invalidates stale result state.

Add a same-origin browser API guard (Origin and Fetch Metadata when supplied), restrictive CSP, frame denial, permissions policy and no-store HTML/API responses including controlled denials. Retain TrustedHost, strict request schema, existing provider and generation concurrency gates, privacy screening and loopback-only preview checks. Disable forwarded address interpretation in the intended launcher. Originless local clients remain supported; these are local browser protections, not authentication or a public API rate limiter.

## Precedents
- MDN CSP frame-ancestors: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/frame-ancestors
- MDN CSP connect-src: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/connect-src
- MDN CSP form-action: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/form-action
- Installed Uvicorn CLI exposes --no-proxy-headers; checked help. The launcher serves the production build, whose scripts and styles are local asset files.

## Consequences
The app must stay on loopback in private preview. Do not put it behind a publicly reachable reverse proxy: the proxy itself may have a loopback connection. No public release or licensing/consent approval implied. A public demo needs an explicitly safe corpus or reviewed source handling, deployment-specific host configuration, capacity controls, and a free-host feasibility check. Design and keyboard wiring are implementation choices until an actual browser acceptance run confirms them.
