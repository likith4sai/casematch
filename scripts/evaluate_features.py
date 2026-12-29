"""Independent of retrieval evaluation. Fixed synthetic labeled spans only."""
import argparse
from collections import Counter
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from apps.api import context as ctx
from apps.api.features import extract, classify, BOUNDARY

SOURCE = ROOT / "evaluation/f2-challenge.txt"
SHA = "8428bd99bd4de567b97c4b7fcd579f586749d7c0d14565ba34aa4899f494cab7"
TEST_STATES = {"mentioned", "performed", "planned", "not_performed"}
SLOTS = ("onset", "duration", "side")


def parse(line):
    rows, text, cursor = [], "", 0
    for m in re.finditer(r"\[([^\[\]]+)\]", line):
        text += line[cursor:m.start()]
        surface, name, state, *slots = m[1].split("|")
        row = {"concept": name or surface.lower(), "state": state,
               "span": {"start": len(text), "end":len(text)+len(surface), "text":surface}}
        row.update({key:{"text":value} for key,value in zip(SLOTS,slots) if value})
        rows.append(row)
        text += surface
        cursor = m.end()
    return text + line[cursor:], rows


def key(row):
    return row["span"]["start"], row["span"]["end"], row["concept"]


def state_at(text, row, classifier=ctx.assertion, boundary=ctx.BOUNDARY):
    start, end, _ = key(row)
    clause = ctx.normalize(text)
    left, right = 0, len(clause)
    for m in boundary.finditer(clause):
        if m.end() <= start:
            left = m.end()
        if m.start() >= end:
            right = m.start()
            break
    return classifier(clause[left:right],start-left,end-left)


def external():
    import medspacy  # registers the spaCy factory
    import spacy
    nlp = spacy.blank("en")
    sentences = nlp.add_pipe("sentencizer")
    component = nlp.add_pipe("medspacy_context")
    def states(text, rows, binary=False):
        doc = sentences(nlp.make_doc(text))
        doc.ents = [doc.char_span(*key(row)[:2], label="FINDING") for row in rows]
        doc = component(doc)
        if len(doc.ents) != len(rows):
            raise ValueError("Gold span alignment failed")
        if binary:
            return [e._.is_negated for e in doc.ents]
        return ["other" if e._.is_family else "historical" if e._.is_historical else
                "uncertain" if e._.is_uncertain or e._.is_hypothetical else
                "absent" if e._.is_negated else "present" for e in doc.ents]
    return states


def score(tp, predicted, expected):
    return {"correct":tp, "predicted":predicted, "expected":expected,
            "precision":round(tp/predicted,4) if predicted else 0,
            "recall":round(tp/expected,4) if expected else 0,
            "f1":round(2*tp/(predicted+expected),4) if predicted+expected else 0}


def external_negation(ext):
    # Match binary labels on provided targets only, irrespective of vocabulary.
    # Uncertain and historical alone are not explicit negations.
    raw = SOURCE.with_name("f2-external.txt").read_text(encoding="utf-8")
    errors = {"original":[], "f2":[]}
    if ext:
        errors["medspacy"] = []
    n = 0
    for line in raw.splitlines():
        if not line or line.startswith("#"):
            continue
        text, rows = parse(line)
        other = ext(text, rows, binary=True) if ext else None
        for i,row in enumerate(rows):
            n += 1
            predicted = {"original":state_at(text,row) == "absent",
                         "f2":state_at(text,row,classify,BOUNDARY) in ("absent","historical_absent")}
            if ext:
                predicted["medspacy"] = other[i]
            for name,value in predicted.items():
                if value != (row["state"] == "yes"):
                    errors[name].append(n)
    return {"input_sha256":hashlib.sha256(raw.encode()).hexdigest(),"targets":n,"error_indices":errors}


def evaluate(compare=False):
    raw = SOURCE.read_text(encoding="utf-8")
    if hashlib.sha256(raw.encode()).hexdigest() != SHA:
        raise ValueError("Challenge changed")
    lines = [line for line in raw.splitlines() if line and not line.startswith("#")]
    ext = external() if compare else None
    totals = {k:Counter() for k in ("mention","mention_state","test_status",*SLOTS)}
    errors = []
    predictions = {"original":[], "f2":[]}
    if ext:
        predictions["medspacy"] = []
    truth = []
    for i,line in enumerate(lines, 1):
        text, gold = parse(line)
        found = extract(text)
        def labels(rows, task):
            if task in SLOTS:
                return {(*key(r),r[task]["text"]) for r in rows if task in r}
            if task == "test_status":
                return {(*key(r),r["state"]) for r in rows if r["state"] in TEST_STATES}
            if task == "mention_state":
                return {(*key(r),r["state"]) for r in rows}
            return {key(r) for r in rows}
        for task in totals:
            a,b = labels(found, task), labels(gold, task)
            totals[task].update(correct=len(a & b),predicted=len(a),expected=len(b))
            if a != b:
                errors.append([i,task])
        # Assertion comparison uses gold boundaries for all three components.
        # Collapse the extra negative-history label for the shared five classes.
        rows = [r for r in gold if r["state"] not in TEST_STATES]
        if rows:
            def collapse(state):
                return "historical" if state == "historical_absent" else state
            truth.extend(collapse(r["state"]) for r in rows)
            predictions["original"].extend(state_at(text,r) for r in rows)
            predictions["f2"].extend(collapse(state_at(text,r,classify,BOUNDARY)) for r in rows)
            if ext:
                predictions["medspacy"].extend(ext(text,rows))
    out = {"challenge_sha256":SHA,"examples":len(lines),"assertion_counts":dict(Counter(truth)),
           "assertion_on_gold":{}, "extraction":{k:score(v["correct"],v["predicted"],v["expected"]) for k,v in totals.items()},
           "error_rows":errors}
    for method,pred in predictions.items():
        correct = Counter(t for t,p in zip(truth,pred,strict=True) if t==p)
        out["assertion_on_gold"][method] = {"correct":sum(correct.values()), "total":len(truth),
            "correct_by_class":dict(correct),
            "errors":[[j,t,p] for j,(t,p) in enumerate(zip(truth,pred),1) if t!=p]}
    out["external_binary_negation"] = external_negation(ext)
    if compare:
        out["comparison_versions"] = {p:version(p) for p in ("medspacy","spacy")}
    return out

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--medspacy", action="store_true")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.medspacy),indent=2))
