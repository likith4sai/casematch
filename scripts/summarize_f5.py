"""Score the single completed F5 pass. Outputs aggregates, never benchmark narratives."""
from collections import Counter, defaultdict
import json
import random
from statistics import median
from scripts.evaluate_f1 import parent, normalized, partition
from scripts.f3a import read, selected, fingerprint, load, save, source_hash, require
from scripts.f5_protocol import ROOT, OUT, PLAN, PLAN_FILE, verify
from scripts.summarize_f3a import scored, paired, validate

METHODS=("bm25","bge_on_bm25","rrf_on_bm25","candidate_rrf","candidate_plus_head","bge_mean2")
METRICS=("hit1","mrr10","recall10","ndcg10","recall20","hit20")

def connected_groups(queries, positive):
    groups=[]
    for q in sorted(queries):
        keys={q[2:],*map(parent,positive[q]),"answer/"+normalized(queries[q]["answer"])}
        members={q}
        separate=[]
        for old_keys,old_members in groups:
            if keys & old_keys:
                keys |= old_keys
                members |= old_members
            else:
                separate.append((old_keys,old_members))
        groups=separate+[(keys,members)]
    return sorted((sorted(members) for _,members in groups),key=lambda g:g[0])

def interval(diffs, groups, rng, replicates):
    """Sample connected query groups, retaining all eligible queries per draw."""
    totals=[(sum(diffs[i] for i in group),len(group)) for group in groups]
    draws=[]
    for _ in range(replicates):
        sampled=rng.choices(totals,k=len(totals))
        draws.append(sum(t[0] for t in sampled)/sum(t[1] for t in sampled))
    draws.sort()
    return [round(draws[int((len(draws)-1)*p)],6) for p in (.025,.975)]

