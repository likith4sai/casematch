"""Explain query features using only the supplied, server-owned case passages."""
from collections import defaultdict
from .features import extract

POLAR = {"present", "absent"}


def features_by_name(text):
    groups = defaultdict(list)
    for f in extract(text):
        # Only bounded modifiers from F2. Do not return arbitrary surrounding text.
        item = {"state": f["state"]}
        for key in ("side", "onset", "duration"):
            if key in f:
                item[key] = " ".join(f[key]["text"].lower().split())
        if item not in groups[f["concept"]]:
            groups[f["concept"]].append(item)
    return dict(groups)


def side(item):
    value = item.get("side", "")
    return next((s for s in ("left", "right", "bilateral") if value.startswith(s)), None)


def classify(requested, observed):
    if not observed:
        return "unmentioned"
    query_states = {r["state"] for r in requested}
    states = {r["state"] for r in observed}
    if len(query_states) != 1 or len(states) != 1:
        return "mixed"
    if not (query_states | states) <= POLAR:
        return "context"
    a, b = ({side(x) for x in rows} - {None} for rows in (requested, observed))
    if len(a) > 1 or len(b) > 1:
        return "mixed"
    if a and b and a != b:
        return "different_side"
    if query_states != states:
        return "opposite"
    return "both_absent" if states == {"absent"} else "shared"


def align(wanted, evidence):
    """One row per recognised query concept. Keep each source mention with its own ID."""
    observed = defaultdict(list)
    for p in evidence:
        for name, mentions in features_by_name(p.text).items():
            if name in wanted:
                observed[name].extend(dict(item, evidence_id=p.id) for item in mentions)
    return [{"concept":name, "requested":items, "observed":observed[name],
             "relation":classify(items, observed[name])} for name,items in wanted.items()]


def support(rows):
    """Only support an exact assertion in its own passage. Never pool across reports."""
    matched = defaultdict(list)
    for row in rows:
        relation = row["relation"]
        if relation in {"opposite","different_side"}:
            return {}
        # Mixed source wording with a known opposite assertion is not reliable
        # support, even when another finding in the report agrees.
        if relation == "mixed":
            requested = {item["state"] for item in row["requested"]}
            observed = {item["state"] for item in row["observed"]}
            if len(requested)==1 and requested <= POLAR and (POLAR-requested) & observed:
                return {}
        if relation in {"shared", "both_absent"}:
            name = ("no " if relation=="both_absent" else "") + row["concept"]
            for item in row["observed"]:
                labels = matched[item["evidence_id"]]
                if name not in labels:
                    labels.append(name)
    return dict(matched)
