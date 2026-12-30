"""Authored private development contrasts, not the frozen F5 benchmark."""
import json
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[1]

def evaluate():
    from apps.api.private_workspace import PrivateWorkspace, ImportInput
    from apps.api.semantic import DenseIndex
    from apps.api.rag import comparison
    scenarios=json.loads((ROOT/"evaluation/f6b-development.json").read_text())["scenarios"]
    model=DenseIndex(["index initialization"])
    totals={method:dict(eligible=0,retrieved_eligible=0,withheld_ineligible=0,ineligible=0,correct_abstentions=0,unsupported_scenarios=0,first_eligible=0,answerable=0,valid_links=0,emitted_links=0,available_links=0,covered_links=0,canonical=0,citations=0) for method in ("bm25","semantic","hybrid")}
    details=[]
    for scenario in scenarios:
        store=PrivateWorkspace(model)
        result=store.add(ImportInput(revision=store.revision,fictional_only=True,files=[
            {"name":r["id"]+".txt","text":r["text"]} for r in scenario["reports"]]))
        expected={r["id"]:r for r in scenario["reports"]}
        positives={r["id"] for r in scenario["reports"] if r["eligible"]}
        available={(r["id"],link) for r in scenario["reports"] for link in r["links"]}
        for method,agg in totals.items():
            start=time.perf_counter()
            ranked,effective,_=store.engine.search(scenario["query"],method)
            ranked,_=store.review.apply(scenario["query"],ranked,effective)
            titles=[store.corpus.cases[i].title for i,_ in ranked[:8]]
            output=comparison(scenario["query"], method, store.engine,store.corpus,None,review=store.review,selector="rules")
            cases={c.id:c for c in store.corpus.cases}
            links=set()
            for cite in output["citations"]:
                case=cases[cite["case_id"]]
                agg["citations"]+=1
                agg["canonical"]+=int(any(p.id==cite["evidence_id"] and p.text==cite["text"] for p in case.evidence))
                for term in cite["matched_terms"]:
                    links.add((case.title,term))
            # Coverage selector deliberately minimizes repeated findings across reports:
            # distinct concept coverage is not a per-report recall requirement.
            distinct={term for _,term in available}
            covered={term for _,term in links & available}
            agg["eligible"]+=len(positives)
            agg["retrieved_eligible"]+=len(set(titles)&positives)
            agg["ineligible"]+=len(expected)-len(positives)
            agg["withheld_ineligible"]+=len((set(expected)-positives)-set(titles))
            agg["answerable"]+=bool(positives)
            agg["first_eligible"]+=bool(titles and titles[0] in positives)
            agg["unsupported_scenarios"]+=not positives
            agg["correct_abstentions"]+=not positives and output["state"]=="abstained"
            agg["available_links"]+=len(distinct)
            agg["covered_links"]+=len(covered)
            agg["emitted_links"]+=len(links)
            agg["valid_links"]+=len(links & available)
            details.append(dict(scenario=scenario["id"],method=method,ranked=titles,state=output["state"],links=sorted(links),elapsed_ms=round((time.perf_counter()-start)*1000,2)))
    return {"totals":totals,"details":details}

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(__doc__)
    p.add_argument("--output",required=True,type=Path)
    args=p.parse_args()
    # Actual local inference. Linux evaluation sandbox; not a Windows app restriction.
    from scripts.f5_protocol import offline_linux
    offline_linux()
    result=evaluate()
    args.output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result["totals"],indent=2))
