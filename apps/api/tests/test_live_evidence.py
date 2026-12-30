import time
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from apps.api import main
from apps.api.live import LiveService, ProviderError, concepts
from apps.api.live_evidence import acquire, live_comparison, Hold, CCBY
from apps.api.tests.test_live import Fake

RECORD={"pmid":"11","pmcid":"PMC11","doi":"10.1234/shared","journal":"Journal","year":"2024"}
CONSENT="Written informed consent was obtained from the patient for publication of this case report."
PARA="A 55-year-old adult presented to hospital. The patient experienced syncope and aortic stenosis. The patient had an address on file."
FLAGS={"pmc-prop-open-access":"yes","pmc-status-live":"yes","pmc-status-embargo":"no",
       "pmc-prop-legally-suppressed":"no","pmc-status-released":"yes","pmc-prop-preprint":"no","pmc-prop-manuscript":"no"}

def oai(prefix="pmc", *, consent=CONSENT, paragraph=PARA, license_url=CCBY, pmid="11", pmcid="PMC11", flags=None, notice="", article_type="case-report", heading="Case presentation", header_status="", copyright_notice="Copyright test authors"):
    custom="".join(f"<custom-meta><meta-name>{k}</meta-name><meta-value>{v}</meta-value></custom-meta>" for k,v in (FLAGS if flags is None else flags).items())
    body=f"<body><sec><title>{heading}</title><p>{paragraph}</p></sec></body><back><sec><title>Consent for publication</title><p>{consent}</p></sec></back>" if prefix=="pmc" else ""
    return f'''<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><GetRecord><record><header {header_status}><identifier>oai:pubmedcentral.nih.gov:11</identifier></header><metadata><article xmlns="https://jats.nlm.nih.gov/ns/archiving/1.4/" article-type="{article_type}" xml:lang="en"><front><article-meta><article-id pub-id-type="pmid">{pmid}</article-id><article-id pub-id-type="pmcid">{pmcid}</article-id><article-id pub-id-type="doi">10.1234/shared</article-id><title-group><article-title>Syncope and aortic stenosis in a case report</article-title></title-group><contrib-group><contrib contrib-type="author"><name><surname>Author</surname><given-names>A</given-names></name></contrib></contrib-group><permissions><copyright-statement>{copyright_notice}</copyright-statement><license xmlns:xlink="http://www.w3.org/1999/xlink" xlink:href="{license_url}"><license-p>Article license</license-p></license></permissions>{notice}<custom-meta-group>{custom}</custom-meta-group></article-meta></front>{body}</article></metadata></record></GetRecord></OAI-PMH>'''.encode()

class EvidenceTransport(Fake):
    def __init__(self, front=None, full=None, failure=None):
        super().__init__()
        self.front=front if front is not None else oai("pmc_fm")
        self.full=full if full is not None else oai()
        self.xml_calls=[]
        self.xml_failure=failure
    def get_pmc(self, pmcid, prefix, deadline):
        self.xml_calls.append((pmcid,prefix))
        if self.xml_failure==prefix:
            raise ProviderError("timeout")
        return self.front if prefix=="pmc_fm" else self.full

class Selector:
    def __init__(self, value="A"):
        self.value=value;self.calls=0
    def select(self,prompt,grammar):
        self.calls+=1; self.prompt=prompt
        return self.value

def service(transport):
    svc=LiveService(transport)
    svc.snapshot=("a"*32,time.monotonic()+900,concepts("syncope, aortic stenosis"),"bm25",(RECORD,))
    return svc