def summarize():
    verify()
    lock=json.loads((ROOT/"evaluation/f1-split.json").read_bytes())
    qids=[q for q in lock["split"]["test"] if q not in lock["no_other_positive"]]
    require(len(qids)==87,"Wrong split")
    candidate=load(OUT/"candidates.json")
    require(candidate["protocol"]==PLAN["version"] and list(candidate["orders"])==qids,"Wrong candidate run")
    valid={r["id"] for r in read("corpus.jsonl")}
    require(len(valid)==candidate["documents"]==60406,"Wrong corpus")
    batches=[]
    for n,q in enumerate(qids,1):
        row=load(OUT/f"test-{n:03}.json")
        require(row["protocol"]==PLAN["version"] and row["qid"]==q,"Wrong checkpoint")
        require(set(row["orders"])==set(METHODS),"Methods missing")
        for pool in ("bm25","candidate_rrf"):
            validate(candidate["orders"][q][pool],q,valid,100)
            require(row["orders"][pool]==candidate["orders"][q][pool][:20],"Candidate mismatch")
        for name in METHODS:
            order=row["orders"][name]
            validate(order,q,valid,20)
            pool="bm25" if name in METHODS[:3] else "candidate_rrf"
            require(set(order)==set(row["orders"][pool]),"Changed shortlist")
        batches.append(row)
    # Relevance judgments first consulted only after every private ranking is complete and validated.
    all_queries={r["id"]:r for r in read("query.jsonl")}
    positive=defaultdict(set)
    for r in read("qrels.jsonl"):
        q,d=r["q_id"],r["p_id"]
        require(q in all_queries and d in valid and r["score"]==1 and d not in positive[q],"Invalid qrel")
        positive[q].add(d)
    require(sum(map(len,positive.values()))==lock["pairs"] and
            all(set(item["doc_id"])==positive[q] for q,item in all_queries.items()),"Judgment drift")
    require(partition(all_queries,positive)==lock["split"],"Grouping drift")
    labels=[{d for d in positive[q] if parent(d)!=q[2:]} for q in qids]
    require(all(labels),"Missing eligible positives")
    lookup={q:i for i,q in enumerate(qids)}
    groups=[[lookup[q] for q in g if q in lookup] for g in connected_groups(all_queries,positive)]
    groups=[g for g in groups if g]
    require(sorted(i for g in groups for i in g)==list(range(len(qids))),"Group membership drift")
    orders={method:[r["orders"][method] for r in batches] for method in METHODS}
    scores={m:[scored(o,p) for o,p in zip(os,labels,strict=True)] for m,os in orders.items()}
    metrics={}
    for m,rows in scores.items():
        metrics[m]={k:round(sum(r[k] for r in rows)/len(rows),6) for k in METRICS}
        metrics[m]["queries_with_hit20"]=sum(r["hit20"] for r in rows)
        metrics[m]["queries_with_hit10"]=sum(r["mrr10"]>0 for r in rows)
        metrics[m]["order_sha256"]=fingerprint(orders[m])
    comparisons={}
    for a,b in (("bge_mean2","rrf_on_bm25"),("bge_mean2","bm25"),
                ("candidate_rrf","bm25"),("bge_mean2","candidate_plus_head")):
        comparisons[a+"_vs_"+b]={}
        for k in ("ndcg10","mrr10","recall10","recall20","hit20"):
            p=paired(scores[a],scores[b],k)
            diffs=[r[k]-s[k] for r,s in zip(scores[a],scores[b],strict=True)]
            p["group_bootstrap_95"]=interval(diffs,groups,random.Random(PLAN["bootstrap"]["seed"]),PLAN["bootstrap"]["replicates"])
            comparisons[a+"_vs_"+b][k]=p
    baseline=orders["bm25"]
    lead=orders["candidate_rrf"]
    pools={}
    for name in ("bm25","candidate_rrf"):
        diagnostics=[scored(candidate["orders"][q][name],p) for q,p in zip(qids,labels,strict=True)]
        pools[name]={"queries_with_hit100":sum(r["hit100"] for r in diagnostics),
                     "recall100":round(sum(r["recall100"] for r in diagnostics)/len(qids),6),
                     "positive_pairs20":sum(len(set(o)&p) for o,p in zip(orders[name],labels,strict=True))}
    membership={"new_positive_pairs":sum(len((p & set(l))-set(b)) for p,b,l in zip(labels,baseline,lead,strict=True)),
                "lost_positive_pairs":sum(len((p & set(b))-set(l)) for p,b,l in zip(labels,baseline,lead,strict=True)),
                "newly_covered_queries":sum(not(set(b)&p) and bool(set(l)&p) for p,b,l in zip(labels,baseline,lead,strict=True)),
                "lost_covered_queries":sum(bool(set(b)&p) and not(set(l)&p) for p,b,l in zip(labels,baseline,lead,strict=True)),
                "both_miss20":sum(not(set(b)&p) and not(set(l)&p) for p,b,l in zip(labels,baseline,lead,strict=True))}
    failures={}
    for m in ("rrf_on_bm25","bge_mean2"):
        failures[m]={"no_positive_in_pool":sum(not(set(o)&p) for o,p in zip(orders[m],labels,strict=True)),
                    "positive_in_pool_but_none_in_top10":sum(bool(set(o)&p) and not(set(o[:10])&p)
                                                         for o,p in zip(orders[m],labels,strict=True))}
    # Predeclared case examples: first ordinal per structural failure category.
    examples={}
    for idx,p in enumerate(labels):
        a,b=orders["rrf_on_bm25"][idx],orders["bge_mean2"][idx]
        def rank(o):
            return next((i for i,d in enumerate(o,1) if d in p),None)
        ar,br=rank(a),rank(b)
        flags={"both_pool_miss":ar is None and br is None,"newly_recovered":ar is None and br is not None,
               "lost_by_pool":ar is not None and br is None,"lead_ranking_miss":br is not None and br>10}
        for k,v in flags.items():
            if v and k not in examples:
                examples[k]={"eligible_test_ordinal":idx+1,"n_known_positives":len(p),
                             "f1_first_positive_rank":ar,"lead_first_positive_rank":br}
    audits=[r["audit"] for r in batches]
    times={}
    for k in ("baseline_seconds","lead_seconds"):
        values=sorted(r[k] for r in audits)
        times[k]={"median":round(median(values),4),"p95":values[(95*len(values)+99)//100-1],"sum":round(sum(values),3)}
    return {"protocol":PLAN["version"],"plan_sha256":source_hash(PLAN_FILE),
            "split_sha256":source_hash(ROOT/"evaluation/f1-split.json"),"n_reserved":90,"n_eligible":len(qids),
            "groups":len(groups),"excluded_no_other_positive":3,"known_positive_pairs":sum(map(len,labels)),
            "candidate_runtime":candidate["versions"],"candidate_elapsed_seconds":candidate["seconds"],
            "metrics":metrics,"paired":comparisons,"pools":pools,"membership":membership,
            "failure_counts":failures,"failure_examples":examples,
            "audit":{k:sum(r[k] for r in audits) for k in ("query_over512","baseline_long","lead_long","extra","later_wins")},
            "neural_timing":times,
            "limitations":"Known-label other-publication retrieval on frozen shared corpus. No app promotion, clinical judgment or live-provider evaluation."}

if __name__=="__main__":
    dest=OUT/"aggregate.json"
    require(not dest.exists(),"Already scored. Read existing verified aggregate.")
    save(dest,summarize())
    print("Frozen test aggregate saved.")
