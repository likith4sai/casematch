"""Build only the two frozen candidate pools, without consulting judgments."""
from importlib.metadata import version
from time import perf_counter

from scripts.f5_protocol import OUT, PLAN, reserved, verify, offline_linux
from scripts.f3a import read, save, load, require, fuse
from scripts.f3a_candidates import lexical_scores, top
from apps.api.retrieval import tokenize


def run():
    offline_linux()
    verify()
    dest = OUT/"candidates.json"
    if dest.exists():
        load(dest)
        print("Frozen candidate checkpoint already present.", flush=True)
        return
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.decomposition import TruncatedSVD
    from sklearn.preprocessing import normalize
    from threadpoolctl import threadpool_limits
    from scripts.f3a import PLAN as F3A
    versions = {p:version(p) for p in PLAN["candidate_runtime"]}
    require(versions==PLAN["candidate_runtime"], "Candidate runtime drift")
    start = perf_counter()
    queries = reserved()
    docs = {r["id"]:r["text"] for r in read("corpus.jsonl")}
    ids, texts, phrases = list(docs), list(docs.values()), list(queries.values())
    require(len(ids)==60406, "Wrong corpus")
    bm, _ = lexical_scores(texts,phrases,[set() for _ in phrases])
    ranks = {q:top(bm[:,j],ids,q,True) for j,q in enumerate(queries)}
    del bm, _
    print("BM25 complete", flush=True)
    cfg = F3A["lsa"]
    with threadpool_limits(limits=2):
        model = TfidfVectorizer(analyzer=tokenize,dtype=np.float32,min_df=cfg["min_df"],
                                sublinear_tf=cfg["sublinear_tf"])
        documents = model.fit_transform(texts)
        q_sparse = model.transform(phrases)
        lsa = TruncatedSVD(n_components=cfg["dimensions"],n_iter=cfg["iterations"],random_state=cfg["seed"])
        vectors = normalize(lsa.fit_transform(documents))
        q_dense = normalize(lsa.transform(q_sparse))
        require((np.linalg.norm(q_dense,axis=1)>0).all(), "Zero query vector")
        scores = vectors @ q_dense.T
    rows = {}
    for j,q in enumerate(queries):
        lead = fuse(ranks[q],top(scores[:,j],ids,q))[:F3A["depth"]]
        rows[q] = {"bm25":[ids[i] for i in ranks[q]], "candidate_rrf":[ids[i] for i in lead]}
    save(dest, {"orders":rows, "documents":len(ids), "seconds":round(perf_counter()-start,3),
                "versions":versions, "protocol":PLAN["version"]})
    print("BM25 + LSA candidate checkpoints complete", flush=True)


if __name__=="__main__":
    run()