class LiveEvidenceTests(unittest.TestCase):
    def test_grounded_exact_excerpt_and_provenance(self):
        t=EvidenceTransport();llm=Selector()
        r=live_comparison(service(t),"a"*32,["11"],None,llm)
        self.assertEqual(r["state"],"grounded")
        self.assertEqual(t.xml_calls,[("PMC11","pmc_fm"),("PMC11","pmc")])
        self.assertEqual(llm.calls,1)
        self.assertEqual(r["citations"][0]["text"],"The patient experienced syncope and aortic stenosis.")
        self.assertEqual(r["citations"][0]["source"]["license_url"],CCBY)
        self.assertEqual(r["citations"][0]["locator"],"body/sec[1]/p[1]")
        self.assertNotIn("55-year",llm.prompt)
        self.assertNotIn("address on file",str(r))
        self.assertEqual(len(r["observations"]),1)

    def test_front_gate_no_fulltext_on_unsupported_rights_or_identity(self):
        inputs=[
            (oai("pmc_fm",license_url="https://creativecommons.org/licenses/by-nc/4.0/"),"license_not_cc_by_4"),
            (oai("pmc_fm",pmid="12"),"identity_mismatch"),
            (oai("pmc_fm",flags={**FLAGS,"pmc-prop-preprint":"yes"}),"oa_status_unverified"),
            (oai("pmc_fm",notice='<related-article related-article-type="retracted-article"/>'),"publication_notice_or_series"),
            (oai("pmc_fm",header_status='status="deleted"'),"identity_mismatch"),
            (oai("pmc_fm",copyright_notice=""),"attribution_incomplete"),
        ]
        for front,code in inputs:
            with self.subTest(code=code):
                t=EvidenceTransport(front=front)
                r=live_comparison(service(t),"a"*32,["11"],None,Selector())
                self.assertEqual(r["dispositions"][0]["state"],code)
                self.assertEqual(len(t.xml_calls),1)
                self.assertEqual(r["citations"],[])

    def test_fulltext_fail_closed(self):
        cases=[
            (oai(pmid="12"),"identity_mismatch"),
            (oai(license_url="https://creativecommons.org/licenses/by-nc/4.0/"),"license_not_cc_by_4"),
            (oai(copyright_notice="Changed copyright"),"source_changed"),
            (oai(consent="Ethics approval was waived."),"publication_consent_unverified"),
            (oai(consent="Written consent was obtained from the patient's guardian for publication."),"publication_consent_unverified"),
            (oai(consent="Written consent was obtained from the patient's husband for publication."),"publication_consent_unverified"),
            (oai(paragraph=PARA.replace("55-year","15-year")),"adult_scope_or_privacy_unverified"),
            (oai(heading="Case series"),"unsupported_case_structure"),
            (oai(paragraph="A 55-year-old adult attended. The patient had no useful information."),"no_minimized_matching_observations"),
            (b'<!DOCTYPE article [<!ENTITY x "bad">]><article>&x;</article>',"invalid_source")
        ]
        for full,code in cases:
            with self.subTest(code=code):
                t=EvidenceTransport(full=full);llm=Selector()
                r=live_comparison(service(t),"a"*32,["11"],None,llm)
                self.assertEqual(r["dispositions"][0]["state"],code)
                self.assertEqual(r["citations"],[])
                self.assertEqual(r["observations"],[])
                self.assertEqual(llm.calls,0)

    def test_timeout_preserves_observations_of_other_report(self):
        class Partial(EvidenceTransport):
            def get_pmc(self, pmcid, prefix, deadline):
                if pmcid == "PMC12":
                    self.xml_calls.append((pmcid,prefix))
                    raise ProviderError("timeout")
                return super().get_pmc(pmcid,prefix,deadline)
        t=Partial();llm=Selector();svc=service(t)
        svc.snapshot=(*svc.snapshot[:4],(RECORD,{**RECORD,"pmid":"12","pmcid":"PMC12","doi":"10.1234/other"}))
        r=live_comparison(svc,"a"*32,["11","12"],None,llm)
        self.assertEqual([d["state"] for d in r["dispositions"]],["screened","timeout"])
        self.assertEqual(r["state"],"grounded")
        self.assertEqual(r["citations"][0]["case_id"],"PMC11")
        self.assertEqual(llm.calls,1)
        self.assertEqual(len(t.xml_calls),3)

    def test_unavailable_or_invalid_local_ai_never_invents_citations(self):
        for llm in (None,Selector("A,FAKE"),Selector("NONE")):
            with self.subTest(llm=llm):
                r=live_comparison(service(EvidenceTransport()),"a"*32,["11"],None,llm)
                self.assertIn(r["state"],("abstained","unavailable"))
                self.assertEqual(r["citations"],[])
                self.assertEqual(len(r["observations"]),1)

    def test_only_current_server_bound_discovery_selection(self):
        t=EvidenceTransport();svc=service(t)
        for token,ids,code in (("b"*32,["11"],"expired"),("a"*32,["22"],"invalid_selection"),("a"*32,["11","11"],"invalid_selection")):
            with self.subTest(code=code),self.assertRaises(ProviderError) as exc:
                live_comparison(svc,token,ids,None,None)
            self.assertEqual(exc.exception.code,code)
        self.assertEqual(t.xml_calls,[])
        svc.snapshot=("a"*32,time.monotonic()-1,(), "bm25",(RECORD,))
        with self.assertRaises(ProviderError): live_comparison(svc,"a"*32,["11"],None,None)
        self.assertIsNone(svc.snapshot)

    def test_api_confirmations_disabled_mode_and_snapshot(self):
        t=EvidenceTransport();svc=service(t)
        request={"search_id":"a"*32,"pmids":["11"],"preview_ok":True}
        with TestClient(main.app,client=("127.0.0.1",12345)) as client:
            self.assertEqual(client.post("/api/live/compare",json=request).status_code,403)
            with patch.object(main,"live_enabled",True),patch.object(main,"live_service",svc),patch.object(main,"llm",Selector()):
                self.assertEqual(client.post("/api/live/compare",json={**request,"preview_ok":False}).status_code,422)
                self.assertEqual(client.post("/api/live/compare",json={**request,"pmids":["11"],"raw":"forged"}).status_code,422)
                self.assertEqual(client.post("/api/live/compare",json={**request,"pmids":["22"]}).status_code,422)
                self.assertEqual(t.xml_calls,[])
                r=client.post("/api/live/compare",json=request)
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.json()["state"],"grounded")
                self.assertEqual(r.headers["cache-control"],"no-store")
                n=len(t.xml_calls)
                self.assertEqual(client.post("/api/search",json={"query":"fever","fictional_only":True}).status_code,200)
                self.assertEqual(len(t.xml_calls),n)
