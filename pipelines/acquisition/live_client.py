"""Strict, single-request PMC HTTP adapter and metadata-only batch parser."""
from __future__ import annotations

from datetime import timezone
from email.utils import parsedate_to_datetime
from http.client import HTTPException
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, HTTPRedirectHandler, build_opener
import xml.etree.ElementTree as ET

from . import f1_pilot as pilot, checkpoints, state

MAX_BATCH = 5
MAX_SEARCH = 150
MAX_BYTES = pilot.MAX_BYTES
MIN_INTERVAL_MS = 1100
DEFAULT_RETRY_MS = 60000
MAX_RETRY_MS = 365 * 24 * 60 * 60 * 1000
RETRY_HTTP = {408, 429, 500, 502, 503, 504}
RETRY_CODES = frozenset({"network_failure", "interrupted"} | {f"http_{n}" for n in RETRY_HTTP})
BLOCK_CODES = frozenset({
    "http_401", "http_403", "http_nonretryable", "redirect_denied",
    "retry_after_invalid", "response_too_large", "unexpected_content_encoding",
    "unexpected_http_status",
    "invalid_search_response", "search_warning_or_error", "no_new_candidates",
    "unsafe_batch_xml", "batch_id_mismatch", "batch_article_too_large",
    "unsafe_screen_result", "unclassified_client_error",
})
UNSAFE_SCREEN = {"xml_too_large", "unsupported_expat_version", "unsafe_xml_entity_or_encoding",
    "invalid_xml", "unexpected_xml_root", "unexpected_article_count", "missing_article_metadata",
    "pmcid_mismatch_or_missing"}
SCREEN_REASONS = (state.SCREEN_REASONS - UNSAFE_SCREEN) | {"publication_notice_signal"}


def now_ms():
    return time.time_ns() // 1_000_000


class RequestFailure(Exception):
    """Only fixed safe reason codes and a bounded retry delay, never an HTTP body."""
    def __init__(self, code, retry_ms=None):
        super().__init__(code)
        self.code = code
        self.retry_ms = retry_ms


def retry_delay(header, received_ms):
    if header is None:
        return DEFAULT_RETRY_MS
    try:
        h = header.strip()
        if re.fullmatch(r"[0-9]{1,10}", h):
            delay = int(h) * 1000
        else:
            date = parsedate_to_datetime(h)
            if date.tzinfo is None:
                raise ValueError
            delay = max(0, int(date.astimezone(timezone.utc).timestamp()*1000)-received_ms)
        if delay > MAX_RETRY_MS:
            raise ValueError
        return max(DEFAULT_RETRY_MS, delay)
    except (ValueError, TypeError, OverflowError, AttributeError):
        raise RequestFailure("retry_after_invalid") from None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if fp is not None:
            fp.close()
        raise RequestFailure("redirect_denied")


class LiveClient:
    """Exactly one HTTPS attempt per call; the ledger owns retries and cooldown."""
    def __init__(self, email, tool="casematch_f1_pilot", opener=None):
        state.require(isinstance(email, str) and len(email)<=254 and
                      re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email), "invalid_contact")
        state.require(isinstance(tool,str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,64}",tool),
                      "invalid_tool_identifier")
        self.email=email
        self.tool=tool
        self.opener=opener if opener is not None else build_opener(NoRedirect())

    def _get(self, endpoint, parameters):
        state.require(endpoint in ("esearch.fcgi","efetch.fcgi"),"invalid_endpoint")
        request=Request(pilot.BASE+endpoint+"?"+urlencode({
            **parameters,"tool":self.tool,"email":self.email}),
            headers={"User-Agent":"CaseMatchF1C2/0.3.0","Accept-Encoding":"identity"})
        try:
            with self.opener.open(request,timeout=30) as response:
                if response.status != 200:
                    raise RequestFailure("unexpected_http_status")
                if response.headers.get("Content-Encoding","identity").lower() not in ("identity",""):
                    raise RequestFailure("unexpected_content_encoding")
                raw=response.read(MAX_BYTES+1)
                if len(raw)>MAX_BYTES:
                    raise RequestFailure("response_too_large")
                return raw
        except HTTPError as exc:
            code=exc.code
            header=exc.headers.get("Retry-After") if exc.headers else None
            exc.close()
            if code in RETRY_HTTP:
                raise RequestFailure(f"http_{code}",retry_delay(header,now_ms())) from None
            if code in (401,403):
                raise RequestFailure(f"http_{code}") from None
            raise RequestFailure("http_nonretryable") from None
        except (URLError,TimeoutError,OSError,HTTPException):
            raise RequestFailure("network_failure",DEFAULT_RETRY_MS) from None

    def search(self, query, retmax):
        state.require(type(retmax) is int and 1<=retmax<=MAX_SEARCH,"invalid_retmax")
        return self._get("esearch.fcgi",{"db":"pmc","term":query,"retmode":"json","retmax":retmax})

    def fetch(self, ids):
        ids=state.cohort_ids(ids)
        state.require(len(ids)<=MAX_BATCH,"invalid_batch_size")
        return self._get("efetch.fcgi",{"db":"pmc","id":",".join(i[3:] for i in ids),"retmode":"xml"})


def query_for(year):
    state.require(type(year) is int and 2022<=year<=2026,"invalid_discovery_year")
    return f"({pilot.QUERY}) AND {year}[dp] NOT haserratumin"


