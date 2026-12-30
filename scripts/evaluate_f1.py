"""Private research evaluation only. No downloads, API calls or clinical text export."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from apps.api.retrieval import BM25, reciprocal_rank_fusion
from apps.api.semantic import DenseIndex, SPEC
from scripts.evaluate_context import macro

DATA = ROOT / "data/f1"
REVISION = "812829522f7eaa407ef82b96717be85788a50f7e"
HASHES = {
    "query.jsonl": "50036592515e00d3e499e8a9cea9723edb2e9f927df6ae72ed42721defc1bc4d",
    "qrels.jsonl": "e99fdcfbef5a9d394e1b42f01e873a4375fba82eb300262244a19288d0dbd82d",
    "corpus.jsonl": "3a144a9e9d632bda656a29cae18e36a5a32379c2d93d8db218d19282550734cf",
}
POOL = 20
LOCK = ROOT / "evaluation/f1-split.json"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(name):
    with (DATA / name).open(encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def normalized(text):
    return " ".join(text.casefold().split())


def records(rows, pattern):
    result, seen = {}, set()
    for row in rows:
        key, text = row["id"], row["text"]
        require(re.fullmatch(pattern, key) and key not in result, "Invalid or duplicate ID")
        fingerprint = hashlib.sha256(normalized(text).encode()).digest()
        require(text.strip() and fingerprint not in seen, "Missing or duplicate normalized text")
        result[key] = row
        seen.add(fingerprint)
    return result


def parent(doc):
    return doc.split("_")[0]


def judgments(queries, docs, rows):
    positive = defaultdict(set)
    for item in rows:
        q, d = item["q_id"], item["p_id"]
        require(q in queries and d in docs and d not in positive[q], "Unknown or repeated pair")
        require(type(item["score"]) is int and item["score"] == 1, "Unexpected judgment")
        positive[q].add(d)
    for q, item in queries.items():
        require(positive[q] and sorted(positive[q]) == sorted(item["doc_id"]), "Label mismatch")
    return dict(positive)


def partition(queries, positive):
    # Keep transitive connections across source articles, positive articles and
    # exact normalized answer strings together. Never give these keys to a ranker.
    groups = []
    for q in sorted(queries):
        keys = {q[2:], *map(parent, positive[q]), "answer/" + normalized(queries[q]["answer"])}
        members = {q}
        separate = []
        for old_keys, old_members in groups:
            if keys & old_keys:
                keys |= old_keys
                members |= old_members
            else:
                separate.append((old_keys, old_members))
        groups = separate + [(keys, members)]
    def priority(group):
        return hashlib.sha256(("casematch-f1-v1/" + "|".join(sorted(group[1]))).encode()).digest()
    dev, test = [], []
    for _, members in sorted(groups, key=priority):
        (dev if len(dev) + len(members) <= 24 else test).extend(sorted(members))
    return {"groups": len(groups), "development": sorted(dev), "test": sorted(test)}


def other_reports(q, ids):
    return [d for d in ids if parent(d) != q[2:]]


def metrics(order, positive):
    require(positive and len(set(order)) == len(order), "Empty labels or duplicate results")
    hits = [i for i, d in enumerate(order[:10], 1) if d in positive]
    def dcg(ranks):
        return sum(1 / math.log2(r + 1) for r in ranks)
    return {"hit1": int(1 in hits), "mrr10": 1 / hits[0] if hits else 0,
            "recall10": len(hits) / len(positive),
            "ndcg10": dcg(hits) / dcg(range(1, min(10, len(positive)) + 1))}


def prepare():
    for name, expected in HASHES.items():
        require(digest(DATA / name) == expected, "Missing or changed pinned input: " + name)
    queries = records(read("query.jsonl"), r"q_PMC[0-9]+")
    docs = records(read("corpus.jsonl"), r"PMC[0-9]+_[0-9]+")
    positive = judgments(queries, docs, read("qrels.jsonl"))
    split = partition(queries, positive)
    parents = {parent(d) for d in docs}
    clean = {q: set(other_reports(q, labels)) for q, labels in positive.items()}
    audit = {"revision": REVISION, "sha256": HASHES, "corpus": len(docs),
             "queries": len(queries), "pairs": sum(map(len, positive.values())),
             "unique_positive_docs": len(set.union(*positive.values())),
             "query_articles_in_corpus": sum(q[2:] in parents for q in queries),
             "same_article_pairs": sum(len(positive[q] - clean[q]) for q in queries),
             "no_other_positive": sorted(q for q in queries if not clean[q]),
             "labels_per_query": dict(sorted(Counter(map(len, positive.values())).items())),
             "split": split}
    return queries, docs, positive, clean, audit


def evaluate(split, data, lexical_only):
    queries, docs, positive, clean, audit = data
    ids = list(docs)
    index = BM25([docs[d]["text"] for d in ids])
    dense = None if lexical_only else DenseIndex(["index initialization"])
    results, standard, paired = [], [], []
    for q in audit["split"][split]:
        text = queries[q]["text"]
        raw = [ids[i] for i, _ in index.rank(text)]
        standard.append(metrics(raw, positive[q]))
        if not clean[q]:
            continue  # No remaining reference, not a negative query.
        paired.append(standard[-1])
        pool = other_reports(q, raw)[:POOL]
        orders = {"bm25": pool}
        if dense is not None:
            require(len(pool) == POOL, "Unexpectedly short shortlist")
            ranked = dense.rank_documents(text, [docs[d]["text"] for d in pool])
            lexical = list(enumerate(pool))
            fused = reciprocal_rank_fusion(lexical, ranked)
            orders["bge_on_bm25"] = [pool[i] for i, _ in ranked]
            orders["rrf_on_bm25"] = [pool[i] for i, _ in fused]
        results.append({"id": q, "positive_count": len(clean[q]),
                        "pool_hits": len(set(pool) & clean[q]),
                        "methods": {name: {"order": order, "metrics": metrics(order, clean[q])}
                                    for name, order in orders.items()}})
        print("Scored", len(results), flush=True)
    return {"protocol": "CaseMatch F1 v1", "partition": split, "split_sha256": digest(LOCK),
            "model_spec_sha256": digest(SPEC) if dense else None,
            "retrieval_sha256": digest(ROOT / "apps/api/retrieval.py"),
            "semantic_sha256": digest(ROOT / "apps/api/semantic.py") if dense else None,
            "all_labels_bm25": {"n": len(standard), **macro(standard)},
            "paired_unfiltered_bm25": {"n": len(paired), **macro(paired)},
            "other_article": {"n": len(results), "pool": POOL,
                "queries_with_pool_hit": sum(r["pool_hits"] > 0 for r in results),
                "macro_pool_recall": round(sum(r["pool_hits"] / r["positive_count"]
                                              for r in results) / len(results), 6),
                "methods": {m: macro([r["methods"][m]["metrics"] for r in results])
                            for m in results[0]["methods"]}},
            "rows": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("development", "test"), default="development")
    parser.add_argument("--lexical-only", action="store_true")
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    data = prepare()
    require(json.loads(json.dumps(data[-1])) == json.loads(LOCK.read_text(encoding="utf-8")),
            "Frozen audit or split mismatch")
    if args.audit_only:
        print("Pinned dataset and split verified")
    else:
        result = evaluate(args.split, data, args.lexical_only)
        if args.output:
            with args.output.open("x", encoding="utf-8") as f:
                json.dump(result, f, indent=2)
                f.write("\n")
        print(json.dumps({k:v for k,v in result.items() if k != "rows"}, indent=2))
