# F2 — Local clinical feature extraction

Start CaseMatch as usual. In **Offline cases** use a fictional description, confirm the input, then click **Review extracted features locally**. Expand a mention to inspect its exact source words, location and any detected cue. Editing the query, clearing consent or switching to live literature discards the displayed preview and aborts outstanding preview requests.

Example fictional input:

> Sudden left-sided hearing loss for two days. No vertigo. History of migraine. MRI planned.

Expected entries include hearing loss with onset, side and duration, negated vertigo, historical migraine and planned MRI. Use the regular search action separately.

## Contract and limitations

POST /api/features accepts the existing search JSON with query and fictional_only=true. Local loopback only, same origin browser checks, strict schema, 400-character and 8192-byte limits, no-store responses, no database, logs of query text, external requests or model use in extraction. The existing optional search method is accepted but unused. The endpoint returns mentions in text order. Offsets count Unicode code points after trimming the input, zero based with an exclusive end. The UI shows human-readable one-based positions. The result includes only recognized spans and labels. Use fictional descriptions only.

- The small English vocabulary covers symptoms, findings, named conditions and selected tests. Longest nonoverlapping matches win. Repeated mentions remain separate. Unsupported concepts and missing modifiers are omitted. Omission does not imply absence.
- States include reported, negated, uncertain, historical, history denied and other person. Context precedence reduces simultaneous attributes to a dominant state. A cue is shown when identified. Coverage of nested clauses, multiple subjects, ambiguous abbreviations and coexisting modifiers is incomplete.
- Onset, laterality and short durations attach to nearby mentions. Duration has the original text plus integer value and singular unit where supported. Durations written as ranges, decimals, calendar dates or shared across a list are unreliable. The onset slot includes course words such as progressive.
- Test labels distinguish a mention, planned/pending, performed and explicitly not performed. They do not infer a clinical conclusion from test names or interpret numeric values. The preview makes no changes to search, display limits, retrieval weights, evidence screening, citations or the language model.

## Measured results

Python 3.12.16 on Linux. [Raw aggregate results and errors](../evaluation/f2-results.json). Each challenge line was labeled separately from the retrieval fixtures. The authored challenge was frozen before implementation, but the developer saw its examples. It is a development check with narrow vocabulary, not blind clinical validation. No F1 benchmark queries, held-out rankings, private reports or live APIs were used.

| Assertion on supplied target spans | Original context | F2 rules | medspaCy 1.3.1 |
|---|---:|---:|---:|
| Authored five classes, 44 snippets, 68 non-test targets | 62/68 | 66/68 | 48/68 |
| External binary negation, 3 snippets, 11 medical targets | 3/11 | 8/11 | 10/11 |

Gold character boundaries are supplied to each assertion component. The original and F2 rules use their respective clause boundaries. medspaCy uses spaCy 3.8.21 blank English, sentence segmentation and default medspacy_context. Priority for its flags is family, history, uncertain/hypothetical, negated, then present. For five-way comparison negative history counts as historical. On the external binary task, explicit denial of history counts as negated for F2, medspaCy uses is_negated, and the original historical label loses polarity. Only named medical targets with active labels from negspacy build_med_docs are included. The external cases are software examples with correlated targets and different conventions, not independently reviewed patient data. negspacy itself was not run.

| End-to-end F2 task on authored examples | Correct / predicted / labeled |
|---|---:|
| Exact span and canonical term | 85 / 85 / 85 |
| Exact span, term and state | 83 / 85 / 85 |
| Investigation and status | 17 / 17 / 17 |
| Attached onset text | 7 / 7 / 7 |
| Attached duration text | 11 / 11 / 11 |
| Attached side text | 6 / 6 / 6 |

Modifier scoring requires an exact target span, concept and modifier wording. It does not grade modifier position or numeric conversion. Unit tests separately exercise offsets, units, cue scope, longest matches, repeated mentions, planned tests, loopback, consent and request isolation. The authored errors were nausea in a coordinated duration-history phrase and fever following an uncertain condition. External disagreements included unlikely and a statement denying a causal relationship. F2 should remain an inspectable suggestion. Extending these scores to retrieval accuracy or clinical reliability would be unjustified.

## Optional reproduction

From the project root, run `.venv\\Scripts\\python.exe scripts/evaluate_features.py` for the built-in comparison. For the optional third-party column only, install medspacy==1.3.1 and spacy==3.8.21 in a separate Python 3.12 environment, then run that interpreter with `scripts/evaluate_features.py --medspacy`. Do not change app dependencies. External test source and MIT attribution are in THIRD_PARTY_NOTICES.md.

72 API tests passed, including seven new acceptance tests. The TypeScript/Vite production build passed. The environment's Chromium executable was missing, so interactive browser layout and Windows acceptance remain unverified.
