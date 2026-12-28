import unittest
import xml.etree.ElementTree as ET
from apps.api.retrieval import RetrievalEngine, terminology_tokens
from scripts.screen_literature_v2 import scoped_article_license, screen, CCBY
from scripts.evaluate_retrieval_v2 import select

LICENSE_BODY = """<license xmlns:xlink="http://www.w3.org/1999/xlink"><license-p>This article is licensed under a Creative Commons Attribution 4.0 International License (<ext-link xlink:href="https://creativecommons.org/licenses/by/4.0/">http://creativecommons.org/licenses/by/4.0/</ext-link>). The Creative Commons Public Domain Dedication waiver (<ext-link xlink:href="https://creativecommons.org/publicdomain/zero/1.0/">http://creativecommons.org/publicdomain/zero/1.0/</ext-link>) applies to the data made available in this article.</license-p></license>"""

def synthetic_xml(consent, license_body=LICENSE_BODY):
    return f"""<article article-type="case-report"><front><article-meta><article-id pub-id-type="pmcid">PMC12345</article-id><article-id pub-id-type="pmid">12345</article-id><article-id pub-id-type="doi">10.1186/test</article-id><permissions>{license_body}</permissions></article-meta></front><body><sec><title>Case presentation</title><p>Synthetic text only.</p></sec></body><back><sec><title>Consent for publication</title><p>{consent}</p></sec></back></article>""".encode()

META={"pmcid":"PMC12345","pmid":"12345","source":"MED","isOpenAccess":"Y","license":"cc by","pubTypeList":{"pubType":["Case Reports"]},"doi":"10.1186/test"}

class Phase4ATests(unittest.TestCase):
    def test_data_waiver_does_not_override_article_license(self):
        meta=ET.fromstring("<article-meta><permissions>"+LICENSE_BODY+"</permissions></article-meta>")
        self.assertEqual(scoped_article_license(meta),CCBY)
        ambiguous=LICENSE_BODY.replace("applies to the data made available in this article","applies to the article")
        self.assertIsNone(scoped_article_license(ET.fromstring("<article-meta><permissions>"+ambiguous+"</permissions></article-meta>")))
        restricted=LICENSE_BODY.replace("/licenses/by/","/licenses/by-nc-nd/")
        self.assertIsNone(scoped_article_license(ET.fromstring("<article-meta><permissions>"+restricted+"</permissions></article-meta>")))

    def test_screen_only_candidates_and_status_identity(self):
        raw=synthetic_xml("Written informed consent was obtained from the patient.")
        self.assertEqual(screen(META,raw)["state"],"candidate")
        self.assertEqual(screen({**META,"commentCorrectionList":{"commentCorrection":[{"type":"Correction"}]}},raw)["state"],"rejected")
        self.assertEqual(screen({**META,"pmid":"99999"},raw)["reason"],"article_identity_mismatch")
        self.assertEqual(screen(META,synthetic_xml("Written informed consent was obtained from the next of kin."))["reason"],"representative_or_ambiguous_consent")

    def test_hybrid_guard_preserves_semantic_only_exploration(self):
        class Dense:
            def rank(self,query):return [(1,0.9),(0,0.1)]
        e=RetrievalEngine(["fever cough","dyspnea"],Dense(),hybrid_guard=True)
        ranked,effective,warning=e.search("unrelatedxylophone","hybrid")
        self.assertEqual(ranked,[])
        self.assertEqual(effective,"hybrid")
        self.assertIn("No keyword overlap",warning)
        self.assertEqual(len(e.search("unrelatedxylophone","semantic")[0]),2)
        self.assertEqual(e.search("fever","hybrid")[0][0][0],0)

    def test_terminology_candidate_and_development_tie(self):
        self.assertEqual(terminology_tokens("shortness of breath and fainting"),["dyspnea","syncope"])
        scores={"hit_at_1":1.0,"mrr_at_5":1.0}
        self.assertEqual(select({"hybrid_original":scores,"hybrid_terminology":scores}),"hybrid_original")

    def test_generic_imaging_overlap_cannot_qualify_comparison(self):
        from types import SimpleNamespace as N
        from apps.api.rag import candidates
        good=N(id="FIC-001",evidence=[N(id="FIC-001-E1",text="Facial paralysis and tongue deviation, focal MRI lesion.")])
        unrelated=N(id="FIC-002",evidence=[N(id="FIC-002-E1",text="Chest fat lesion evaluated with MRI.")])
        opts=candidates("Facial paralysis with tongue deviation and MRI lesion",[(0,1),(1,.5)],N(cases=[good,unrelated]))
        self.assertEqual([case.id for case,_,_ in opts.values()],["FIC-001"])
