"""Transient private literature preview; no automatic public-release approval.

Only server-bound discovery candidates are accepted. PMC OAI front matter is
screened before requesting reusable full text; the full document is re-screened.
Source sentences are conservative, bounded excerpts, not generated medical facts.
"""
from dataclasses import dataclass
import hashlib
import re
import time
from types import SimpleNamespace

from pipelines.acquisition.f1_pilot import safe_xml, normalized_text, AcquisitionError
from pipelines.extraction import clinical_sections as ext
from scripts.screen_literature_v2 import scoped_article_license, CCBY
from .live import ProviderError, DynamicDense, valid_id, PMC, ID, doi_id
from .corpus import Evidence
from .retrieval import RetrievalEngine
from .rag import comparison
from .alignment import align, features_by_name
from .context import query_context, inspect

MAX_ARTICLES = 2
MAX_PASSAGES = 3
ACQUISITION_DEADLINE = 52.0
OAI = "{http://www.openarchives.org/OAI/2.0/}"
JATS = re.compile(r"^\{https://jats\.nlm\.nih\.gov/ns/archiving/1\.[0-9]+/\}")
AGE = re.compile(r"\b(\d{1,3})\s*(?:[-– ]\s*)?(?:year[s]?\s*[-– ]\s*old|years?\s+of\s+age)\b", re.I)
SENSITIVE = re.compile(r"\b(?:child|children|infant|neonat\w*|adolescent|pediatric|paediatric|pregnan\w*|HIV|AIDS|sexual\w*|abuse|suicid\w*|psychiatr\w*|incarcerat\w*|genetic testing|rape|deceased|autopsy)\b", re.I)
REPRESENTATIVE = re.compile(r"\b(?:not|waiv\w*|exempt\w*|parent\w*|guardian|representative|next of kin|family|relative|spouse|husband|wife|partner|son|daughter|brother|sister|proxy|deceased)\b", re.I)
UNSAFE_EXCERPT = re.compile(r"\b(?:name|named|born|address|hospital|clinic|occupation|employed|married|wife|husband|daughter|son|mother|father|family|race|ethnic\w*|citizen|year[s]?[- ]old|age[d]?|man|woman|male|female|boy|girl|prescrib\w*|recommend\w*|should|must|dosage|dose|mg|mcg|medication|administer\w*|treat\w*|therap\w*|surg\w*|operat\w*|discharg\w*|died|death|diagnos\w*|fig(?:ure)?|table|supplement\w*|copyright|permission|reproduc\w*|adapted|courtesy)\b", re.I)
NOTICE = re.compile(r"retract|correct|errat|corrigendum|concern|preprint|withdraw", re.I)

class Hold(Exception):
    """Fixed reason code, never input content."""


def require(condition, code):
    if not condition:
        raise Hold(code)


def unwrap(raw, pmcid):
    try:
        root = safe_xml(raw)
        require(root.tag == OAI + "OAI-PMH", "invalid_source")
        require(root.find(OAI + "error") is None, "source_not_available")
        records = root.findall(f"{OAI}GetRecord/{OAI}record")
        require(len(records) == 1, "identity_mismatch")
        header = records[0].find(OAI + "header")
        require(header is not None and not header.get("status") and
                normalized_text(header.find(OAI + "identifier")) == "oai:pubmedcentral.nih.gov:" + pmcid[3:], "identity_mismatch")
        metadata = records[0].find(OAI + "metadata")
        require(metadata is not None and len(metadata) == 1, "invalid_source")
        article = metadata[0]
        # OAI JATS is namespace-qualified; normalize only the expected JATS family.
        for node in article.iter():
            node.tag = JATS.sub("", node.tag)
        require(article.tag == "article", "invalid_source")
        return article
    except (AcquisitionError, ValueError, RecursionError):
        raise Hold("invalid_source") from None


