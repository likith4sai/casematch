"""Shared, development-only F3A experiment protocol. No application imports this."""
import hashlib
import json

from scripts.evaluate_f1 import DATA, ROOT, LOCK, HASHES, SPEC, digest, require, read, other_reports
from apps.api.retrieval import reciprocal_rank_fusion

PLAN_FILE = ROOT / "evaluation/f3a-plan.json"
PLAN = json.loads(PLAN_FILE.read_text(encoding="utf-8"))
BASE = ROOT / "evaluation/f1-development.json"
PRIVATE = DATA / "f3a-v1"
K = PLAN["pool"]
DEPTH = PLAN["depth"]
FOLLOW_UP = "CaseMatch F3A development follow-up v1"
LEAD = "rrf_bm25_lsa"
# In the follow-up the initial order is candidate RRF, in place of plain BM25.
FOLLOW_UP_NAMES = {"bm25": "candidate_rrf", "rrf_on_bm25": "candidate_plus_head",
                   "bge_mean2": "bge_mean2", "rrf_max": "candidate_plus_max"}


def source_hash(path):
    # Git on Windows can check out text with CRLF.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj).encode()).hexdigest()


def development():
    require(source_hash(PLAN_FILE) == "761fdfefd39f25461e4890100dc5d60ecd2676440cb70365fee78171c005bf1b",
            "Changed experiment plan")
    require(source_hash(LOCK) == PLAN["split_sha256"] and source_hash(BASE) == PLAN["baseline_sha256"],
            "Changed F1 split or baseline")
    baseline = json.loads(BASE.read_text(encoding="utf-8"))
    for file, key in ((SPEC, "model_spec"), (ROOT/"apps/api/retrieval.py", "retrieval"),
                      (ROOT/"apps/api/semantic.py", "semantic")):
        require(source_hash(file) == baseline[key + "_sha256"], "Changed F1 source")
    for name, expected in (("features", "cb7db559157c6f5c434b26776cc4eab4d0dc12bf7599eda2c0a7390c819ac0ef"),
                           ("context", "a0d67f51f61f5d7203109c298249a803b39d514122223ae939eaee1889e99ea5")):
        require(source_hash(ROOT/f"apps/api/{name}.py") == expected, "Changed F2 source")
    for name, checksum in HASHES.items():
        require(digest(DATA/name) == checksum, "Changed pinned input")
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    allowed = [q for q in lock["split"]["development"] if q not in lock["no_other_positive"]]
    require(len(allowed) == 21 and not set(allowed).intersection(lock["split"]["test"]), "Split error")
    # The pins above fix the JSONL field order. Skip other rows before decoding text.
    texts = {row["id"]: row["text"] for row in selected("query.jsonl", "id", allowed)}
    require(set(texts) == set(allowed), "Incomplete development input")
    return {q: texts[q] for q in allowed}


def selected(name, key, ids):
    prefixes = tuple('{"' + key + '": "' + q + '"' for q in ids)
    with (DATA/name).open(encoding="utf-8") as stream:
        for line in stream:
            if line.startswith(prefixes):
                yield json.loads(line)


def check_orders(orders, name):
    require(fingerprint(orders) == PLAN["f1_orders"][name], "F1 order differs: " + name)


def fuse(*orders):
    rankings = [[(i, 0) for i in order] for order in orders]
    return [i for i, _ in reciprocal_rank_fusion(*rankings, k=PLAN["rrf_k"])]


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, allow_nan=False, separators=(",", ":")).encode()
    with path.open("xb") as out:
        out.write(payload)
    with path.with_suffix(".sha256").open("x", encoding="ascii") as out:
        out.write(hashlib.sha256(payload).hexdigest() + "\n")
    require(load(path) == value, "Checkpoint verification failed")


def load(path):
    require(digest(path) == path.with_suffix(".sha256").read_text().strip(), "Checkpoint digest mismatch")
    return json.loads(path.read_bytes())


def lead_pools(queries, full):
    """Post-selection development study. Bind the exact lead ranking before inference."""
    base = json.loads((ROOT / "evaluation/f3a-development.json").read_bytes())
    require(base["protocol"] == PLAN["protocol"] and base["candidate_leads"][0] == LEAD
            and base["shortlist_leads"] == ["bge_mean2", "rrf_max"], "Unexpected lead selection")
    orders = [full["orders"][q][LEAD] for q in queries]
    require(fingerprint(orders) == base["methods"][LEAD]["order_sha256"], "Candidate order changed")
    return [o[:K] for o in orders]