def parse_search(raw, retmax, seed_ids, target):
    """Freeze ordered returned IDs, not offsets or NCBI History sessions."""
    try:
        if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:
            raise ValueError
        payload=checkpoints.strict_json(raw)
        result=payload["esearchresult"]
        if payload.get("error") or result.get("ERROR") or result.get("error"):
            raise RequestFailure("search_warning_or_error")
        for field in ("warninglist","errorlist"):
            notices=result.get(field,{})
            if not isinstance(notices,dict) or any(notices.values()):
                raise RequestFailure("search_warning_or_error")
        if payload.get("warning") or payload.get("warninglist") or payload.get("errorlist"):
            raise RequestFailure("search_warning_or_error")
        ids=result["idlist"]
        count=result["count"]
        if not isinstance(count,str) or not re.fullmatch(r"[0-9]{1,15}",count):
            raise ValueError
        if not isinstance(ids,list) or len(ids)>retmax or int(count)<len(ids):
            raise ValueError
        if not all(isinstance(i,str) and re.fullmatch(r"[1-9][0-9]{0,15}",i) for i in ids):
            raise ValueError
        returned=["PMC"+i for i in ids]
        if len(set(returned))!=len(returned):
            raise ValueError
        selected=[i for i in returned if i not in set(seed_ids)][:target]
        if not selected:
            raise RequestFailure("no_new_candidates")
        translation=result.get("querytranslation")
        if translation is not None and (not isinstance(translation,str) or len(translation)>16000):
            raise ValueError
        return {"response_sha256":state.digest(raw),"response_bytes":len(raw),
                "reported_hits":int(count),"returned_ids":returned,"selected_ids":selected,
                "translation_sha256":None if translation is None else state.digest(translation.encode())}
    except (KeyError,ValueError,TypeError,AttributeError,UnicodeError):
        raise RequestFailure("invalid_search_response") from None


def article_id(article):
    meta=article.find("./front/article-meta")
    if meta is None:
        raise RequestFailure("batch_id_mismatch")
    ids={pilot.normalized_text(n).upper().removeprefix("PMC")
         for n in meta.findall("./article-id") if n.get("pub-id-type") in ("pmc","pmcid")}
    if len(ids)!=1:
        raise RequestFailure("batch_id_mismatch")
    result="PMC"+next(iter(ids))
    if not state.PMCID.fullmatch(result):
        raise RequestFailure("batch_id_mismatch")
    return result


def parse_batch(raw, ids):
    """Validate the entire requested set before committing any article disposition."""
    ids=state.cohort_ids(ids)
    state.require(len(ids)<=MAX_BATCH,"invalid_batch_size")
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:
        raise RequestFailure("response_too_large")
    try:
        root=pilot.safe_xml(raw)
    except pilot.AcquisitionError:
        raise RequestFailure("unsafe_batch_xml") from None
    if root.tag=="article":
        articles=[root]
    elif root.tag in ("pmc-articleset","article-set") and all(n.tag=="article" for n in root):
        articles=list(root)
    else:
        raise RequestFailure("unsafe_batch_xml")
    if len(articles)!=len(ids):
        raise RequestFailure("batch_id_mismatch")
    mapping={}
    for article in articles:
        pmcid=article_id(article)
        if pmcid in mapping or pmcid not in ids:
            raise RequestFailure("batch_id_mismatch")
        mapping[pmcid]=article
    if set(mapping)!=set(ids):
        raise RequestFailure("batch_id_mismatch")
    rows=[]
    for pmcid in ids:
        article=mapping[pmcid]
        article.tail=None
        try:
            # Fingerprint a normalized serialized article, NOT original response bytes.
            serialized=ET.canonicalize(ET.tostring(article,encoding="unicode")).encode("utf-8")
        except (ET.ParseError,ValueError,UnicodeError,RecursionError):
            raise RequestFailure("unsafe_batch_xml") from None
        if len(serialized)>MAX_BYTES:
            raise RequestFailure("batch_article_too_large")
        screened=pilot.inspect_article(pmcid[3:],serialized)
        if screened.get("reason") in UNSAFE_SCREEN:
            raise RequestFailure("unsafe_screen_result")
        try:
            screen=state.normalize_screen(screened)
        except state.StateError:
            raise RequestFailure("unsafe_screen_result") from None
        status,reason,digest,size,utc,license_uri,sections,paragraphs=screen
        # Linked corrections/errata are conservative exclusions for this cohort;
        # never equate a correction with a clinical error or retraction.
        meta=article.find("./front/article-meta")
        kinds=[n.get("related-article-type","").lower() for n in meta.findall(".//related-article")]
        if status=="CANDIDATE" and any(
            any(word in k for word in ("correct","errat","corrigendum","retract","concern"))
            for k in kinds
        ):
            status,reason,sections,paragraphs="SCREENED_OUT","publication_notice_signal",None,None
        rows.append({"pmcid":pmcid,"status":status,"reason":reason,
            "article_xml_sha256":digest,"article_xml_bytes":size,"retrieved_utc":utc,
            "license_uri":license_uri,"section_count":sections,"paragraph_count":paragraphs})
    return {"response_sha256":state.digest(raw),"response_bytes":len(raw),"articles":rows}
