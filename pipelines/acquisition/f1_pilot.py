"""Small PMC acquisition probe: metadata only, never an approved dataset.

Run on a hosted CPU with network access. No external Python dependencies.
"""
from __future__ import annotations

from collections import Counter
import csv
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
from http.client import HTTPException
import io
import json
from pathlib import Path
import pyexpat
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
import zipfile

VERSION = "0.1.0"
BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
QUERY = (
    '("case report"[Title] OR "case reports"[Title]) '
    'AND "open access"[filter] '
    'AND ("cc by license"[filter] OR "cc0 license"[filter]) '
    'NOT (preprint[filter] OR articletyperetraction OR articletypecorrection '
    'OR articletypeexpressionofconcern OR hasretractionin OR hasexpressionofconcernin)'
)
MAX_BYTES = 8 * 1024 * 1024
MAX_CANDIDATES = 20
XLINK = "{http://www.w3.org/1999/xlink}href"
LICENSE_PATHS = {
    "/licenses/by/4.0": "https://creativecommons.org/licenses/by/4.0/",
    "/publicdomain/zero/1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
}
CASE_HEADING = re.compile(
    r"(?:case(?:s| report(?:s)?| presentation(?:s)?| description(?:s)?| history| series)?"
    r"|clinical (?:case(?:s)?|presentation)|patient (?:presentation|description))"
    r"(?:\s+(?:\d+|[ivx]+))?",
    re.IGNORECASE,
)


class AcquisitionError(Exception):
    """Safe error code; never embeds request URLs, response body or contact."""


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def retry_wait(header, default):
    if not header:
        return default
    try:
        seconds = float(header)
    except ValueError:
        try:
            seconds = (parsedate_to_datetime(header) - datetime.now(timezone.utc)).total_seconds()
        except (ValueError, TypeError, OverflowError):
            return default
    if not (0 <= seconds <= 60):
        # Don't ignore a long Retry-After; ask the operator to resume later.
        if seconds > 60:
            raise AcquisitionError("retry_after_exceeds_pilot_budget")
        return default
    return max(default, seconds)


class NCBIClient:
    def __init__(self, email):
        if not isinstance(email, str) or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ValueError("Provide a valid developer contact email privately.")
        self.email = email
        self.last_start = None

    def get(self, endpoint, params):
        if endpoint not in {"esearch.fcgi", "efetch.fcgi"}:
            raise ValueError("Unsupported E-utilities endpoint")
        request = Request(
            BASE + endpoint + "?" + urlencode({**params, "tool": "casematch_f1_pilot", "email": self.email}),
            headers={"User-Agent": "CaseMatchF1Pilot/" + VERSION},
        )
        for attempt in range(3):
            if self.last_start is not None:
                time.sleep(max(0, 1.1 - (time.monotonic() - self.last_start)))
            self.last_start = time.monotonic()
            try:
                with urlopen(request, timeout=30) as response:
                    body = response.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    raise AcquisitionError("response_too_large")
                return body
            except HTTPError as error:
                status = error.code
                header = error.headers.get("Retry-After") if error.headers else None
                error.close()
                if status not in {408, 429, 500, 502, 503, 504} or attempt == 2:
                    raise AcquisitionError(f"http_{status}") from None
                time.sleep(retry_wait(header, 2 ** attempt))
            except (URLError, TimeoutError, OSError, HTTPException):
                if attempt == 2:
                    raise AcquisitionError("network_failure") from None
                time.sleep(2 ** attempt)
        raise AcquisitionError("request_failed")

    def search(self, limit):
        raw = self.get("esearch.fcgi", {
            "db": "pmc", "term": QUERY, "retmode": "json", "retmax": limit,
        })
        try:
            response = json.loads(raw)
            result = response["esearchresult"]
            if response.get("error") or result.get("ERROR"):
                raise ValueError
            if any(result.get("errorlist", {}).values()) or any(result.get("warninglist", {}).values()):
                raise AcquisitionError("search_warning_or_error")
            ids = result["idlist"]
            if (
                not isinstance(ids, list) or not ids or len(ids) > limit
                or any(not isinstance(item, str) or not re.fullmatch(r"[1-9]\d*", item) for item in ids)
                or len(ids) != len(set(ids))
            ):
                raise ValueError
            total = int(result["count"])
            if total < len(ids):
                raise ValueError
            return {"uid_list": ids, "reported_hits": total, "search_response_sha256": sha256(raw)}
        except (KeyError, TypeError, ValueError, AttributeError, UnicodeError):
            raise AcquisitionError("invalid_or_empty_search_response") from None

    def fetch(self, uid):
        if not isinstance(uid, str) or not re.fullmatch(r"[1-9]\d*", uid):
            raise ValueError("Invalid PMC UID")
        return self.get("efetch.fcgi", {"db": "pmc", "id": uid, "retmode": "xml"})


