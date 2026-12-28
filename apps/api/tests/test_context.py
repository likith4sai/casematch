import json
import unittest
from pathlib import Path
from types import SimpleNamespace as N
from apps.api.context import query_context, inspect, rerank
from apps.api.live_evidence import excerpts, live_comparison
from apps.api.retrieval import RetrievalEngine
from apps.api.rag import candidates, comparison
from apps.api.tests.test_live_evidence import EvidenceTransport, Selector, service, oai

class ContextTests(unittest.TestCase):
    def match(self, query, text, groups=None):
        return inspect(query_context(query,groups),text)

    def test_historical_and_other_experiencer_not_support(self):
        q="hearing loss, vertigo"
        self.assertFalse(self.match(q,"The patient had no history of hearing impairment.").matched)
        self.assertFalse(self.match(q,"The patient had prior vertigo.").matched)
        self.assertFalse(self.match(q,"The patient's father reported vertigo.").matched)
        self.assertEqual(self.match(q,"The patient had no history of hearing impairment but developed vertigo.").matched,("vertigo",))

    def test_clause_scope_and_post_negation(self):
        q="chest pain, dyspnea"
        m=self.match(q,"Chest pain and shortness of breath were specifically absent.")
        self.assertEqual(set(m.conflicts),{"chest pain","dyspnea"})
        self.assertFalse(m.matched)
        m=self.match(q,"The patient denied chest pain but experienced dyspnea.")
        self.assertEqual(m.matched,("dyspnea",))
        self.assertIn("chest pain",m.conflicts)
        self.assertEqual(self.match(q,"The patient experienced chest pain without dyspnea.").conflicts,("dyspnea",))
        self.assertEqual(self.match(q,"The patient experienced chest pain. The patient denied chest pain.").conflicts,("chest pain",))

    def test_negative_query_requires_explicit_negative_finding(self):
        p=query_context("no fever; cough",["no fever","cough"])
        self.assertEqual(set(inspect(p,"The patient denied fever but reported cough.").matched),{"no fever","cough"})
        self.assertNotIn("no fever",inspect(p,"The patient developed cough.").matched)
        self.assertFalse(inspect(query_context("no fever"),"The patient had no history of fever.").matched)
        self.assertIn("no fever",inspect(p,"The patient reported fever.").conflicts)
        self.assertFalse(self.match("no fever","The patient had not only fever but also cough.").matched)

    def test_uncertainty_and_double_negation(self):
        for text in ("The patient had suspected vertigo.","The patient had possible vertigo.",
                     "Vertigo could not be ruled out.","The patient could not rule out vertigo.",
                     "The patient was not without vertigo."):
            with self.subTest(text=text):
                self.assertFalse(self.match("vertigo",text).matched)
                self.assertFalse(self.match("no vertigo",text).matched)

    def test_phrase_matching_not_substring(self):
        self.assertFalse(self.match("hearing loss","The patient experienced loss of consciousness.").matched)
        self.assertFalse(self.match("productive cough","The patient described nonproductive cough.").matched)
        self.assertEqual(self.match("dyspnea","The patient reported shortness of breath.").matched,("dyspnea",))
        self.assertFalse(self.match("syncope","The patient had near fainting.").matched)
        self.assertEqual(self.match("target lesions","The patient developed target lesions.",["target lesions"]).matched,("target lesions",))
        self.assertFalse(self.match("target lesions","The patient had lesions.",["target lesions"]).matched)

    def test_extraction_filters_before_model(self):
        query="hearing loss; vertigo; vertebral artery dissection"
        profile=query_context(query,query.split("; "))
        paras=[("body/sec[1]/p[1]","The patient had no history of hearing impairment. The patient experienced vertigo and imbalance. The patient had suspected vertebral artery dissection.")]
        p=excerpts(paras,query,"PMC11",profile)
        self.assertEqual([row.text for row in p],["The patient experienced vertigo and imbalance."])

    def test_live_gate_blocks_negative_and_history_even_with_hostile_selector(self):
        text="A 55-year-old adult presented to hospital. The patient had no history of syncope. The patient denied aortic stenosis."
        t=EvidenceTransport(full=oai(paragraph=text));llm=Selector("A")
        r=live_comparison(service(t),"a"*32,["11"],None,llm)
        self.assertEqual(r["state"],"abstained")
        self.assertEqual(r["citations"],[])
        self.assertEqual(llm.calls,0)
        self.assertEqual(r["dispositions"][0]["state"],"no_minimized_matching_observations")

    def test_full_coverage_prioritized_and_partial_case_retained(self):
        def case(id,text):
            return N(id=id,title=id,source=None,evidence=[N(id=id,text=text,section="Synthetic",locator=None)])
        q="hearing loss; vertigo"
        cases=[case("neg","The patient denied hearing loss and vertigo."),
               case("partial","The patient experienced vertigo."),
               case("full","The patient developed hearing impairment and vertigo.")]
        pool=N(cases=cases,release_id="test",kind="fictional")
        options=candidates(q,[(0,1),(1,.9),(2,.8)],pool)
        self.assertEqual([c.id for c,_,_ in options.values()],["full","partial"])
        engine=RetrievalEngine([c.evidence[0].text for c in cases])
        actual=comparison(q,"bm25",engine,pool,Selector("A"))
        self.assertEqual(actual["citations"][0]["case_id"],"full")

    def test_contextual_ranking_only_opt_in_and_synonym_guard(self):
        class Dense:
            def rank(self,q):return [(0,.9),(1,.8)]
        docs=["The patient denied dyspnea.","The patient experienced breathlessness."]
        base=RetrievalEngine(docs,Dense())
        adjusted=RetrievalEngine(docs,Dense(),context_documents=docs)
        self.assertEqual(base.search("dyspnea","hybrid")[0][0][0],0)
        self.assertEqual(adjusted.search("dyspnea","hybrid")[0][0][0],1)
        for m in ("bm25","semantic"):
            self.assertEqual(base.search("dyspnea",m),adjusted.search("dyspnea",m))
        synonym_docs=["The patient experienced breathlessness.","The patient had vertigo."]
        e=RetrievalEngine(synonym_docs,Dense(),hybrid_guard=True,context_documents=synonym_docs)
        self.assertTrue(e.search("shortness of breath","hybrid")[0])

    def test_benchmark_structure(self):
        path=Path(__file__).resolve().parents[3]/"evaluation/context_benchmark.json"
        q=json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(len(q["scenarios"]),12)
        self.assertEqual(sum(len(s["passages"]) for s in q["scenarios"]),60)
        self.assertEqual(len({s["id"] for s in q["scenarios"]}),12)
        self.assertTrue(all(p["grade"] in (0,1,2) for s in q["scenarios"] for p in s["passages"]))
