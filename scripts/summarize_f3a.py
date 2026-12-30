"""Validate private development rankings, then score them. Print aggregate data only."""
import argparse
import json

from scripts.evaluate_f1 import metrics, macro
from scripts.f3a import (BASE, PLAN, PLAN_FILE, PRIVATE, ROOT, K, DEPTH, check_orders,
                         development, fingerprint, load, other_reports, read, require,
                         selected, source_hash, lead_pools, FOLLOW_UP, FOLLOW_UP_NAMES)


def validate(order, q, valid, budget):
    require(len(order) == len(set(order)) == budget and set(order) <= valid
            and order == other_reports(q, order), "Wrong budget, invalid ID, duplicate or same article")


def scored(order, labels):
    hits = len(labels.intersection(order[:K]))
    row = {**metrics(order, labels), "recall20": hits/len(labels), "hit20": int(hits > 0)}
    if len(order) == DEPTH:
        row["recall100"] = len(labels.intersection(order)) / len(labels)
        row["hit100"] = int(bool(labels.intersection(order)))
    return row


def paired(rows, base, key):
    diffs = [r[key]-b[key] for r, b in zip(rows, base, strict=True)]
    return {"wins": sum(x>0 for x in diffs), "ties": diffs.count(0), "losses": sum(x<0 for x in diffs),
            "delta": round(sum(diffs)/len(diffs), 6)}


def judgments(queries, valid):
    positives = {q: set() for q in queries}
    for row in selected("qrels.jsonl", "q_id", queries):
        q, d = row["q_id"], row["p_id"]
        require(row["score"] == 1 and d in valid and d not in positives[q], "Invalid judgment")
        positives[q].add(d)
    labels = [set(other_reports(q, positives[q])) for q in queries]
    require(all(labels), "Unexpected missing labels")
    return labels


def summarize():
    queries = list(development())
    full = load(PRIVATE/"candidates.json")
    require(full["protocol"] == PLAN["protocol"] and list(full["orders"]) == queries, "Wrong run")
    valid = {row["id"] for row in read("corpus.jsonl")}
    require(len(valid) == full["audit"]["documents"] == 60406, "Wrong corpus")
    variants = list(dict.fromkeys(PLAN["candidates"] + PLAN["shortlist"]))
    ranks = {m: [] for m in variants}
    batches = []
    for number, q in enumerate(queries, 1):
        pool = full["orders"][q]
        batch = load(PRIVATE/f"bge-{number:02}.json")
        require(batch["protocol"] == PLAN["protocol"] and batch["qid"] == q, "Wrong BGE row")
        batches.append(batch)
        heads = batch["orders"]
        require(set(pool) == set(PLAN["candidates"]) and set(heads) == set(PLAN["shortlist"]),
                "Missing or unexpected method")
        require(heads["bm25"] == pool["bm25"][:K], "Changed shortlist")
        for method, order in heads.items():
            validate(order, q, valid, K)
            require(set(order) == set(heads["bm25"]), "Shortlist membership changed")
            if method != "bm25":
                ranks[method].append(order)
        for method, order in pool.items():
            validate(order, q, valid, DEPTH)
            ranks[method].append(order)
    for method in PLAN["f1_orders"]:
        check_orders([x[:K] for x in ranks[method]], method)

    # Only now project the qrels onto the frozen, eligible development subset.
    labels = judgments(queries, valid)
    scores = {m: [scored(o, p) for o, p in zip(orders, labels, strict=True)] for m, orders in ranks.items()}
    base = scores["bm25"]
    means = {m: macro(rows) for m, rows in scores.items()}
    frozen = json.loads(BASE.read_bytes())["other_article"]
    for method, expected in frozen["methods"].items():
        actual = means[method]
        require({k: actual[k] for k in expected} == expected
                and actual["recall20"] == frozen["macro_pool_recall"]
                and sum(t["hit20"] for t in scores[method]) == frozen["queries_with_pool_hit"],
                "F1 metric mismatch")
    summary = {}
    for m, rows in scores.items():
        result = {**means[m], "hits20": sum(r["hit20"] for r in rows),
                  "vs_bm25": {k: paired(rows, base, k) for k in ("recall20", "hit20", "ndcg10")},
                  "order_sha256": fingerprint(ranks[m])}
        if m in PLAN["candidates"]:
            result["hits100"] = sum(r["hit100"] for r in rows)
            result["changed_top20_orders"] = sum(o[:K] != b[:K] for o, b in zip(ranks[m], ranks["bm25"]))
            result["new_candidates20"] = sum(len(set(o[:K])-set(b[:K])) for o, b in zip(ranks[m], ranks["bm25"]))
            result["new_positive_pairs20"] = sum(len((p & set(o[:K])) - set(b[:K]))
                for p, o, b in zip(labels, ranks[m], ranks["bm25"]))
            result["lost_positive_pairs20"] = sum(len((p & set(b[:K])) - set(o[:K]))
                for p, o, b in zip(labels, ranks[m], ranks["bm25"]))
        else:
            result["changed_top10_vs_head"] = sum(o[:10]!=b[:10] for o, b in
                zip(ranks[m], ranks["rrf_on_bm25" if m.startswith("rrf_") else "bge_on_bm25"]))
            result["ndcg_vs_f1_rrf"] = paired(rows, scores["rrf_on_bm25"], "ndcg10")
        summary[m] = result
    bm = means["bm25"]
    f1rrf = means["rrf_on_bm25"]
    leads = [m for m in PLAN["candidates"] if means[m]["recall20"] > bm["recall20"]
             and means[m]["hit20"] > bm["hit20"] and means[m]["ndcg10"] >= bm["ndcg10"]]
    leads.sort(key=lambda m: (-means[m]["recall20"], -means[m]["ndcg10"]))
    rerankers = [m for m in PLAN["shortlist"] if means[m]["ndcg10"] > max(bm["ndcg10"], f1rrf["ndcg10"])
                 and all(means[m][k] >= max(bm[k], f1rrf[k]) for k in ("recall10", "mrr10"))]
    return {"protocol": PLAN["protocol"], "partition": "development", "n": len(queries),
            "positive_pairs": sum(map(len, labels)), "plan_sha256": source_hash(PLAN_FILE),
            "split_sha256": PLAN["split_sha256"], "baseline_sha256": PLAN["baseline_sha256"],
            "extraction_sha256": {n:source_hash(ROOT/f"apps/api/{n}.py") for n in ("context","features")},
            "candidate_audit": full["audit"],
            "bge_audit": {"occurrences": K*len(queries),
                          "distinct": len(set().union(*(r[:K] for r in ranks["bm25"]))),
                          **{k:round(sum(x[k] for x in batches), 4)
                             for k in ("long", "extra", "later_wins", "seconds")}},
            "methods": summary, "candidate_leads": leads, "shortlist_leads": rerankers,
            "limitations": "Known positives only. Development selection, no clinical or production validation."}