def screen_front(article, record):
    meta = article.find("./front/article-meta")
    require(meta is not None and article.get("article-type") == "case-report" and ext._english(article.get(ext.XML_LANG)), "unsupported_case_structure")
    for key, expected in (("pmcid", record["pmcid"]), ("pmid", record["pmid"]), ("doi", record["doi"])):
        values = {normalized_text(n).lower() for n in meta.findall("article-id") if n.get("pub-id-type") == key}
        require(expected and values == {expected.lower()}, "identity_mismatch")
    title = normalized_text(meta.find("./title-group/article-title"))
    require(title and not NOTICE.match(title) and not ext.SERIES.search(title)
            and not meta.findall(".//related-article"), "publication_notice_or_series")
    flags = {}
    for n in meta.findall("./custom-meta-group/custom-meta"):
        key, value = normalized_text(n.find("meta-name")), normalized_text(n.find("meta-value")).lower()
        require(key not in flags or flags[key] == value, "oa_status_unverified")
        flags[key] = value
    require(flags.get("pmc-prop-open-access") == "yes" and flags.get("pmc-status-live") == "yes"
            and flags.get("pmc-status-embargo") == "no" and flags.get("pmc-prop-legally-suppressed") == "no"
            and flags.get("pmc-prop-preprint") == "no"
            and flags.get("pmc-prop-manuscript") == "no" and flags.get("pmc-status-released") == "yes", "oa_status_unverified")
    require(scoped_article_license(meta) == CCBY and flags.get("pmc-license-ref", "cc by") == "cc by", "license_not_cc_by_4")
    authors = []
    for contrib in meta.findall("./contrib-group/contrib"):
        if contrib.get("contrib-type") == "author":
            name = contrib.find("name")
            if name is not None:
                author = " ".join(filter(None,[normalized_text(name.find("given-names")),normalized_text(name.find("surname"))]))
                if author:
                    authors.append(author)
    copyright_notice = normalized_text(meta.find("./permissions/copyright-statement"))
    require(bool(authors) and len(authors) <= 100 and all(len(a)<=200 for a in authors) and len(title) <= 700 and len(copyright_notice) <= 500 and copyright_notice, "attribution_incomplete")
    version = tuple(normalized_text(n) for n in meta.findall("article-id") if n.get("pub-id-type") == "pmcid-ver")
    return title, tuple(authors), copyright_notice, version


def case_paragraphs(article):
    body = article.find("./body")
    require(body is not None, "full_text_unavailable")
    sections = list(ext._sections(body, "body", body.get(ext.XML_LANG, article.get(ext.XML_LANG))))
    require(not any(ext._multi_section(s) for s in sections), "unsupported_case_structure")
    roots = []
    for sec in sections:
        if ext._case_rule(sec, True) and not any(sec.path.startswith(r.path + "/") for r in roots):
            roots.append(sec)
    require(len(roots) == 1 and ext._english(roots[0].language), "unsupported_case_structure")
    sec = roots[0]
    # Restrict to direct case paragraphs; don't use discussion, treatment
    # subsections, references, media, tables, captions or embedded materials.
    paras = []
    for i, p in enumerate(sec.node.findall("./p"), 1):
        if p.findall(".//ext-link") or p.findall(".//permissions") or p.findall(".//attrib"):
            continue
        text = " ".join(ext._inline(p, sec.language).split())
        if text:
            paras.append((f"{sec.path}/p[{i}]", text))
    require(paras, "unsupported_case_structure")
    all_case = " ".join(p for _, p in paras)
    ages = [int(x) for x in AGE.findall(all_case)]
    require(bool(ages) and len(set(ages)) == 1 and 18 <= ages[0] <= 100
            and not SENSITIVE.search(all_case), "adult_scope_or_privacy_unverified")
    # Direct written publication consent, not waiver or representative consent.
    possible = article.findall("./back//p") + article.findall("./body//sec/p")
    consent = False
    for p in possible:
        t = normalized_text(p)
        if len(t) <= 1000 and re.search(r"\b(?:written|signed)\b", t, re.I) and re.search(r"\bconsent\b", t, re.I) and re.search(r"\b(?:publication|publish|published)\b", t, re.I):
            if REPRESENTATIVE.search(t):
                raise Hold("publication_consent_unverified")
            if re.search(r"\b(?:from|by) the patient\b|\bthe patient (?:provided|gave|signed|consented)\b", t, re.I) and re.search(r"\b(?:obtained|provided|gave|signed|given|consented)\b",t,re.I):
                consent = True
    require(consent, "publication_consent_unverified")
    return paras


def excerpts(paragraphs, query, pmcid, profile=None):
    profile = profile or query_context(query)
    candidates = []
    seen = set()
    for path, para in paragraphs:
        for sentence in re.split(r"(?<=[.!?])\s+", para):
            # Entire short source sentence, not reconstructed or generated.
            # No ages, dates, numerical values, proper-name-like tokens or
            # obvious privacy/context and treatment signals. Not anonymization.
            if (not 25 <= len(sentence) <= 280 or not sentence.endswith(".")
                or not re.fullmatch(r"[A-Za-z][A-Za-z ,;:'()\-./]+", sentence)
                or not re.match(r"^(?:The|He|She|There|On|In|At|A|An|Physical|Clinical|Chest|Lung|Blood|Examination|Imaging|Symptoms|Laboratory|Pulmonary|Cardiac|Further|Initial|Subsequent|Repeated|Computed|Magnetic|Electrocardiography|Echocardiography|Radiography|Ultrasound|No)\b", sentence)
                or re.search(r"\b[A-Z][a-z]+\b", sentence[1:])
                or any(w not in {"CT","MRI","ECG","EKG","EEG","PET","CBC"} for w in re.findall(r"\b[A-Z]{2,}\b", sentence))
                or UNSAFE_EXCERPT.search(sentence) or SENSITIVE.search(sentence)):
                continue
            match = inspect(profile, sentence)
            if not match.matched or match.conflicts or sentence in seen:
                continue
            # Require an observation-like verb and avoid fragments from abbreviations.
            if not re.search(r"\b(?:had|reported|presented|experienced|developed|showed|revealed|demonstrated|noted|observed|was|were|appeared|complained|confirmed|found)\b", sentence, re.I):
                continue
            seen.add(sentence)
            candidates.append((-match.specific, -match.weight, len(match.blocked), path, sentence))
    candidates.sort()
    return tuple(Evidence(id=f"{pmcid}-E{i}", section="Case presentation · source excerpt", text=text, locator=path)
                 for i, (_, _, _, path, text) in enumerate(candidates[:MAX_PASSAGES], 1))

