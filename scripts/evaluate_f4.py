"""Synthetic passage support and abstention. No retrieval benchmark or API requests."""
import json
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace as N

from apps.api.context import query_context
from apps.api.local_llm import LocalLLM
from apps.api.rag import coverage_selection, candidates, comparison, prompt_for
from scripts.evaluate_f1 import digest, require

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/"evaluation"


def greedy(options):
    """Take the observation adding the most uncovered terms. Break ties by option order."""
    labels = coverage_selection(options)
    return [] if labels == "NONE" else [(options[k][1].id, options[k][2]) for k in labels.split(",")]


def grade(selected, expected):
    claims = [(key, term) for key, terms in selected for term in terms]
    supported = [term for key, term in claims if term in expected.get(key, [])]
    return {"selected":len(selected), "eligible_selected":sum(k in expected for k,_ in selected),
            "claims":len(claims), "supported":len(supported), "covered":len(set(supported)),
            "available":len(set().union(*expected.values())), "answered":int(bool(expected and selected)),
            "correct_abstention":int(not expected and not selected)}


def run():
    src = DATA/"context_benchmark.json"
    annotations = DATA/"f4-support.json"
    scenarios = json.loads(src.read_bytes())["scenarios"]
    labels = json.loads(annotations.read_bytes())["expected"]
    model = LocalLLM()
    output = []
    for sample in scenarios:
        text = "; ".join(sample["groups"])
        profile = query_context(text, sample["groups"])
        # Each passage is a separate synthetic report. No gold grades in model inputs.
        cases = [N(id=p["id"], title="Synthetic observation", source=None,
                   evidence=[N(id=p["id"], text=p["text"], section="Observation", locator=None)])
                 for p in sample["passages"]]
        corpus = N(cases=cases, kind="fictional", release_id="f4-synthetic")
        ranked = [(i, 0.) for i in range(len(cases))]
        engine = N(search=lambda *a, **kw: (ranked, "fixed", None))
        options = candidates(text, ranked, corpus, profile)
        control = greedy(options)
        calls = []
        def checked_select(prompt, grammar):
            calls.append(prompt == prompt_for(text, options))
            return model.select(prompt, grammar)
        start = perf_counter()
        result = comparison(text, "fixed", engine, corpus, N(select=checked_select), profile)
        elapsed = perf_counter()-start
        require(calls == ([True] if options else []), "Option sets differ")
        require(result["state"] != "unavailable", "Model failure is not abstention")
        ai = [(c["evidence_id"],c["matched_terms"]) for c in result["citations"]]
        expected = labels[sample["id"]]
        require(set(expected)=={p["id"] for p in sample["passages"] if p["grade"]>0}, "Label mismatch")
        output.append({"id":sample["id"], "options":len(options), "called":bool(calls),
                       "qwen_path_seconds":round(elapsed,3), "state":result["state"],
                       "rules":grade(control, expected), "qwen":grade(ai, expected)})
    totals = {method:{k:sum(row[method][k] for row in output) for k in output[0][method]}
              for method in ("rules","qwen")}
    return {"challenge_sha256":digest(src), "annotations_sha256":digest(annotations),
            "model_spec_sha256":digest(ROOT/"apps/api/rag_model_spec.json"),
            "model_calls":sum(row["called"] for row in output),
            "totals":totals, "rows":output}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
