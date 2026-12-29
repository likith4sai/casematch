"""Development only. Frozen F3A lists in, private ID checkpoints and aggregate scores out."""
import argparse
import json
from time import perf_counter

from scripts.f3a import (PRIVATE, ROOT, DATA, FOLLOW_UP, K, development, fingerprint,
                         fuse, lead_pools, load, read, require, save, source_hash)
from scripts.f3b_model import PLAN, PLAN_PATH, MedCPT

OUTPUT = DATA / PLAN["version"]
BASE = ROOT / "evaluation/f3a-combined.json"


def inputs():
    require(source_hash(PLAN_PATH) == "939837dd519fda4f88bddc11bbaa54fe8dc2f25d13d216d5f18efe36e1dd9fdd"
            and source_hash(BASE) == "62b5a6eab6f8a8b86963a8c2a448ef5790b47fd3725f67fd56136e3439d4017f",
            "Changed plan or F3A comparison")
    queries = development()
    pools = lead_pools(queries, load(PRIVATE/"candidates.json"))
    methods = json.loads(BASE.read_bytes())["methods"]
    orders = []
    for i, (q, pool) in enumerate(zip(queries, pools, strict=True), 1):
        batch = load(PRIVATE/f"combined-{i:02}.json")
        row = batch["orders"]
        require(batch["qid"] == q and batch["protocol"] == FOLLOW_UP
                and set(row) == set(methods) and row["candidate_rrf"] == pool
                and all(len(r) == len(set(r)) == K and set(r) == set(pool) for r in row.values()),
                "Changed shortlist")
        orders.append(row)
    for name, stats in methods.items():
        require(fingerprint([r[name] for r in orders]) == stats["order_sha256"], "F3A order drift")
    return queries, orders


def checkpoint(i):
    return OUTPUT/f"pool-{i:02}.json"


def checked(i, q, pool):
    row = load(checkpoint(i))
    require(row["plan"] == source_hash(PLAN_PATH) and row["qid"] == q and row["pool"] == pool
            and sorted(row["order"]) == list(range(K)), "Unexpected checkpoint")
    return row


def infer():
    import resource
    queries, orders = inputs()
    needed = {d for row in orders for d in row["candidate_rrf"]}
    docs = {r["id"]:r["text"] for r in read("corpus.jsonl") if r["id"] in needed}
    model = None
    for i, ((q, query), row) in enumerate(zip(queries.items(), orders), 1):
        pool = row["candidate_rrf"]
        if not checkpoint(i).exists():
            if model is None:
                start = perf_counter()
                model = MedCPT()
                startup = perf_counter()-start
                model.rank("hearing loss", ["Abdominal pain.", "Sudden hearing loss."])
            order, audit = model.rank(query, [docs[d] for d in pool])
            save(checkpoint(i), {"qid":q, "pool":pool, "plan":source_hash(PLAN_PATH),
                                 "order":order, "timing":audit, "startup":startup,
                                 "rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss})
            print("Completed pool", i, "seconds", audit["seconds"], flush=True)
        checked(i, q, pool)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    infer()
