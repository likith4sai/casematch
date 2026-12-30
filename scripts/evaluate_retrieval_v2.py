"""Frozen development / held-out known-target evaluation on the expanded preview.

One dense inference per query. Compare raw BM25, BGE, original RRF and fixed
terminology-normalized RRF. Do not interpret unjudged pairs as negative labels.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
from time import perf_counter

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from apps.api.corpus import EXPANDED_LITERATURE_ROOT, load_literature
from apps.api.retrieval import RetrievalEngine, case_documents, reciprocal_rank_fusion
from apps.api.semantic import DenseIndex, SPEC

METHODS=("bm25","semantic","hybrid_original","hybrid_terminology")

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def metrics(rows):
    result={}
    for method in METHODS:
        ranks=[r["ranks"][method] for r in rows]
        result[method]={"hit_at_1":sum(r==1 for r in ranks)/len(ranks),
                        "hit_at_3":sum(r is not None and r<=3 for r in ranks)/len(ranks),
                        "mrr_at_5":sum(1/r if r is not None and r<=5 else 0 for r in ranks)/len(ranks),
                        "hit_at_8":sum(r is not None and r<=8 for r in ranks)/len(ranks)}
    return result

def select(dev_metrics):
    original=dev_metrics["hybrid_original"]
    candidate=dev_metrics["hybrid_terminology"]
    return "hybrid_terminology" if all(candidate[k]>=original[k] for k in ("hit_at_1","mrr_at_5")) and any(candidate[k]>original[k] for k in ("hit_at_1","mrr_at_5")) else "hybrid_original"

def run(query_path):
    c=load_literature(EXPANDED_LITERATURE_ROOT)
    records=json.loads(query_path.read_text(encoding="utf-8"))
    ids=[x.id for x in c.cases]
    queries=records["queries"]
    if (records["corpus_release"]!=c.release_id or not queries
        or len({q["id"] for q in queries})!=len(queries) or len({q["query"] for q in queries})!=len(queries)
        or any(q["split"] not in ("development","held_out") or q["target"] not in ids for q in queries)):
        raise ValueError("Invalid frozen judgments")
    t=perf_counter()
    docs=case_documents(c)
    dense=DenseIndex(docs)
    e=RetrievalEngine(docs,dense,hybrid_aliases=True)
    startup=perf_counter()-t
    def ranks(query):
        lexical=e.lexical.rank(query)
        semantic=dense.rank(query)
        alias=e.hybrid_lexical.rank(query)
        methods=(lexical,semantic,reciprocal_rank_fusion(lexical,semantic),reciprocal_rank_fusion(alias,semantic))
        return {m:[ids[i] for i,_ in ranked] for m,ranked in zip(METHODS,methods)}
    def evaluate(split):
        rows=[]
        for q in queries:
            if q["split"]!=split: continue
            orders=ranks(q["query"])
            rows.append({"id":q["id"],"target":q["target"],"ranks":{m:order.index(q["target"])+1 if q["target"] in order else None for m,order in orders.items()},"ranked_ids":orders})
        if not rows:raise ValueError("Empty split")
        return rows
    development=evaluate("development")
    dm=metrics(development)
    selected=select(dm)  # Freeze selection before computing held-out results.
    held_out=evaluate("held_out")
    hm=metrics(held_out)
    probes=[{"query":q,"candidate_counts":{m:len(order) for m,order in ranks(q).items()}} for q in records["unrelated_probes"]]
    return {"release_id":c.release_id,"query_sha256":digest(query_path),"manifest_sha256":digest(EXPANDED_LITERATURE_ROOT/"manifest.json"),
            "model_spec_sha256":digest(SPEC),"index_shape":list(dense.vectors.shape),"index_startup_seconds":round(startup,3),
            "development_count":len(development),"held_out_count":len(held_out),"selection":selected,
            "development_metrics":dm,"held_out_metrics":hm,"development_rows":development,"held_out_rows":held_out,
            "unrelated_probes":probes,"limitations":"Source-known hypothetical targets; all other pairs unjudged. Split is query-disjoint, not source-disjoint; no independent human clinical relevance evaluation. Dense ranks unrelated text."}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queries",type=Path,default=ROOT/"data/casematch-evaluation-v2/queries.json")
    parser.add_argument("--output",type=Path,default=ROOT/"data/casematch-evaluation-v2/results.json")
    args=parser.parse_args()
    if args.output.exists():parser.error("Refusing to replace an existing evaluation result")
    result=run(args.queries)
    with args.output.open("x",encoding="utf-8") as out:json.dump(result,out,indent=2);out.write("\n")
    print(json.dumps({k:result[k] for k in ("index_shape","index_startup_seconds","development_count","held_out_count","selection","development_metrics","held_out_metrics","unrelated_probes")},indent=2))