def normalized_text(element):
    return " ".join("".join(element.itertext()).split()) if element is not None else ""


def safe_xml(raw):
    if len(raw) > MAX_BYTES:
        raise AcquisitionError("xml_too_large")
    if pyexpat.version_info < (2, 6, 0):
        raise AcquisitionError("unsupported_expat_version")
    try:
        xml = raw.decode("utf-8-sig")
        # JATS may include a normal external DOCTYPE. ElementTree does not
        # fetch external entities. Refuse all entity declarations and NUL bytes.
        if re.search(r"<!ENTITY\s", xml, flags=re.IGNORECASE) or "\x00" in xml:
            raise AcquisitionError("unsafe_xml_entity_or_encoding")
        return ET.fromstring(xml)
    except (UnicodeError, ET.ParseError, ValueError):
        raise AcquisitionError("invalid_xml") from None


def canonical_license(url):
    if not url:
        return None
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        return None
    if (parsed.scheme not in {"http", "https"} or parsed.netloc != "creativecommons.org"
            or parsed.query or parsed.fragment):
        return None
    return LICENSE_PATHS.get(parsed.path.rstrip("/"))


def article_license(meta):
    """Strict, intentionally incomplete screen of article-level permissions."""
    licenses = meta.findall("./permissions/license")
    if not licenses:
        return None, "missing_article_license"
    evidence = []
    for license_node in licenses:
        urls = []
        primary = license_node.get(XLINK) or license_node.get("href")
        if primary:
            urls.append(primary)
        for child in license_node.iter():
            if child is license_node:
                continue
            local = child.tag.rsplit("}", 1)[-1]
            href = child.get(XLINK) or child.get("href")
            if local in {"ext-link", "uri"} and href:
                # Only Creative Commons references are license evidence.
                if "creativecommons.org" in href.lower():
                    urls.append(href)
            if local == "license_ref":
                urls.append(normalized_text(child))
        if not urls or any(canonical_license(url) is None for url in urls):
            return None, "unsupported_or_ambiguous_license"
        evidence.extend(canonical_license(url) for url in urls)
    if len(set(evidence)) != 1:
        return None, "conflicting_article_licenses"
    return evidence[0], None


def inspect_article(uid, raw):
    """Report IDs, structural indicators and license URI; keep no narrative."""
    base = {
        "pmcid": "PMC" + uid,
        "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC" + uid + "/",
        "retrieved_utc": utc_now(),
        "response_sha256": sha256(raw),
        "response_bytes": len(raw),
        "status": "rejected",
        "reason": None,
        "manual_review": "not_approved",
    }

    def reject(reason):
        return {**base, "reason": reason}

    try:
        root = safe_xml(raw)
    except AcquisitionError as error:
        return reject(str(error))
    if root.tag == "article":
        articles = [root]
    elif root.tag in {"pmc-articleset", "article-set"}:
        articles = root.findall("./article")
    else:
        return reject("unexpected_xml_root")
    if len(articles) != 1:
        return reject("unexpected_article_count")
    article = articles[0]
    meta = article.find("./front/article-meta")
    if meta is None:
        return reject("missing_article_metadata")
    ids = {
        normalized_text(node).upper().removeprefix("PMC")
        for node in meta.findall("./article-id")
        if node.get("pub-id-type") in {"pmc", "pmcid"}
    }
    if ids != {uid}:
        return reject("pmcid_mismatch_or_missing")
    article_type = article.get("article-type", "").lower()
    if any(word in article_type for word in ("retract", "correction", "expression-of-concern", "preprint")):
        return reject("excluded_article_type")
    for node in meta.findall(".//related-article"):
        kind = node.get("related-article-type", "").lower()
        if "retract" in kind or "expression-of-concern" in kind:
            return reject("retraction_or_concern_signal")
    license_uri, reason = article_license(meta)
    if reason:
        return reject(reason)
    base["license_uri"] = license_uri
    body = article.find("./body")
    if body is None:
        return reject("missing_body")
    # Only direct paragraphs in likely case sections; no figure/caption text
    # exported. Match JATS sec-type or conservative, anchored heading patterns.
    sections = []
    for sec in body.iter("sec"):
        types = {part.strip().lower() for part in sec.get("sec-type", "").split("|")}
        heading = normalized_text(sec.find("./title")).strip(" :.-")
        if types & {"cases", "case-report", "case-presentation"} or CASE_HEADING.fullmatch(heading):
            paragraphs = [normalized_text(p) for p in sec.findall("./p")]
            paragraphs = [p for p in paragraphs if p]
            if paragraphs:
                sections.append(paragraphs)
    if not sections:
        return reject("no_nonempty_case_section")
    base.update({
        "status": "candidate",
        "reason": "manual_review_required",
        "manual_review": "pending",
        "case_section_count": len(sections),
        "case_paragraph_count": sum(len(section) for section in sections),
    })
    return base


