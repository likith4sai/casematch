"""Small synthetic contrasts with BGE and a replay of existing v2 development orders."""
import json
from time import perf_counter
from types import SimpleNamespace as N

from apps.api.corpus import load_literature, EXPANDED_LITERATURE_ROOT
from apps.api.offline_review import OfflineReview
from apps.api.retrieval import RetrievalEngine
from apps.api.semantic import DenseIndex
from scripts.f3a import ROOT, require, digest, source_hash


def pilot():
    root = ROOT/"data/casematch-evaluation-v2"
    path = root/"queries.json"
    archive = root/"results.json"
    require(digest(path) == "912ad1ec606613924f3d88e4dbbf73b1bfd9338cc019d5ededc77c53878feefd",
            "Different v2 queries")
    require(digest(archive) == "42660ffbe20f82988078be324f0d51f4e31d673d8304ee27c44bc1dd6b0bfa08"
            and digest(EXPANDED_LITERATURE_ROOT/"manifest.json") ==
            "0df0198802280286d2e395c2bad3df5c13928605f188836bab7994e3c61d9410", "Changed pilot")
    corpus = load_literature(EXPANDED_LITERATURE_ROOT)
    review = OfflineReview(corpus)
    ids = [c.id for c in corpus.cases]
    queries = [q for q in json.loads(path.read_bytes())["queries"] if q["split"] == "development"]
    rows = json.loads(archive.read_bytes())["development_rows"]
    require(len(rows) == len(queries) == 6, "Wrong pilot")
    ranks = {"baseline":[], "reviewed":[]}
    for q, row in zip(queries, rows):
        require((q["id"], q["target"]) == (row["id"], row["target"]), "Pilot ID mismatch")
        order = row["ranked_ids"]["hybrid_original"]
        require(sorted(order) == sorted(ids), "Pilot corpus mismatch")
        base = [(ids.index(k), 0.) for k in order]
        new, _ = review.apply(q["query"], base, "hybrid")
        for name, ranking in zip(ranks, [base, new]):
            ranks[name].append([ids[i] for i,_ in ranking].index(q["target"])+1)
    return {key:{"hit1":rs.count(1)/len(rs), "mrr5":sum(1/r for r in rs if r<=5)/len(rs)}
            for key, rs in ranks.items()}


def run():
    import onnxruntime as ort
    ort.disable_telemetry_events()
    source = ROOT/"evaluation/f3b-context.json"
    pairs = json.loads(source.read_bytes())["pairs"]
    docs = [f"{anchor}. {prefix}{wording}." for anchor, _, wording in pairs
            for prefix in ("The patient reported ", "The patient denied ")]
    dense = DenseIndex(docs)
    errors = {"original":0,"reviewed":0}
    detected = false_alarms = 0
    overhead = []
    for n, (anchor, concept, _) in enumerate(pairs):
        cases = docs[2*n:2*n+2]
        review = OfflineReview(N(cases=[N(evidence=[N(id=str(j),text=t)]) for j,t in enumerate(cases)]))
        for target, prefix in enumerate(("", "No ")):
            query = f"{anchor}. {prefix}{concept}."
            # Same two document vectors for both arms. Restrict dense ranks before fusion.
            order = [(i-2*n,s) for i,s in dense.rank(query) if i//2 == n]
            engine = RetrievalEngine(cases, N(rank=lambda _: order), hybrid_guard=True)
            initial, effective, _ = engine.search(query,"hybrid")
            require(effective == "hybrid" and len(initial)==2, "Missing hybrid result")
            start = perf_counter()
            revised, warnings = review.apply(query,initial,effective)
            overhead.append(1000*(perf_counter()-start))
            errors["original"] += initial[0][0] != target
            errors["reviewed"] += revised[0][0] != target
            detected += (1-target) in warnings
            false_alarms += target in warnings
    return {"queries": len(overhead), "conflict_first":errors, "opposites_flagged":detected,
            "compatible_flagged":false_alarms, "pair_review_mean_ms":round(sum(overhead)/len(overhead),4),
            "source_sha256":source_hash(source), "v2_n":6,"pilot":pilot()}


if __name__ == "__main__":
    print(json.dumps(run(),indent=2))
