"""Offline, reproducible before/after ranking and evidence eligibility evaluation.

Run with the already installed BGE model and private v2 corpus/query package.
No API calls or new downloads; results contain only IDs, metrics and synthetic
judgments. Existing private corpus text is not emitted. No clinical validation.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace as N
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from apps.api.context import query_context, rerank
from apps.api.corpus import load_literature, EXPANDED_LITERATURE_ROOT
from apps.api.retrieval import BM25, tokenize, reciprocal_rank_fusion, case_documents
from apps.api.rag import candidates, GENERIC_SUPPORT_TERMS
from apps.api.semantic import DenseIndex, SPEC
from apps.api.local_llm import LocalLLM
from apps.api.retrieval import RetrievalEngine
from apps.api.rag import comparison

BENCHMARK=ROOT/"evaluation/context_benchmark.json"
PRIOR=ROOT/"data/casematch-evaluation-v2/queries.json"
METHODS=("baseline","context")
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def order_metrics(orders, grades):
    positive={i for i,g in enumerate(grades) if g>0}
    if not positive:
        return None
    ideal=sorted(grades,reverse=True)[:3]
    def dcg(values):return sum((2**g-1)/math.log2(i+2) for i,g in enumerate(values))
    rank=next((i+1 for i,d in enumerate(orders[:3]) if d in positive),None)
    return {"hit_at_1":int(bool(orders) and orders[0] in positive),
            "mrr_at_3":1/rank if rank else 0,
            "ndcg_at_3":dcg([grades[d] for d in orders[:3]])/dcg(ideal)}

def macro(rows):
    return {k:round(sum(r[k] for r in rows)/len(rows),6) for k in rows[0]} if rows else {}

def pr(rows):
    tp=sum(pred and truth for pred,truth in rows);fp=sum(pred and not truth for pred,truth in rows)
    fn=sum(not pred and truth for pred,truth in rows);tn=sum(not pred and not truth for pred,truth in rows)
    return {"tp":tp,"fp":fp,"fn":fn,"tn":tn,"precision":round(tp/(tp+fp),6) if tp+fp else None,
            "recall":round(tp/(tp+fn),6) if tp+fn else None}

def baseline_accept(query,text):
    # Phase 4B2 one-passage case eligibility before top-K truncation.
    return len(set(tokenize(query)).intersection(tokenize(text))-GENERIC_SUPPORT_TERMS)>=2

def run(with_llm=False):
    benchmark=json.loads(BENCHMARK.read_text(encoding="utf-8"))
    scenarios=benchmark["scenarios"]
    corpus=load_literature(EXPANDED_LITERATURE_ROOT)
    private=json.loads(PRIOR.read_text(encoding="utf-8"))
    if private["corpus_release"]!=corpus.release_id:raise ValueError("wrong corpus release")
    docs=case_documents(corpus);ids=[c.id for c in corpus.cases]
    t=perf_counter();dense=DenseIndex(docs);lex=BM25(docs)
    existing=[]
    for q in private["queries"]:
        lexical=lex.rank(q["query"])
        original=reciprocal_rank_fusion(lexical,dense.rank(q["query"])) if lexical else []
        adjusted=rerank(query_context(q["query"]),original,[tuple(p.text for p in c.evidence) for c in corpus.cases])
        row={"id":q["id"],"split":q["split"],"target":q["target"]}
        for method,ranks in zip(METHODS,(original,adjusted)):
            order=[ids[i] for i,_ in ranks]
            row[method]=order.index(q["target"])+1 if q["target"] in order else None
        existing.append(row)
    def known_metrics(rows,method):
        ranks=[row[method] for row in rows]
        return {"hit_at_1":round(sum(r==1 for r in ranks)/len(ranks),6),
                "hit_at_3":round(sum(r is not None and r<=3 for r in ranks)/len(ranks),6),
                "mrr_at_5":round(sum(1/r if r is not None and r<=5 else 0 for r in ranks)/len(ranks),6)}
    known={split:{m:known_metrics([r for r in existing if r["split"]==split],m) for m in METHODS}
           for split in ("development","held_out")}
    matches={m:[] for m in METHODS};rank_scores={m:[] for m in METHODS};abstain={m:0 for m in METHODS};rows=[]
    for q in scenarios:
        passages=q["passages"];texts=[p["text"] for p in passages];grades=[p["grade"] for p in passages]
        query="; ".join(q["groups"]);profile=query_context(query,q["groups"])
        base=reciprocal_rank_fusion(BM25(texts).rank(query),dense.rank_documents(query,texts))
        new=rerank(profile,base,texts)
        row={"id":q["id"],"domain":q["domain"],"grades":grades,"methods":{}}
        before=[];after=[]
        for p in passages:
            case=N(id=p["id"],evidence=[N(id=p["id"],text=p["text"])])
            before.append(baseline_accept(query,p["text"]))
            after.append(bool(candidates(query,[(0,1)],N(cases=[case]),profile)))
        for m,ranking,accepted in zip(METHODS,(base,new),(before,after)):
            order=[i for i,_ in ranking];metric=order_metrics(order,grades)
            if metric:rank_scores[m].append(metric)
            elif not any(accepted):abstain[m]+=1
            matches[m].extend((a,g>0) for a,g in zip(accepted,grades))
            row["methods"][m]={"order":[passages[i]["id"] for i in order],"accepted":[p["id"] for p,a in zip(passages,accepted) if a]}
        rows.append(row)
    out={"benchmark_version":benchmark["version"],"benchmark_sha256":digest(BENCHMARK),
         "prior_query_sha256":digest(PRIOR),"prior_manifest_sha256":digest(EXPANDED_LITERATURE_ROOT/"manifest.json"),
         "model_spec_sha256":digest(SPEC),"scenario_count":len(scenarios),"pair_count":sum(len(q["passages"]) for q in scenarios),
         "answerable_scenarios":sum(any(p["grade"]>0 for p in q["passages"]) for q in scenarios),
         "known_target_metrics":known,"known_target_rows":existing,
         "ranking_metrics":{m:macro(rank_scores[m]) for m in METHODS},
         "eligibility_metrics":{m:pr(matches[m]) for m in METHODS},
         "no_support_correct_abstentions":abstain,"synthetic_rows":rows,"seconds":round(perf_counter()-t,3),
         "limitations":"Author-created synthetic challenge cases, not independent/clinical validation. Prior target queries are source-known and query-disjoint only; non-target records unjudged. Eligibility is candidate gating, not LLM citation precision. No generalized live-relevance claim."}
    if with_llm:
        llm=LocalLLM();runs=[]
        # Two distinct diagnostic cases: a direct match and explicit absence;
        # the all-negative test must abstain before generation.
        for key in ("auditory-history","explicit-absence","unrelated-pool"):
            q=next(q for q in scenarios if q["id"]==key)
            query="; ".join(q["groups"]);profile=query_context(query,q["groups"])
            cases=[N(id=p["id"],title="Hypothetical observation "+p["id"],source=None,evidence=[N(id=p["id"],text=p["text"],section="Synthetic",locator=None)]) for p in q["passages"]]
            pool=N(cases=cases,release_id="synthetic-v1",kind="fictional")
            texts=[p["text"] for p in q["passages"]]
            # Reuse initialized embedding model, no second model initialization.
            class Dynamic:
                def rank(self,query):return dense.rank_documents(query,texts)
            e=RetrievalEngine(texts,Dynamic(),context_documents=texts)
            result=comparison(query,"hybrid",e,pool,llm,profile)
            ranks={p["id"]:p["grade"] for p in q["passages"]}
            runs.append({"id":key,"state":result["state"],"citations":[c["evidence_id"] for c in result["citations"]],
                         "selected_grades":[ranks[c["evidence_id"]] for c in result["citations"]]})
        out["actual_llm_probes"]=runs
    return out

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--llm",action="store_true",help="Also perform three opt-in local generation probes")
    args=parser.parse_args()
    if args.output.exists():parser.error("Refusing to overwrite existing result")
    result=run(args.llm)
    with args.output.open("x",encoding="utf-8") as out:json.dump(result,out,indent=2);out.write("\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("synthetic_rows","known_target_rows")},indent=2))