def snapshot(output, search, records):
    """Persist an incremental review-only ZIP, including a payload manifest."""
    counts = Counter(record["status"] for record in records)
    reasons = Counter(record["reason"] for record in records)
    summary = {
        "schema_version": 1,
        "pilot_version": VERSION,
        "selected_count": len(search["uid_list"]),
        "attempted_count": len(records),
        "unattempted_count": len(search["uid_list"]) - len(records),
        "counts": dict(counts),
        "reasons": dict(reasons),
        "automated_candidates": counts["candidate"],
        "human_approved_cases": 0,
    }
    table = io.StringIO(newline="")
    fields = ["pmcid", "source_url", "license_uri", "status", "reason",
              "case_section_count", "case_paragraph_count", "manual_review"]
    writer = csv.DictWriter(table, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    payload = {
        "search.json": json_bytes(search),
        "records.jsonl": "".join(json.dumps(row, sort_keys=True) + "\n" for row in records).encode(),
        "summary.json": json_bytes(summary),
        "review.csv": table.getvalue().encode(),
    }
    manifest = {
        "schema_version": 1,
        "files": {name: {"bytes": len(data), "sha256": sha256(data)} for name, data in payload.items()},
    }
    archive = output / f"casematch-f1-pilot-{len(records):03d}.zip"
    # Fresh archive every checkpoint; no overwriting saved progress.
    with zipfile.ZipFile(archive, mode="x", compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in payload.items():
            z.writestr("payload/" + name, data)
        z.writestr("manifest.json", json_bytes(manifest))
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise RuntimeError("checkpoint_crc_failure")
        for name, info in manifest["files"].items():
            data = z.read("payload/" + name)
            if len(data) != info["bytes"] or sha256(data) != info["sha256"]:
                raise RuntimeError("checkpoint_hash_failure")
    print("Checkpoint verified:", archive)
    return summary, archive


def run_pilot(output, email=None, limit=20, client=None):
    """One fresh pilot. Fail closed on API errors; save partial metadata."""
    if type(limit) is not int or not 1 <= limit <= MAX_CANDIDATES:
        raise ValueError("Pilot limit must be between 1 and 20")
    if pyexpat.version_info < (2, 6, 0):
        raise AcquisitionError("unsupported_expat_version")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    client = client if client is not None else NCBIClient(email)
    search = client.search(limit)
    search.update({
        "query": QUERY,
        "retrieved_utc": utc_now(),
        "requested_limit": limit,
        "pilot_version": VERSION,
        "source_sha256": sha256(Path(__file__).read_bytes()),
        "expat_version": pyexpat.EXPAT_VERSION,
    })
    records = []
    last_snapshot = 0
    for uid in search["uid_list"]:
        try:
            raw = client.fetch(uid)
            row = inspect_article(uid, raw)
        except AcquisitionError as error:
            row = {
                "pmcid": "PMC" + uid,
                "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC" + uid + "/",
                "retrieved_utc": utc_now(),
                "status": "fetch_failed",
                "reason": str(error),
                "manual_review": "not_approved",
            }
        records.append(row)
        print(f"{row['pmcid']}: {row['status']} ({row['reason']})")
        if len(records) % 5 == 0 or row["status"] == "fetch_failed":
            summary, archive = snapshot(output, search, records)
            last_snapshot = len(records)
        if row["status"] == "fetch_failed":
            # Don't keep hitting a blocked, quota-limited or unhealthy service.
            print("Stopped after fetch error. Preserve the partial checkpoint.")
            break
    if last_snapshot != len(records):
        summary, archive = snapshot(output, search, records)
    print(json.dumps(summary, indent=2))
    return summary, archive
