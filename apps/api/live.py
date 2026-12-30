"""Bounded, local-only federated bibliographic discovery. No abstracts or full text.

Providers return candidates, not reusable evidence. No query persistence, model
calls to providers, redirects, scraping, or automatic retries.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from email.utils import parsedate_to_datetime
from html import unescape
import http.client
import json
import os
import re
import secrets
from threading import Lock
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, HTTPRedirectHandler, build_opener

from .retrieval import RetrievalEngine, tokenize
from .context import query_context

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
PUBMED_SEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PMC_OAI = "https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/"
PUBMED_SUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
PROVIDERS = ("europe_pmc", "pubmed")
LIMIT = 20
DISPLAY_LIMIT = 8
MAX_RESPONSE = 1024 * 1024
DEADLINE = 26.0
SOCKET_TIMEOUT = 12.0
ID = re.compile(r"^[1-9][0-9]{0,11}$")
PMC = re.compile(r"^PMC[1-9][0-9]{0,11}$")
DOI = re.compile(r"^10\.[0-9]{4,9}/[-._;()/:A-Za-z0-9+]+$")
# Reject arbitrary search syntax, digits, full descriptions and common identifying labels.
# This is not a PHI detector: the user must supply fictional clinical keywords only.
FORBIDDEN = frozenset("and or not name named patient address email phone dob birth born mr mrs ms dr street hospital id identifier record number contact".split())


def concepts(value):
    if not isinstance(value, str) or len(value) > 120 or not re.fullmatch(r"[A-Za-z ,\-]+", value):
        raise ValueError("Use short clinical keyword phrases.")
    groups = tuple(" ".join(part.strip().lower().replace("-", " ").split()) for part in value.split(","))
    if not 1 <= len(groups) <= 4 or len(set(groups)) != len(groups):
        raise ValueError("Use one to four distinct comma-separated phrases.")
    for group in groups:
        words = group.split()
        if not 1 <= len(words) <= 5 or len(group) < 3 or FORBIDDEN.intersection(words) or not tokenize(group):
            raise ValueError("Use one to five clinical words per phrase.")
    return groups


def queries(groups):
    epmc = "TITLE_ABS:(" + " AND ".join(f'"{g}"' for g in groups) + ') AND PUB_TYPE:"case reports" AND SRC:MED'
    pubmed = "(" + " AND ".join(f'"{g}"[Title/Abstract]' for g in groups) + ") AND Case Reports[Publication Type]"
    return epmc, pubmed


class ProviderError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Transport:
    """Process-local rate control. One request per second per provider; no retry."""
    def __init__(self):
        self.opener = build_opener(NoRedirect())
        self.next_at = {p: 0.0 for p in (*PROVIDERS, "pmc")}
        self.locks = {p: Lock() for p in (*PROVIDERS, "pmc")}

    def get(self, provider, url, params, deadline):
        return self._get(provider, url, params, deadline, xml=False)

    def get_pmc(self, pmcid, prefix, deadline):
        if not valid_id(pmcid, PMC) or prefix not in ("pmc_fm", "pmc"):
            raise ProviderError("invalid_endpoint")
        return self._get("pmc", PMC_OAI, {"verb":"GetRecord",
            "identifier":"oai:pubmedcentral.nih.gov:" + pmcid[3:], "metadataPrefix":prefix},
            deadline, xml=True)

    def _get(self, provider, url, params, deadline, xml=False):
        allowed = {("pmc", PMC_OAI)} if xml else {("europe_pmc", EPMC), ("pubmed", PUBMED_SEARCH), ("pubmed", PUBMED_SUMMARY)}
        if (provider, url) not in allowed:
            raise ProviderError("invalid_endpoint")
        with self.locks[provider]:
            delay = self.next_at[provider] - time.monotonic()
            if delay > 1.01:
                raise ProviderError("rate_limited")
            if delay > 0:
                if time.monotonic() + delay >= deadline:
                    raise ProviderError("timeout")
                time.sleep(delay)
            timeout = min(SOCKET_TIMEOUT, deadline - time.monotonic())
            if timeout <= 0:
                raise ProviderError("timeout")
            self.next_at[provider] = time.monotonic() + 1
            try:
                # Set a genuine maintainer email locally if registered with NCBI.
                # No fabricated contact or secret is included by default.
                email = os.environ.get("CASEMATCH_NCBI_EMAIL", "").strip()
                if provider == "pubmed" and email:
                    params = {**params, "email": email}
                req = Request(url + "?" + urlencode(params), headers={
                    "User-Agent": "CaseMatch-research/0.1", "Accept": "application/xml" if xml else "application/json"})
                with self.opener.open(req, timeout=timeout) as response:
                    if response.status != 200:
                        raise ProviderError("unavailable")
                    chunks = bytearray()
                    while True:
                        # read1 avoids waiting for a whole large requested block.
                        chunk = response.read1(min(65536, MAX_RESPONSE + 1 - len(chunks)))
                        if time.monotonic() > deadline:
                            raise ProviderError("timeout")
                        if not chunk:
                            break
                        chunks.extend(chunk)
                        if len(chunks) > MAX_RESPONSE:
                            raise ProviderError("invalid_response")
                if xml:
                    return bytes(chunks)
                data = json.loads(chunks)
                if not isinstance(data, dict):
                    raise ProviderError("invalid_response")
                return data
            except HTTPError as error:
                if error.code == 429:
                    retry_after = error.headers.get("Retry-After", "")
                    try:
                        seconds = float(retry_after)
                    except ValueError:
                        try:
                            seconds = parsedate_to_datetime(retry_after).timestamp() - time.time()
                        except (TypeError, ValueError, OverflowError):
                            seconds = 60
                    self.next_at[provider] = time.monotonic() + max(1, seconds)
                    raise ProviderError("rate_limited") from None
                raise ProviderError("blocked" if error.code in (401, 403) else "unavailable") from None
            except (TimeoutError, URLError) as error:
                if isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError):
                    raise ProviderError("timeout") from None
                raise ProviderError("unavailable") from None
            except (ValueError, UnicodeError, OSError, http.client.HTTPException):
                raise ProviderError("invalid_response") from None


def cleaned(value, limit):
    if not isinstance(value, str):
        return ""
    text = " ".join(re.sub(r"<[^>]*>", "", unescape(value)).split())
    return text if len(text) <= limit and not any(ord(c) < 32 for c in text) else ""


def valid_id(value, pattern):
    return value if isinstance(value, str) and pattern.fullmatch(value) else None


def doi_id(value):
    return value.lower() if isinstance(value, str) and len(value) <= 200 and DOI.fullmatch(value) else None


def count(value):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ProviderError("invalid_response")
    try:
        result = int(value)
    except ValueError:
        raise ProviderError("invalid_response") from None
    if result < 0 or result > 10**9:
        raise ProviderError("invalid_response")
    return result


@dataclass(frozen=True)
class Article:
    pmid: str
    pmcid: str | None
    doi: str | None
    title: str
    authors: str
    journal: str
    year: str
    provider: str
    rank: int
    oa_reported: bool | None


def type_list(value):
    if isinstance(value, str):
        return [x.strip().lower() for x in value.split(";") if x.strip()]
    if isinstance(value, list) and all(isinstance(x, str) for x in value):
        return [x.strip().lower() for x in value]
    return []


def status_notice(title, types):
    disallowed = ("retract", "correction", "erratum", "expression of concern", "preprint")
    return (any(word in t for t in types for word in disallowed)
            or bool(re.match(r"^(?:retracted|retraction|correction|corrigendum|erratum|expression of concern|withdrawn)\b", title, re.I)))


def acceptable(title, types):
    return bool(title and any(t in ("case reports", "case report") for t in types) and not status_notice(title, types))


def from_epmc(row, rank):
    if not isinstance(row, dict) or row.get("source") != "MED":
        return None
    pmid = valid_id(row.get("id"), ID)
    if not pmid or (row.get("pmid") is not None and row["pmid"] != pmid):
        return None
    title = cleaned(row.get("title"), 700)
    if not acceptable(title, type_list(row.get("pubType"))) or row.get("commentCorrectionList"):
        return None
    pmcid, doi = valid_id(row.get("pmcid"), PMC), doi_id(row.get("doi"))
    if (row.get("pmcid") and not pmcid) or (row.get("doi") and not doi):
        return None
    return Article(pmid, pmcid, doi, title, cleaned(row.get("authorString"), 600),
                   cleaned(row.get("journalTitle"), 200), cleaned(row.get("pubYear"), 8),
                   "europe_pmc", rank, True if row.get("isOpenAccess") == "Y" else False if row.get("isOpenAccess") == "N" else None)


def from_pubmed(row, expected, rank):
    if not isinstance(row, dict) or row.get("uid") != expected or row.get("error"):
        return None
    title = cleaned(row.get("title"), 700)
    if not acceptable(title, type_list(row.get("pubtype"))):
        return None
    ids = row.get("articleids")
    if not isinstance(ids, list) or any(not isinstance(i, dict) for i in ids):
        return None
    values = {}
    for item in ids:
        key = item.get("idtype")
        if key not in ("pubmed", "pmc", "doi"):
            continue
        value = item.get("value")
        if key == "doi":
            value = doi_id(value)
        else:
            value = valid_id(value, ID if key == "pubmed" else PMC)
        if not value or (key in values and values[key] != value):
            return None
        values[key] = value
    if values.get("pubmed") != expected:
        return None
    authors = row.get("authors", [])
    authors = ", ".join(cleaned(x.get("name"), 100) for x in authors[:8] if isinstance(x, dict)) if isinstance(authors, list) else ""
    year = re.match(r"^\d{4}", str(row.get("pubdate", "")))
    return Article(expected, values.get("pmc"), values.get("doi"), title, authors,
                   cleaned(row.get("fulljournalname") or row.get("source"), 200),
                   year.group() if year else "", "pubmed", rank, None)


def status(provider, state, total=None, returned=0, accepted=0):
    return {"provider": provider, "state": state, "total_hits": total,
            "returned": returned, "accepted": accepted}


def epmc_search(transport, query, deadline):
    data = transport.get("europe_pmc", EPMC, {"query": query, "format": "json", "resultType": "lite", "pageSize": LIMIT}, deadline)
    rows = data.get("resultList", {}).get("result") if isinstance(data.get("resultList"), dict) else None
    total = count(data.get("hitCount"))
    if not isinstance(rows, list) or len(rows) > LIMIT or len(rows) > total:
        raise ProviderError("invalid_response")
    articles = [a for i, row in enumerate(rows, 1) if (a := from_epmc(row, i))]
    notices = {row["id"] for row in rows if isinstance(row, dict) and row.get("source") == "MED"
               and valid_id(row.get("id"), ID) and (row.get("pmid") in (None, row["id"]))
               and (status_notice(cleaned(row.get("title"), 700), type_list(row.get("pubType"))) or row.get("commentCorrectionList"))}
    return articles, status("europe_pmc", "ok", total, len(rows), len(articles)), notices


def pubmed_search(transport, query, deadline):
    data = transport.get("pubmed", PUBMED_SEARCH, {"db": "pubmed", "term": query, "retmode": "json", "retmax": LIMIT, "sort": "relevance", "tool": "casematch"}, deadline)
    search = data.get("esearchresult")
    if not isinstance(search, dict):
        raise ProviderError("invalid_response")
    total = count(search.get("count"))
    ids = search.get("idlist")
    if not isinstance(ids, list) or len(ids) > LIMIT or len(ids) > total or any(not valid_id(i, ID) for i in ids) or len(set(ids)) != len(ids):
        raise ProviderError("invalid_response")
    if not ids:
        return [], status("pubmed", "ok", total), set()
    try:
        data = transport.get("pubmed", PUBMED_SUMMARY, {"db": "pubmed", "id": ",".join(ids), "retmode": "json", "tool": "casematch"}, deadline)
        result = data.get("result")
        if not isinstance(result, dict) or not isinstance(result.get("uids"), list):
            raise ProviderError("invalid_response")
        uids = result["uids"]
        if any(not valid_id(i, ID) or i not in ids for i in uids) or len(set(uids)) != len(uids):
            raise ProviderError("invalid_response")
        articles = [a for i, uid in enumerate(ids, 1) if uid in uids and (a := from_pubmed(result.get(uid), uid, i))]
        notices = {uid for uid in uids if isinstance((row := result.get(uid)), dict) and row.get("uid") == uid
                   and status_notice(cleaned(row.get("title"), 700), type_list(row.get("pubtype")))}
        return articles, status("pubmed", "ok" if len(uids) == len(ids) else "partial", total, len(ids), len(articles)), notices
    except ProviderError as error:
        return [], status("pubmed", error.code, total, len(ids)), set()


def merge(articles):
    """All candidates require PMID. Conflicting crosswalks are excluded, not guessed."""
    groups, aliases = {}, {}
    for a in articles:
        groups.setdefault(a.pmid, []).append(a)
        for kind, value in (("doi", a.doi), ("pmcid", a.pmcid)):
            if value:
                aliases.setdefault((kind, value), set()).add(a.pmid)
    conflicts = set().union(*(ids for ids in aliases.values() if len(ids) > 1))
    for pmid, group in groups.items():
        if any(len({getattr(a, attr) for a in group if getattr(a, attr)}) > 1 for attr in ("doi", "pmcid")):
            conflicts.add(pmid)
        if len({a.provider for a in group}) != len(group):
            conflicts.add(pmid)
    out = []
    for pmid, group in groups.items():
        if pmid in conflicts:
            continue
        # PubMed record is preferred when both exist; missing fields can be filled.
        group = sorted(group, key=lambda a: (a.provider != "pubmed", a.rank))
        first = group[0]
        fields = {attr: next((getattr(a, attr) for a in group if getattr(a, attr)), getattr(first, attr))
                  for attr in ("doi", "pmcid", "authors", "journal", "year")}
        oa = next((a.oa_reported for a in group if a.oa_reported is not None), None)
        first = replace(first, **fields, oa_reported=oa)
        out.append((first, sorted(group, key=lambda a: PROVIDERS.index(a.provider))))
    return out, len(conflicts)


class DynamicDense:
    def __init__(self, dense, documents):
        self.dense, self.documents = dense, documents
    def rank(self, query):
        return self.dense.rank_documents(query, self.documents)


class LiveService:
    def __init__(self, transport=None):
        self.transport = transport if transport is not None else Transport()
        self.admission = Lock()
        self.snapshot = None  # one volatile, short-lived discovery context; never written to disk

    def search(self, groups, method, dense):
        if not self.admission.acquire(blocking=False):
            raise ProviderError("busy")
        try:
            self.snapshot = None
            result = self._search(groups, method, dense)
            if result["results"]:
                token = secrets.token_urlsafe(24)
                self.snapshot = (token, time.monotonic() + 900, groups, result["effective_method"], tuple(result["results"]))
                result["search_id"] = token
            return result
        finally:
            self.admission.release()

    def discover_public(self, groups, method, dense):
        """No snapshot or evidence token; use only Europe PMC in public demo."""
        return self._search(groups, method, dense, providers=("europe_pmc",))

    def _search(self, groups, method, dense, providers=PROVIDERS):
        eu, pm = queries(groups)
        deadline = time.monotonic() + DEADLINE
        def safe(provider, fn, query):
            try:
                return fn(self.transport, query, deadline)
            except ProviderError as error:
                return [], status(provider, error.code), set()
            except (ValueError, TypeError, KeyError, AttributeError):
                return [], status(provider, "invalid_response"), set()
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(safe, provider, fn, q) for provider, fn, q in
                    (("europe_pmc", epmc_search, eu), ("pubmed", pubmed_search, pm)) if provider in providers]
            parts = [j.result() for j in jobs]
        all_articles = [a for articles, _, _ in parts for a in articles]
        notices = set().union(*(n for _, _, n in parts))
        records, conflicts = merge(all_articles)
        records = [(a, origins) for a, origins in records if a.pmid not in notices]
        states = [s for _, s, _ in parts]
        state = "ok" if all(s["state"] == "ok" for s in states) else "partial" if any(s["state"] in ("ok", "partial") for s in states) else "unavailable"
        query = " ".join(groups)
        effective, warning = method, None
        ranked = []
        # Rank comparable bibliographic titles only. No abstract or source text is indexed.
        if records:
            documents = [a.title for a, _ in records]
            engine = RetrievalEngine(documents, DynamicDense(dense, documents) if dense is not None else None, context_documents=documents)
            ranked, effective, warning = engine.search(query, method, profile=query_context(query, groups))
        elif method != "bm25" and dense is None:
            effective = "bm25"
            warning = "Semantic model unavailable; using keyword retrieval."
        results = []
        for rank, (index, _) in enumerate(ranked[:DISPLAY_LIMIT], 1):
            a, origins = records[index]
            results.append({"rank": rank, "pmid": a.pmid, "pmcid": a.pmcid, "doi": a.doi, "title": a.title,
                            "authors": a.authors, "journal": a.journal, "year": a.year,
                            "providers": [r.provider for r in origins],
                            "provider_ranks": {r.provider: r.rank for r in origins},
                            "oa_reported": a.oa_reported, "source_url": f"https://pubmed.ncbi.nlm.nih.gov/{a.pmid}/",
                            "matched_terms": sorted(set(tokenize(query)).intersection(tokenize(a.title))),
                            "evidence_available": False})
        return {"state": state, "provider_status": states, "candidate_count": len(records), "ranked_count": len(ranked),
                "conflicting_pmids": conflicts, "status_notice_pmids": len(notices), "requested_method": method, "effective_method": effective,
                "warning": warning, "results": results}