@dataclass(frozen=True)
class LiveSource:
    fields: dict
    def model_dump(self):
        return self.fields.copy()


def acquire(record, transport, query, deadline, profile=None):
    pmcid = record["pmcid"]
    require(valid_id(pmcid, PMC) and valid_id(record["pmid"], ID) and doi_id(record["doi"]), "identity_unverified")
    front = unwrap(transport.get_pmc(pmcid, "pmc_fm", deadline), pmcid)
    attribution = screen_front(front, record)
    raw = transport.get_pmc(pmcid, "pmc", deadline)
    article = unwrap(raw, pmcid)
    require(screen_front(article, record) == attribution, "source_changed")
    paragraphs = case_paragraphs(article)
    evidence = excerpts(paragraphs, query, pmcid, profile)
    require(bool(evidence), "no_minimized_matching_observations")
    title, authors, copyright_notice, _ = attribution
    source = LiveSource({"pmcid":pmcid, "pmid":record["pmid"], "doi":record["doi"],
                         "article_title":title, "authors":list(authors), "journal":record["journal"], "year":record["year"],
                         "source_url":f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/",
                         "license_url":CCBY, "copyright_notice":copyright_notice,
                         "modification_notice":"Selected short source sentences; whitespace and inline citation markers may be normalized or omitted.",
                         "review_status":"automated_screen_only_human_review_pending",
                         "publication_status":"no_notice_in_checked_sources_not_independently_verified",
                         "retrieved_xml_sha256":hashlib.sha256(raw).hexdigest()})
    return SimpleNamespace(id=pmcid, title=title, evidence=evidence, source=source)


def live_comparison(service, search_id, pmids, dense, llm):
    if not service.admission.acquire(blocking=False):
        raise ProviderError("busy")
    try:
        snapshot = service.snapshot
        if not snapshot or snapshot[0] != search_id or time.monotonic() > snapshot[1]:
            if snapshot and time.monotonic() > snapshot[1]:
                service.snapshot = None
            raise ProviderError("expired")
        _, _, groups, method, records = snapshot
        selected = {r["pmid"]:r for r in records if r["pmid"] in pmids}
        if not 1 <= len(pmids) <= MAX_ARTICLES or len(set(pmids)) != len(pmids) or set(selected) != set(pmids):
            raise ProviderError("invalid_selection")
        query = "; ".join(groups)
        profile = query_context(query, groups)
        deadline = time.monotonic() + ACQUISITION_DEADLINE
        cases, dispositions = [], []
        for record in selected.values():
            try:
                case = acquire(record, service.transport, query, deadline, profile)
                cases.append(case)
                code = "screened"
            except (ProviderError, Hold, ext.ExtractionError) as exc:
                code = str(exc)
            except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
                code = "invalid_source"
            dispositions.append({"pmid":record["pmid"], "pmcid":record["pmcid"], "state":code})
        result = {"dispositions":dispositions, "observations":[], "state":"abstained",
                  "message":"No selected report passed the source and observation gates. Metadata remains available.",
                  "citations":[], "effective_method":None, "model":None}
        if not cases:
            return result
        # Re-rank the screened observations, rather than trusting metadata title ranks.
        documents = [" ".join(p.text for p in case.evidence) for case in cases]
        engine = RetrievalEngine(documents, DynamicDense(dense, documents) if dense is not None else None, hybrid_guard=True,
                                 context_documents=[tuple(p.text for p in c.evidence) for c in cases])
        corpus = SimpleNamespace(cases=cases, release_id="live-private-preview", corpus_kind="live_private_preview", kind="live_private_preview")
        result.update(comparison(query, method, engine, corpus, llm, profile))
        wanted = features_by_name(query)
        result["observations"] = [{"case_id":case.id,"title":case.title,"source":case.source.model_dump(),
                                    "alignment":align(wanted, case.evidence), "evidence":[p.model_dump() for p in case.evidence]} for case in cases]
        return result
    finally:
        service.admission.release()
