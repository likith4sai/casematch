"""Recompute development metrics from saved rankings without more model calls."""
import argparse
import json
import math
from pathlib import Path
from scripts.evaluate_f1 import (LOCK, POOL, digest, judgments, macro, metrics,
                                 other_reports, read, require, HASHES, DATA)


def summarize(path):
    run = json.loads(path.read_text(encoding="utf-8"))
    require(run["split_sha256"] == digest(LOCK), "Wrong split manifest")
    require(run["partition"] == "development", "Development only")
    audit = json.loads(LOCK.read_text(encoding="utf-8"))
    for name in ("query.jsonl", "qrels.jsonl"):
        require(digest(DATA/name) == HASHES[name], "Changed inputs")
    queries = {x["id"]:x for x in read("query.jsonl")}
    labels = judgments(queries, {d for x in queries.values() for d in x["doc_id"]}, read("qrels.jsonl"))
    expected = [q for q in audit["split"]["development"] if q not in audit["no_other_positive"]]
    rows = run["rows"]
    require([r["id"] for r in rows] == expected, "Wrong query selection")
    stats = run["other_article"]
    methods = set(stats["methods"])
    require(methods == {"bm25", "bge_on_bm25", "rrf_on_bm25"}, "Missing method")
    deltas = {m:[] for m in methods if m != "bm25"}
    ceilings = []
    for row in rows:
        q = row["id"]
        positives = set(other_reports(q, labels[q]))
        pool = row["methods"]["bm25"]["order"]
        require(pool == other_reports(q, pool) and len(set(pool)) == POOL, "Pool mismatch")
        require(len(positives) == row["positive_count"] and
                len(positives.intersection(pool)) == row["pool_hits"], "Label counts differ")
        ceilings.append(metrics(sorted(pool, key=lambda d:d not in positives), positives))
        for m in methods:
            item = row["methods"][m]
            require(set(item["order"]) == set(pool), "Method saw different candidates")
            require(item["metrics"] == metrics(item["order"], positives), "Metric mismatch")
            if m in deltas:
                deltas[m].append(item["metrics"]["ndcg10"] - row["methods"]["bm25"]["metrics"]["ndcg10"])
    for m in methods:
        require(macro([r["methods"][m]["metrics"] for r in rows]) == stats["methods"][m],
                "Mean mismatch")
    require(stats["n"] == len(rows) and stats["pool"] == POOL and
            stats["queries_with_pool_hit"] == sum(r["pool_hits"] > 0 for r in rows) and
            stats["macro_pool_recall"] == macro(ceilings)["recall10"], "Pool statistics mismatch")
    summary = {k:v for k,v in run.items() if k != "rows"}
    summary["ideal_order_within_pool"] = macro(ceilings)
    summary["ndcg10_vs_bm25"] = {
        m: {"wins":sum(d > 0 for d in delta), "ties":delta.count(0),
            "losses":sum(d < 0 for d in delta), "mean_delta":round(math.fsum(delta)/len(rows),6)}
        for m,delta in sorted(deltas.items())}
    summary["limitations"] = "Development only. Binary known positives. BGE and RRF only rerank BM25 top 20. Ideal order uses labels for analysis only."
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.run), indent=2))
