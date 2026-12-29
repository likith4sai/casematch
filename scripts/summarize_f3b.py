"""Report development-only rankings, paired differences and Linux CPU costs."""
from importlib.metadata import version
import json
import math
import platform
from scripts.evaluate_f3b import BASE, PLAN_PATH, PLAN, checked, inputs
from scripts.f3a import K, fingerprint, fuse, read, require, source_hash
from scripts.summarize_f3a import scored, macro, paired, judgments, validate


def summarize():
    queries, baseline = inputs()
    valid = {r["id"] for r in read("corpus.jsonl")}
    times, orders = [], []
    for i, (q, row) in enumerate(zip(queries, baseline), 1):
        pool = row["candidate_rrf"]
        record = checked(i, q, pool)
        times.append(record)
        med = record["order"]
        bge = [pool.index(d) for d in row["bge_mean2"]]
        variants = (med, fuse(range(K), med), fuse(bge, med))
        extra = {m: [pool[j] for j in order] for m, order in zip(PLAN["methods"], variants, strict=True)}
        for order in extra.values():
            validate(order, q, valid, K)
            require(set(order) == set(pool), "Changed candidate membership")
        orders.append({**row, **extra})
    labels = judgments(list(queries), valid)
    rows = {m: [scored(r[m], p) for r, p in zip(orders, labels)] for m in orders[0]}
    scores = {m: macro(rs) for m, rs in rows.items()}
    for m, old in json.loads(BASE.read_bytes())["methods"].items():
        require(all(old[k] == v for k, v in scores[m].items()), "Changed baseline")
    latencies = sorted(r["timing"]["seconds"] for r in times)
    p95 = latencies[math.ceil(.95*len(latencies))-1]
    audit = {"seconds": round(sum(latencies), 4), "p50_s": latencies[len(times)//2], "p95_s": p95,
             "startup_s": round(times[0]["startup"], 4), "max_process_rss_kib": max(r["rss_kib"] for r in times),
             **{key: round(sum(r["timing"][key] for r in times),5)
                for key in ("forward", "long_docs", "long_query", "later")}}
    eligible = []
    for m in PLAN["methods"]:
        s = scores[m]
        if (all(s[k] > scores["bge_mean2"][k] for k in ("ndcg10","mrr10"))
                and s["recall10"] >= scores["candidate_plus_head"]["recall10"] and p95 <= 2.0):
            eligible.append(m)
        s["vs_bge_mean2"] = {k: paired(rows[m], rows["bge_mean2"], k)
                             for k in ("mrr10", "recall10", "ndcg10")}
        s["order_sha256"] = fingerprint([r[m] for r in orders])
    return {"partition":"development", "plan_sha256":source_hash(PLAN_PATH),
            "f3a_sha256":source_hash(BASE), "queries":len(queries), "pairs":len(queries)*K,
            "metrics":scores, "timing":audit, "qualified":eligible,
            "versions":{"python":platform.python_version(), **{p:version(p) for p in
                        ("numpy","onnxruntime","tokenizers")}}}


if __name__ == "__main__":
    print(json.dumps(summarize(), indent=2))
