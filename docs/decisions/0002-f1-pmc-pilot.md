# ADR 0002 — Conservative PMC acquisition pilot

Status: pilot selected; live Kaggle API validation pending. 2026-12-18.

Decision: query PMC ESearch using title phrase, OA, license and exclusion filters;
fetch one candidate at a time with EFetch XML. Select at most 20 for the pilot,
one request start per 1.1 seconds, three attempts at most for specified transient
errors. Retry-After >60s stops instead of ignoring the server's instruction.
The small pilot does not need an API key; contact email is a private runtime
parameter, not a saved artifact. For larger jobs review NCBI registration,
batch retrieval and schedule guidance first.
 
Why: PMC supports official APIs, XML and license filters. These filters are
publisher-supplied and do not establish release rights. Direct article metadata
and subsequent independent review are required. Use strict article-level
CC BY 4.0 / CC0 1.0 canonical URLs only in the first trial. This may deliberately
reject legitimate variants or papers with text-only licenses. Do not infer
rights from a phrase or from a figure's permission. JATS sec-type and anchored
case headings are heuristics, not diagnoses, not clinical labels, and not proof
of single-patient content. No article narrative or raw XML is retained in this
pilot: only IDs, source URL, raw response SHA-256, structural indicators, exact
normalized qualifying license URI, query and disposition. Privacy/rights checks
and attribution still require original source review. Public release is not
authorized by this script.

Python stdlib XML parser: bounded response size, UTF-8, refuse entity declarations
and require Expat >=2.6.0; external entities aren't expanded by ElementTree.
Do not install additional libraries for this small pilot. Re-evaluate the parser
and pin dependencies for broader ingestion. The parser is deliberately conservative;
namespaced or unusual JATS may be rejected. Test with synthetic fixtures before
real API calls. No real network or article tests were run in the authoring workspace.

Sources checked:
- https://pmc.ncbi.nlm.nih.gov/tools/openftlist/
- https://pmc.ncbi.nlm.nih.gov/about/userguide/
- https://pmc.ncbi.nlm.nih.gov/tools/textmining
- https://www.ncbi.nlm.nih.gov/books/NBK25497/
- https://www.ncbi.nlm.nih.gov/books/NBK25499/
- https://jats.nlm.nih.gov/publishing/tag-library/1.4/attribute/sec-type.html
- https://docs.python.org/3.12/library/xml.html
- https://creativecommons.org/licenses/by/4.0/
- https://creativecommons.org/publicdomain/zero/1.0/

Validation: Python 3.12.16 / Expat 2.11.0 in authoring workspace: 24 new
synthetic/mocked tests and the 9 foundation tests passed together. Mocked 403
stops and preserves partial output; mocked 429 retries. No actual NCBI or
Kaggle request was made. Live validation remains necessary.