def combined():
    queries = list(development())
    full = load(PRIVATE/"candidates.json")
    pools = lead_pools(queries, full)
    valid = {row["id"] for row in read("corpus.jsonl")}
    rows = []
    control = []
    for number, (q, pool) in enumerate(zip(queries, pools), 1):
        batch = load(PRIVATE/f"combined-{number:02}.json")
        methods = batch["orders"]
        require(batch["protocol"] == FOLLOW_UP and batch["qid"] == q
                and set(methods) == set(FOLLOW_UP_NAMES.values())
                and methods["candidate_rrf"] == pool, "Follow-up mismatch")
        for order in methods.values():
            validate(order, q, valid, K)
            require(set(order) == set(pool), "Changed follow-up pool")
        rows.append(batch)
        control.append(load(PRIVATE/f"bge-{number:02}.json")["orders"]["rrf_on_bm25"])
    check_orders(control, "rrf_on_bm25")
    labels = judgments(queries, valid)
    frozen = [scored(o, p) for o, p in zip(control, labels)]
    summary = {}
    for name in FOLLOW_UP_NAMES.values():
        orders = [row["orders"][name] for row in rows]
        values = [scored(o, p) for o,p in zip(orders, labels)]
        summary[name] = {**macro(values), "order_sha256": fingerprint(orders),
                         "vs_f1_rrf": {k:paired(values, frozen, k) for k in ("recall20","ndcg10","mrr10","recall10")}}
    return {"protocol": FOLLOW_UP, "partition": "development", "n": len(queries),
            "split_sha256": PLAN["split_sha256"], "methods": summary,
            "audit": {k:round(sum(r[k] for r in rows), 4) for k in ("long","extra","later_wins","seconds")},
            "limitations": "Chosen on the same development queries after the initial comparison. No independent confirmation."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--combined", action="store_true", help="Score the separate development follow-up")
    print(json.dumps(combined() if parser.parse_args().combined else summarize(), indent=2))
