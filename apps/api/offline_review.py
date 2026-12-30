"""Offline F2 polarity review. Retain only passage IDs and canonical concept states."""
from collections import defaultdict
from .features import extract


def mentions(passages):
    index = defaultdict(lambda: defaultdict(list))
    for key, text in passages:
        for feature in extract(text):
            if feature["kind"] != "finding":
                continue
            ids = index[feature["concept"]][feature["state"]]
            if key not in ids:
                ids.append(key)
    return {name: dict(states) for name, states in index.items()}


def requests(text):
    return {name: next(iter(states)) for name, states in mentions([(None, text)]).items()
            if len(states) == 1 and set(states) <= {"present", "absent"}}


def assess(wanted, case):
    agrees, conflicts = set(), []
    for name, state in wanted.items():
        found = case.get(name, {})
        opposite = "absent" if state == "present" else "present"
        if opposite in found:
            conflicts.append({"concept": name, "requested": state, "observed": opposite,
                              "evidence_ids": found[opposite]})
        elif set(found) == {state}:
            agrees.add(name)
    return agrees, conflicts


class OfflineReview:
    def __init__(self, corpus):
        self.index = [mentions((p.id, p.text) for p in c.evidence) for c in corpus.cases]

    def apply(self, text, ranked, method):
        wanted = requests(text)
        if not wanted:
            return ranked, {}
        assessments = {i: assess(wanted, self.index[i]) for i, _ in ranked}
        alerts = {i: conflicts for i, (_, conflicts) in assessments.items() if conflicts}
        if not alerts or method != "hybrid":
            return ranked, alerts
        # Only move a compatible result ahead of an explicit conflict. An
        # unrelated or silent report cannot win merely by omitting a symptom.
        order = list(ranked)
        for i in alerts:
            agreed, conflicts = assessments[i]
            disputed = {row["concept"] for row in conflicts}
            position = next(j for j, (k, _) in enumerate(order) if k == i)
            for j, (k, _) in enumerate(order):
                matches, differences = assessments[k]
                if not differences and agreed <= matches and disputed & matches:
                    if j > position:
                        order.insert(position, order.pop(j))
                    break
        return order, alerts
