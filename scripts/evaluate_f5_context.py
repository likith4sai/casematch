"""Fresh authored wording/retrieval/support challenge; no changes to app code or external corpus."""
import json
from time import perf_counter
from types import SimpleNamespace as N
from collections import Counter
from scripts.f5_protocol import ROOT, offline_linux
from scripts.f3a import source_hash, require
from apps.api.alignment import align, features_by_name
from apps.api.context import query_context
from apps.api.offline_review import OfflineReview
from apps.api.retrieval import RetrievalEngine
from apps.api.rag import candidates, comparison, prompt_for

SOURCE=ROOT/"evaluation/f5-context.json"
LOCK=ROOT/"evaluation/f5-context-plan.json"

def run():
    offline_linux()
    from apps.api.semantic import DenseIndex
    from apps.api.local_llm import LocalLLM
    plan=json.loads(LOCK.read_bytes())
    for file,expected in plan["source_sha256"].items():
        require(source_hash(ROOT/file)==expected,"Frozen source changed: "+file)
    samples=json.loads(SOURCE.read_bytes())["scenarios"]
    docs=[" ".join(p["text"] for p in c["passages"]) for s in samples for c in s["cases"]]
    dense=DenseIndex(docs)
    llm=LocalLLM()
    offset=0
    results=[]
    for s in samples:
        start=perf_counter()
        gold=s["cases"]
        query=s["query"]
        count=len(gold)
        corpus=N(cases=[N(id=c["id"],title="Fictional report "+c["id"],source=None,
                          evidence=[N(id=p["id"],text=p["text"],section="Observation",locator=None)
                                    for p in c["passages"]]) for c in gold],
                 release_id="f5-fictional",kind="fictional")
        profile=query_context(query)
        local=[(i-offset,v) for i,v in dense.rank(query) if offset<=i<offset+count]
        engine=RetrievalEngine(docs[offset:offset+count],N(rank=lambda _:local),hybrid_guard=True)
        offset+=count
        initial,effective,_=engine.search(query,"hybrid")
        require(effective=="hybrid","Hybrid unavailable")
        review=OfflineReview(corpus)
        revised,warnings=review.apply(query,initial,effective)
        wanted=features_by_name(query)
        alignment=[]
        for c,g in zip(corpus.cases,gold,strict=True):
            actual={r["concept"]:r["relation"] for r in align(wanted,c.evidence)}
            alignment.extend({"case":g["id"],"feature":f,"gold":v,"actual":actual.get(f,"missing_feature")}
                             for f,v in g["relations"].items())
            alignment.extend({"case":g["id"],"feature":f,"gold":"unexpected_feature","actual":v}
                             for f,v in actual.items() if f not in g["relations"])
        expected={p:terms for c in gold for p,terms in c["support"].items()}
        positives={i for i,c in enumerate(gold) if c["support"]}
        conflicted={i for i,c in enumerate(gold) if c["explicit_conflict"]}
        all_conflicts={i for i,c in enumerate(gold) if c["explicit_conflict"] or "different_side" in c["relations"].values()}
        fixed=[(i,v) for i,v in revised if i not in warnings]
        options=candidates(query,fixed,corpus,profile)
        calls=[]
        def call(prompt,grammar):
            calls.append(prompt==prompt_for(query,options))
            return llm.select(prompt,grammar)
        def evaluate(selector):
            model=N(select=call) if selector=="qwen" else None
            start=perf_counter()
            output=comparison(query,"hybrid",engine,corpus,model,profile,review=review,selector=selector)
            lookup={(c.id,p.id):p.text for c in corpus.cases for p in c.evidence}
            cs=output["citations"]
            links=[(c["evidence_id"],t) for c in cs for t in c["matched_terms"]]
            supported=[(p,t) for p,t in links if t in expected.get(p,[])]
            return {"state":output["state"],"options":len(options),"citations":[
                        {"passage":c["evidence_id"],"terms":c["matched_terms"]} for c in cs],
                    "source_identity":sum(lookup.get((c["case_id"],c["evidence_id"]))==c["text"] for c in cs),
                    "selected":len(cs),"eligible_selected":sum(c["evidence_id"] in expected for c in cs),
                    "links":len(links),"supported_links":len(supported),
                    "covered":len({t for _,t in supported}),"available":len({t for terms in expected.values() for t in terms}),
                    "wrong_links":[[p,t] for p,t in links if t not in expected.get(p,[])],
                    "seconds":round(perf_counter()-start,4)}
        rule=evaluate("rules")
        ai=evaluate("qwen")
        require(all(calls) and len(calls)<=1,"Qwen option mismatch")
        rows={"id":s["id"],"answerable":bool(positives),"align":alignment,
              "warning_tp":len(set(warnings)&conflicted),"warning_fp":len(set(warnings)-conflicted),
              "warning_fn":len(conflicted-set(warnings)),"warning_gold":len(conflicted),
              "initial_top":None if not initial else gold[initial[0][0]]["id"],
              "reviewed_top":None if not revised else gold[revised[0][0]]["id"],
              "original_hit1":bool(initial and initial[0][0] in positives),
              "reviewed_hit1":bool(revised and revised[0][0] in positives),
              "original_conflict1":bool(initial and initial[0][0] in all_conflicts),
              "reviewed_conflict1":bool(revised and revised[0][0] in all_conflicts),
              "model_called":bool(calls),"rules":rule,"qwen":ai}
        results.append(rows)
        print("Context",s["id"],"done",flush=True)
    summary={}
    for selector in ("rules","qwen"):
        totals={k:sum(r[selector][k] for r in results) for k in
                ("selected","eligible_selected","links","supported_links","source_identity","covered","available")}
        totals.update(answerable_with_supported_link=sum(r["answerable"] and r[selector]["covered"]>0 for r in results),
                      correct_abstention=sum(not r["answerable"] and r[selector]["state"]=="abstained" for r in results),
                      false_answer=sum(not r["answerable"] and r[selector]["state"]=="grounded" for r in results),
                      unsupported_abstention=sum(r["answerable"] and r[selector]["state"]=="abstained" for r in results),
                      unavailable=sum(r[selector]["state"]=="unavailable" for r in results))
        summary[selector]=totals
    aligned=[a for r in results for a in r["align"]]
    return {"protocol":plan["version"],"source_sha256":source_hash(SOURCE),"n":len(results),
            "answerable":sum(r["answerable"] for r in results),
            "alignment":{"correct":sum(a["gold"]==a["actual"] for a in aligned),"total":len(aligned),
                         "missing":sum(a["actual"]=="missing_feature" for a in aligned),
                         "confusion":dict(Counter(a["gold"]+" -> "+a["actual"] for a in aligned))},
            "review":{name:sum(r[name] for r in results) for name in
                      ("warning_tp","warning_fp","warning_fn","warning_gold","original_hit1","reviewed_hit1",
                       "original_conflict1","reviewed_conflict1")},
            "model_calls":sum(r["model_called"] for r in results),"summary":summary,"rows":results}

if __name__=="__main__":
    out=ROOT/"data/f1/f5-test-v1/context.json"
    require(not out.exists(),"Context challenge already scored")
    value=run()
    from scripts.f3a import save
    save(out,value)
