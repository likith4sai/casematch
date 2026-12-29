"""One frozen test pass; separate resumable checkpoints per query. No qrels read."""
import argparse
import os
from time import perf_counter
from scripts.f5_protocol import OUT, PLAN, offline_linux, reserved, verify
from scripts.f3a import read, load, save, require, fuse
from scripts.f3a_bge import tails, aggregate

def run(shard, shards):
    offline_linux()
    verify()
    from apps.api.semantic import DenseIndex, MODEL_DIR, QUERY_PREFIX
    from tokenizers import Tokenizer
    queries = reserved()
    candidate = load(OUT/"candidates.json")
    require(candidate["protocol"]==PLAN["version"] and list(candidate["orders"])==list(queries), "Wrong candidate checkpoint")
    jobs = [(n,q) for n,q in enumerate(queries,1) if (n-1)%shards==shard]
    needed = {d for _,q in jobs for order in candidate["orders"][q].values() for d in order[:20]}
    texts = {r["id"]:r["text"] for r in read("corpus.jsonl") if r["id"] in needed}
    index = DenseIndex(["index initialization"])
    tok = Tokenizer.from_file(str(MODEL_DIR/"tokenizer.json"))
    tok.no_padding()
    tok.no_truncation()
    for n,q in jobs:
        path = OUT/f"test-{n:03}.json"
        a,b = (candidate["orders"][q][m][:20] for m in ("bm25","candidate_rrf"))
        if path.exists():
            row = load(path)
            require(row["qid"]==q and row["orders"]["bm25"]==a and row["orders"]["candidate_rrf"]==b,"Wrong checkpoint")
            continue
        query = queries[q]
        start = perf_counter()
        # F1 baseline: exact head-only embedding and RRF over the BM25 shortlist.
        head = index.rank_documents(query,[texts[d] for d in a])
        order = [i for i,_ in head]
        base_seconds = perf_counter()-start
        start = perf_counter()
        # F3A follow-up: same head embeddings, 510-token windows with overlap
        # and mean of best two. For overlength queries retain the model's
        # original prefix + head truncation policy and count them explicitly.
        docs = [texts[d] for d in b]
        extra = [tails(t,tok) for t in docs]
        def vectors(batch):
            return index._normalize(list(index.model.embed(batch,batch_size=8)))
        heads = vectors(docs)
        qvec = vectors([QUERY_PREFIX+query])[0]
        first = (heads @ qvec).tolist()
        parts = [p for row in extra for p in row]
        following = iter((vectors(parts) @ qvec).tolist() if parts else [])
        scores = [[score]+[next(following) for _ in row] for score,row in zip(first,extra)]
        best, avg = zip(*(aggregate(row) for row in scores))
        lexi = list(range(20))
        head_order = sorted(lexi,key=lambda i:-first[i])
        mean_order = sorted(lexi,key=lambda i:-avg[i])
        row = {"qid":q,"protocol":PLAN["version"],"orders":{
            "bm25":a,"bge_on_bm25":[a[i] for i in order],
            "rrf_on_bm25":[a[i] for i in fuse(lexi,order)],
            "candidate_rrf":b,"candidate_plus_head":[b[i] for i in fuse(lexi,head_order)],
            "bge_mean2":[b[i] for i in mean_order]},
            "audit":{"query_over512":int(len(tok.encode(QUERY_PREFIX+query).ids)>512),
                     "baseline_long":sum(len(tok.encode(texts[d]).ids)>512 for d in a),
                     "lead_long":sum(map(bool,extra)),"extra":len(parts),
                     "later_wins":sum(peak>h for peak,h in zip(best,first)),
                     "baseline_seconds":round(base_seconds,4),"lead_seconds":round(perf_counter()-start,4)}}
        save(path,row)
        print(f"Shard {shard}: saved {n:03}",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--shard",type=int,default=0)
    p.add_argument("--shards",type=int,default=1)
    a=p.parse_args()
    require(0<=a.shard<a.shards,"Bad shard")
    run(a.shard,a.shards)
