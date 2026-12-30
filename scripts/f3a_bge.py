"""Measure later passages inside fixed development shortlists. No full-corpus neural embedding."""
import argparse
import json
from pathlib import Path
from time import perf_counter

from apps.api.semantic import DenseIndex, MODEL_DIR, QUERY_PREFIX
from scripts.f3a import (PLAN, PRIVATE, check_orders, development, fuse,
                         load, read, require, save, lead_pools, FOLLOW_UP, FOLLOW_UP_NAMES)


def windows(offsets, size, overlap):
    """Cover original token positions. Avoid restarting inside a split word."""
    require(0 <= overlap < size and offsets, "Bad window parameters")
    start = 0
    while True:
        end = min(start + size, len(offsets))
        yield start, end
        if end == len(offsets):
            break
        start = end - overlap
        while start > end - size + 1 and offsets[start-1][1] == offsets[start][0]:
            start -= 1


def tails(text, tokenizer):
    offsets = tokenizer.encode(text, add_special_tokens=False).offsets
    size = PLAN["bge_window_tokens"]
    pieces = []
    for a, b in windows(offsets, size, PLAN["bge_overlap_tokens"]):
        if not a:
            continue  # Same fastembed head truncation and batching as F1.
        segment = text[offsets[a][0]:offsets[b-1][1]]
        require(len(tokenizer.encode(segment).ids) <= size+2, "Passage would truncate")
        pieces.append(segment)
    return pieces


def aggregate(scores):
    ordered = sorted(scores, reverse=True)
    return ordered[0], sum(ordered[:2]) / len(ordered[:2])


def compare(index, tokenizer, query, ids, texts):
    require(len(tokenizer.encode(QUERY_PREFIX + query).ids) <= 512, "Long query")
    documents = [texts[d] for d in ids]
    extra = [tails(text, tokenizer) for text in documents]
    def vectors(batch):
        return index._normalize(list(index.model.embed(batch, batch_size=8)))
    heads = vectors(documents)
    q = vectors([QUERY_PREFIX + query])[0]
    first = (heads @ q).tolist()
    parts = [p for row in extra for p in row]
    following = iter((vectors(parts) @ q).tolist() if parts else [])
    scores = [[score] + [next(following) for _ in row] for score, row in zip(first, extra)]
    best, avg = zip(*(aggregate(row) for row in scores))
    lexical = list(range(len(ids)))
    orders = {"bm25": ids}
    for variant, values in (("on_bm25", first), ("max", best), ("mean2", avg)):
        ranking = sorted(lexical, key=lambda i: -values[i])
        orders["bge_"+variant] = [ids[i] for i in ranking]
        orders["rrf_"+variant] = [ids[i] for i in fuse(lexical, ranking)]
    return {"orders": orders, "extra": len(parts), "long": sum(bool(row) for row in extra),
            "later_wins": sum(peak > head for peak, head in zip(best, first))}


def main(archive=None, combined=False):
    from tokenizers import Tokenizer
    queries = development()
    if combined:
        pools = lead_pools(queries, load(PRIVATE/"candidates.json"))
    elif archive:
        run = json.loads(archive.read_bytes())
        require(run["partition"] == "development" and [r["id"] for r in run["rows"]] == list(queries),
                "Wrong F1 archive")
        pools = [row["methods"]["bm25"]["order"] for row in run["rows"]]
    else:
        run = load(PRIVATE/"candidates.json")
        pools = [run["orders"][q]["bm25"][:PLAN["pool"]] for q in queries]
    if not combined:
        check_orders(pools, "bm25")
    prefix, protocol, first = (("combined", FOLLOW_UP, "candidate_rrf") if combined
                               else ("bge", PLAN["protocol"], "bm25"))
    needed = set().union(*pools)
    texts = {r["id"]: r["text"] for r in read("corpus.jsonl") if r["id"] in needed}
    index = None
    rows = {}
    for number, ((qid, query), pool) in enumerate(zip(queries.items(), pools), 1):
        dest = PRIVATE / f"{prefix}-{number:02}.json"
        if not dest.exists():
            if index is None:
                index = DenseIndex(["index initialization"])
                tok = Tokenizer.from_file(str(MODEL_DIR/"tokenizer.json"))
                tok.no_padding()
                tok.no_truncation()
            start = perf_counter()
            row = compare(index, tok, query, pool, texts)
            if combined:
                row["orders"] = {v: row["orders"][k] for k, v in FOLLOW_UP_NAMES.items()}
            row.update(qid=qid, protocol=protocol, seconds=round(perf_counter()-start, 4))
            save(dest, row)
            print("BGE pool", number, "of", len(queries), flush=True)
        row = load(dest)
        require(row["qid"] == qid and row["protocol"] == protocol
                and row["orders"][first] == pool, "Wrong checkpoint")
        rows[qid] = row
    if combined:
        print("Combined development pools ready.")
        return
    for name in PLAN["f1_orders"]:
        check_orders([r["orders"][name] for r in rows.values()], name)
    print("All three F1 orders matched. Passage scores ready.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--archive", type=Path, help="Optional F1 development JSON with private orders")
    group.add_argument("--combined", action="store_true", help="Exploratory follow-up on BM25 + LSA")
    main(**vars(parser.parse_args()))
