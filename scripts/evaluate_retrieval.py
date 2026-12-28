"""Small local known-target evaluation. Not a clinical benchmark."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
from time import perf_counter

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from apps.api.corpus import load_literature, LITERATURE_ROOT
from apps.api.retrieval import RetrievalEngine, case_documents
from apps.api.semantic import DenseIndex, MODEL_NAME, REVISION, SPEC

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def run(queries_path):
    corpus=load_literature(LITERATURE_ROOT)
    records=json.loads(queries_path.read_text(encoding="utf-8"))
    ids=[c.id for c in corpus.cases]
    if records["corpus_release"] != corpus.release_id or not records["queries"]:
        raise ValueError("Wrong evaluation corpus or empty judgments")
    if len({r["id"] for r in records["queries"]}) != len(records["queries"]):
        raise ValueError("Duplicate evaluation IDs")
    if any(r["target"] not in ids for r in records["queries"]):
        raise ValueError("Unknown target article in judgments")
    start=perf_counter()
    docs=case_documents(corpus)
    dense=DenseIndex(docs)
    engine=RetrievalEngine(docs,dense)
    startup=perf_counter()-start
    methods=["bm25","semantic","hybrid"]
    rows=[]
    for record in records["queries"]:
        row={"id":record["id"],"target":record["target"],"methods":{}}
        for method in methods:
            start=perf_counter()
            ranked,effective,warning=engine.search(record["query"],method)
            elapsed=(perf_counter()-start)*1000
            if effective!=method or warning:
                raise RuntimeError("Evaluation requires actual non-fallback inference")
            order=[ids[i] for i,_ in ranked]
            rank=order.index(record["target"])+1 if record["target"] in order else None
            row["methods"][method]={"target_rank":rank,"ranked_ids":order,"latency_ms":round(elapsed,3)}
        rows.append(row)
    metrics={}
    for method in methods:
        items=[r["methods"][method] for r in rows]
        ranks=[r["target_rank"] for r in items]
        metrics[method]={"hit_at_1":sum(r==1 for r in ranks)/len(ranks),
                         "hit_at_3":sum(r is not None and r<=3 for r in ranks)/len(ranks),
                         "mrr_at_5":sum(1/r if r is not None and r<=5 else 0 for r in ranks)/len(ranks),
                         "known_target_ndcg_at_3":sum(1/math.log2(r+1) if r is not None and r<=3 else 0 for r in ranks)/len(ranks),
                         "median_latency_ms":statistics.median(r["latency_ms"] for r in items)}
    probes=[]
    for q in records["unrelated_probes"]:
        entry={"query":q}
        for method in methods:
            ranked,effective,warning=engine.search(q,method)
            if effective != method or warning:raise RuntimeError("Probe inference fallback")
            entry[method]={"candidate_count":len(ranked),"top_id":ids[ranked[0][0]] if ranked else None}
        probes.append(entry)
    return {"corpus_release":corpus.release_id,"query_sha256":digest(queries_path),
            "corpus_manifest_sha256":digest(LITERATURE_ROOT/"manifest.json"),
            "model_spec_sha256":digest(SPEC),"model":MODEL_NAME,"model_revision":REVISION,
            "query_count":len(rows),"corpus_size":len(ids),"index_shape":list(dense.vectors.shape),
            "index_startup_seconds":round(startup,3),"metrics":metrics,"per_query":rows,"unrelated_probes":probes,
            "limitations":"One intended known target per synthetic query; all other pairs unjudged. Targets and cases are known to query author. Small single corpus; not a clinical or generalization evaluation. No confidence thresholds or tuning."}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queries",type=Path,default=ROOT/"data/casematch-evaluation-v1/queries.json")
    parser.add_argument("--output",type=Path,default=ROOT/"data/casematch-evaluation-v1/results.json")
    args=parser.parse_args()
    result=run(args.queries)
    with args.output.open("x",encoding="utf-8") as handle:
        json.dump(result,handle,indent=2,ensure_ascii=False)
        handle.write("\n")
    print(json.dumps({k:result[k] for k in ("query_count","corpus_size","index_shape","index_startup_seconds","metrics","unrelated_probes")},indent=2))
