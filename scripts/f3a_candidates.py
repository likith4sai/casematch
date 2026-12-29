"""Hosted CPU candidate experiments. Optional scientific packages never enter the app."""
from collections import Counter, defaultdict
from importlib.metadata import version
from itertools import chain
import math
from time import perf_counter

from apps.api.features import extract
from apps.api.retrieval import tokenize
from scripts.f3a import (PLAN, DEPTH, K, PRIVATE, check_orders, development, fuse,
                         read, require, save)


def expansion(text):
    states = defaultdict(set)
    for row in extract(text):
        if row["kind"] == "finding":
            states[row["concept"]].add(row["state"])
    added = set()
    for name, values in states.items():
        if values == {"present"}:
            added.update(tokenize(PLAN["aliases"].get(name, "")))
    return added.difference(tokenize(text))


def passages(text):
    words = text.split()
    size = PLAN["lexical_window_words"]
    step = size - PLAN["lexical_overlap_words"]
    for start in range(0, len(words), step):
        yield " ".join(words[start:start+size])
        if start + size >= len(words):
            break


def lexical_scores(texts, queries, additions):
    """F1 BM25 formula and term order, with postings only for terms needed in this run."""
    import numpy as np
    originals = [set(tokenize(q)) for q in queries]
    terms = set().union(*originals, *additions)
    postings = defaultdict(list)
    lengths = []
    for i, text in enumerate(texts):
        counts = Counter(tokenize(text))
        lengths.append(sum(counts.values()))
        for term in terms.intersection(counts):
            postings[term].append((i, counts[term]))
    n = len(lengths)
    norm = 1.5 * (0.25 + 0.75 * np.asarray(lengths) / (sum(lengths)/n or 1))
    scores = np.zeros((n, len(queries)))
    bonus = np.zeros_like(scores)
    for term in sorted(postings):
        ids, tf = np.asarray(postings.pop(term)).T
        df = len(ids)
        idf = math.log(1 + (n - df + .5)/(df + .5))
        weight = idf * tf * 2.5 / (tf + norm[ids])
        for j, original in enumerate(originals):
            if term in original:
                scores[ids, j] += weight
            elif term in additions[j]:
                bonus[ids, j] += weight
    return scores, scores + PLAN["alias_weight"] * bonus


def pool_passages(matrix, counts):
    """Rows are consecutive passages of each case. Singletons get no length penalty."""
    import numpy as np
    require(sum(counts) == len(matrix) and min(counts) > 0, "Broken passage mapping")
    starts = np.cumsum([0, *counts[:-1]])
    best = np.maximum.reduceat(matrix, starts, axis=0)
    mean = best.copy()
    for i, (start, count) in enumerate(zip(starts, counts)):
        if count > 1:
            block = matrix[start:start+count]
            mean[i] = np.partition(block, -2, axis=0)[-2:].mean(axis=0)
    return best, mean


def interleave(left, right):
    return list(dict.fromkeys(chain.from_iterable(zip(left, right, strict=True))))


def top(scores, ids, q, positive_only=False):
    import numpy as np
    require(len(scores) == len(ids) and np.isfinite(scores).all(), "Bad scores")
    order = np.argsort(-scores, kind="stable")
    result = []
    for i in order:
        if positive_only and scores[i] <= 0:
            break
        if ids[i].split("_", 1)[0] != q[2:]:
            result.append(int(i))
            if len(result) == DEPTH:
                break
    require(len(result) == DEPTH, "Insufficient eligible documents")
    return result


def semantic(texts, queries, chunks, counts):
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.decomposition import TruncatedSVD
    from sklearn.preprocessing import normalize
    cfg = PLAN["lsa"]
    model = TfidfVectorizer(analyzer=tokenize, dtype=np.float32, min_df=cfg["min_df"],
                            sublinear_tf=cfg["sublinear_tf"])
    documents = model.fit_transform(texts)
    q_sparse = model.transform(queries)
    yield "tfidf", (documents @ q_sparse.T).toarray()
    lsa = TruncatedSVD(n_components=cfg["dimensions"], n_iter=cfg["iterations"], random_state=cfg["seed"])
    vectors = normalize(lsa.fit_transform(documents))
    q_dense = normalize(lsa.transform(q_sparse))
    require((np.linalg.norm(q_dense, axis=1) > 0).all(), "Zero query vector")
    yield "lsa", vectors @ q_dense.T
    del documents, vectors
    blocks = []
    for start in range(0, len(chunks), 4096):
        part = model.transform(chunks[start:start+4096])
        blocks.append(normalize(lsa.transform(part)) @ q_dense.T)
    peak, mean = pool_passages(np.vstack(blocks), counts)
    yield "lsa_passage_max", peak
    yield "lsa_passage_mean2", mean


def run():
    from threadpoolctl import threadpool_limits
    start = perf_counter()
    queries = development()
    docs = {row["id"]: row["text"] for row in read("corpus.jsonl")}
    ids, texts = list(docs), list(docs.values())
    phrases = list(queries.values())
    additions = [expansion(t) for t in phrases]
    orders = {q: {} for q in queries}
    def record(name, matrix, lexical=False):
        for j, q in enumerate(queries):
            orders[q][name] = top(matrix[:, j], ids, q, lexical)
        print(name, round(perf_counter()-start, 1), "seconds elapsed", flush=True)
    require(len(texts) == 60406, "Unexpected document count")
    scores, expanded = lexical_scores(texts, phrases, additions)
    record("bm25", scores, True)
    check_orders([[ids[i] for i in r["bm25"][:K]] for r in orders.values()], "bm25")
    record("expanded", expanded, True)
    del scores, expanded
    chunks, counts = [], []
    for text in texts:
        before = len(chunks)
        chunks.extend(passages(text))
        counts.append(len(chunks)-before)
    local, _ = lexical_scores(chunks, phrases, [set() for _ in phrases])
    peak, mean = pool_passages(local, counts)
    record("passage_max", peak, True)
    record("passage_mean2", mean, True)
    del local, peak, mean, _
    with threadpool_limits(limits=2):
        for name, matrix in semantic(texts, phrases, chunks, counts):
            record(name, matrix)
    for q, ranks in orders.items():
        for label, left, right in (("bm25_lsa", "bm25", "lsa"), ("expanded_lsa", "expanded", "lsa"),
                                    ("passage_lsa", "passage_max", "lsa_passage_max")):
            ranks["rrf_"+label] = fuse(ranks[left], ranks[right])[:DEPTH]
        ranks["interleave_bm25_lsa"] = interleave(ranks["bm25"], ranks["lsa"])[:DEPTH]
        require(list(ranks) == PLAN["candidates"], "Unexpected variants")
        orders[q] = {m: [ids[i] for i in ranking] for m, ranking in ranks.items()}
    save(PRIVATE/"candidates.json", {
        "protocol": PLAN["protocol"], "orders": orders,
        "audit": {"documents": len(ids), "passages": len(chunks), "multi_passage": sum(n>1 for n in counts),
                  "expanded_queries": sum(map(bool, additions)), "added_terms": sum(map(len, additions)),
                  "seconds": round(perf_counter()-start, 2),
                  "versions": {p: version(p) for p in ("numpy", "scipy", "scikit-learn", "threadpoolctl")}}})


if __name__ == "__main__":
    run()
