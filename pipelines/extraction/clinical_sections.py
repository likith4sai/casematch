"""Conservative JATS case locator and text extractor (V1, not a release gate).

Input: a bounded EFetch XML response and trusted per-article canonical XML
hashes from the verified acquisition ledger, in requested order.
Output: in-memory paragraphs plus explicit metadata-only projections.
No I/O, network, publishing, prediction or modification of acquisition state.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import unicodedata
import xml.etree.ElementTree as ET

from pipelines.acquisition import f1_pilot as pilot, live_client, state

VERSION = "0.4.0"
MAX_DEPTH = 64
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"

CASE_HEADINGS = frozenset({
    "case", "case report", "case presentation", "case description",
    "case history", "clinical case", "clinical presentation",
    "patient presentation", "patient description", "observation",
    "methods and case presentation",
})
CASE_TYPES = frozenset({"cases", "case-report", "case-presentation"})
CLINICAL_CHILD_HEADINGS = frozenset({
    "history", "patient history", "medical history", "history of present illness",
    "clinical findings", "physical examination", "examination", "investigations",
    "diagnostic assessment", "diagnostic findings", "laboratory findings",
    "imaging findings", "clinical course", "follow up", "outcome",
    "follow up and outcomes", "follow up and outcome", "therapeutic intervention",
    "treatment", "management",
})
# Only within an already recognized case; these alone cannot select a case.
CLINICAL_CHILD_TYPES = frozenset({"subjects", "diagnostic-assessment", "clinical-findings"})
MULTI_HEADINGS = frozenset({
    "cases", "case reports", "case presentations", "case descriptions",
    "case series", "case report series", "clinical cases", "patients",
})
NUMBERED = re.compile(r"^(?:case|patient)\s*(?:no\s*\.?\s*|#\s*)?(?:\d+|[ivxlcdm]+)(?:\b|$)", re.I)
SERIES = re.compile(r"\bcase(?: report)? series\b|\b(?:[2-9]|\d{2,}|two|three|four|five|six|seven|eight|nine|ten)\s+(?:clinical\s+)?(?:cases|case reports|patients)\b", re.I)
CASE_TITLE = re.compile(r"\bcase report\b|\bcase presentation\b", re.I)

NONCLINICAL_HEADINGS = (
    "introduction", "background", "discussion", "conclusion", "conclusions",
    "literature review", "references", "bibliography", "acknowledgment",
    "acknowledgments", "acknowledgement", "acknowledgements", "author contribution",
    "author contributions", "funding", "conflict of interest",
    "competing interests", "ethics", "ethical", "patient consent",
    "informed consent", "consent", "data availability", "supplementary",
    "supplemental", "abbreviations", "disclaimer", "copyright",
    "publisher", "patient perspective",
)
NONCLINICAL_TYPES = frozenset({
    "intro", "discussion", "conclusions", "ack", "acknowledgments",
    "supplementary-material", "coi-statement", "funding", "references",
    "ethics", "consent", "data-availability",
})
OMIT_INLINE = frozenset({
    "fig", "fig-group", "table-wrap", "table-wrap-group", "table",
    "caption", "ref-list", "ref", "fn", "fn-group", "supplementary-material",
    "media", "graphic", "inline-graphic", "alternatives", "object-id",
    "sec", "p", "list", "def-list", "boxed-text", "disp-formula",
})
NOTICE_WORDS = ("retract", "correct", "errat", "corrigendum", "concern", "preprint")
ALLOWED_LICENSES = frozenset(pilot.LICENSE_PATHS.values())


class ExtractionError(Exception):
    """Fixed diagnostic code, never XML, title, contact, or paragraph text."""


@dataclass(frozen=True)
class Paragraph:
    path: str
    text: str = field(repr=False)

    def metadata(self):
        return {
            "path": self.path,
            "text_sha256": state.digest(self.text.encode("utf-8")),
            "character_count": len(self.text),
        }


@dataclass(frozen=True)
class Extraction:
    pmcid: str
    article_xml_sha256: str
    language: str | None
    license_uri: str | None
    license_screen_reason: str | None
    status: str
    reason: str
    section_path: str | None = None
    section_rule: str | None = None
    paragraphs: tuple[Paragraph, ...] = field(default=(), repr=False)

    @property
    def release_approved(self) -> bool:
        return False

    def metadata(self):
        """Explicit projection for a notebook/report. Never serialize asdict(self)."""
        return {
            "extractor_version": VERSION,
            "pmcid": self.pmcid,
            "source_url": f"https://pmc.ncbi.nlm.nih.gov/articles/{self.pmcid}/",
            "article_xml_sha256": self.article_xml_sha256,
            "language": self.language,
            "license_uri": self.license_uri,
            "license_screen_reason": self.license_screen_reason,
            "status": self.status,
            "reason": self.reason,
            "patient_structure": (
                "SINGLE_CASE_UNVERIFIED" if self.status == "STRUCTURED_CANDIDATE"
                else "MULTI_CASE_SIGNAL" if self.status == "MULTI_CASE_HOLD"
                else "UNVERIFIED"
            ),
            "section_path": self.section_path,
            "section_rule": self.section_rule,
            "paragraph_count": len(self.paragraphs),
            "paragraphs": [p.metadata() for p in self.paragraphs],
            "review_status": "PENDING",
            "release_approved": False,
        }


@dataclass(frozen=True)
class _Section:
    node: ET.Element = field(repr=False)
    path: str
    heading: str
    types: frozenset[str]
    language: str | None


def _normalized(text):
    value = unicodedata.normalize("NFKC", text).casefold()
    value = re.sub(r"[-‐‑‒–—]", " ", value)
    return " ".join(value.split()).strip(" :.;")


def _heading(node):
    # Some JATS sections have a label rather than a title. Both are inspected
    # for multi-case guards; title remains preferred for matching.
    return _normalized(pilot.normalized_text(node.find("./title")) or
                       pilot.normalized_text(node.find("./label")))


def _types(node):
    return frozenset(t.strip().casefold() for t in node.get("sec-type", "").split("|") if t.strip())


def _english(language):
    return language is not None and re.fullmatch(r"en(?:-[a-z0-9]{1,8})*", language, re.I) is not None


def _nonclinical(heading, types):
    return bool(types & NONCLINICAL_TYPES) or any(
        heading == name or heading.startswith(name + " ") or heading.startswith(name + ":")
        for name in NONCLINICAL_HEADINGS
    )


def _sections(parent, path, inherited_language, depth=1):
    """Only actual body/sec descendants, not sections hidden inside media."""
    if depth > MAX_DEPTH:
        raise ExtractionError("section_depth_limit")
    for n, node in enumerate(parent.findall("./sec"), 1):
        heading, types = _heading(node), _types(node)
        if _nonclinical(heading, types):
            continue
        item = _Section(node, f"{path}/sec[{n}]", heading, types,
                        node.get(XML_LANG, inherited_language))
        yield item
        yield from _sections(node, item.path, item.language, depth + 1)


def _case_rule(section, case_context):
    if section.heading in CASE_HEADINGS:
        if section.heading in {"observation", "case"} and not case_context and not section.types & CASE_TYPES:
            return None
        return section.heading.replace(" ", "_")
    if section.types & CASE_TYPES:
        return "jats_case_type"
    return None


def _multi_section(section):
    label = _normalized(pilot.normalized_text(section.node.find("./label")))
    return any(h in MULTI_HEADINGS or NUMBERED.match(h) or SERIES.search(h)
               for h in (section.heading, label))


def _inline(node, language, depth=0):
    """Preserve inline textual order and tails, but not embedded media/references."""
    if depth > MAX_DEPTH:
        raise ExtractionError("inline_depth_limit")
    if not _english(node.get(XML_LANG, language)):
        # A mixed-language selected paragraph is held, not silently truncated.
        raise ExtractionError("mixed_language_paragraph")
    parts = [node.text or ""]
    for child in node:
        if child.tag in OMIT_INLINE or (
            child.tag == "xref" and child.get("ref-type", "") in {"bibr", "fig", "table", "fn", "table-fn"}
        ):
            parts.append(" ")
        else:
            parts.append(_inline(child, node.get(XML_LANG, language), depth + 1))
        parts.append(child.tail or "")
    return "".join(parts)


def _paragraphs(section, case_context, depth=1):
    """Emit a selected root once, in source order. Hold unknown nested content."""
    if depth > MAX_DEPTH:
        raise ExtractionError("section_depth_limit")
    if not _english(section.language):
        raise ExtractionError("mixed_language_paragraph")
    para_no = sec_no = 0
    for child in section.node:
        if child.tag == "p":
            para_no += 1
            text = " ".join(_inline(child, section.language).split())
            if text:
                yield Paragraph(f"{section.path}/p[{para_no}]", text)
        elif child.tag == "sec":
            sec_no += 1
            heading, types = _heading(child), _types(child)
            if _nonclinical(heading, types):
                continue
            nested = _Section(child, f"{section.path}/sec[{sec_no}]", heading,
                              types, child.get(XML_LANG, section.language))
            if (_case_rule(nested, case_context) or heading in CLINICAL_CHILD_HEADINGS
                    or types & CLINICAL_CHILD_TYPES or (not heading and not types)):
                yield from _paragraphs(nested, case_context, depth + 1)
            elif child.findall("./p") or child.findall("./sec"):
                # Do not silently drop potentially clinical content.
                raise ExtractionError("unrecognized_nested_case_section")


def _extract(article, row):
    meta = article.find("./front/article-meta")
    if meta is None:
        raise ExtractionError("missing_article_metadata")
    language = article.get(XML_LANG)
    # Only store recognized, bounded language tags, not arbitrary XML values.
    language_tag = language.casefold() if language and re.fullmatch(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*", language) else None
    license_uri, license_reason = pilot.article_license(meta)
    base = {
        "pmcid": row["pmcid"],
        "article_xml_sha256": row["article_xml_sha256"],
        "language": language_tag,
        "license_uri": license_uri,
        "license_screen_reason": license_reason,
    }

    def done(status, reason, **extra):
        return Extraction(**base, status=status, reason=reason, **extra)

    article_type = article.get("article-type", "").casefold()
    notices = [article_type] + [
        node.get("related-article-type", "").casefold()
        for node in meta.findall(".//related-article")
    ]
    if any(word in value for value in notices for word in NOTICE_WORDS):
        return done("MANUAL_REVIEW_HOLD", "publication_notice_signal")
    if language_tag is None:
        return done("MANUAL_REVIEW_HOLD", "language_unverified")
    if not _english(language_tag):
        return done("OUT_OF_SCOPE", "non_english")
    if license_reason or license_uri not in ALLOWED_LICENSES:
        return done("MANUAL_REVIEW_HOLD", "license_not_verified")
    title = _normalized(pilot.normalized_text(meta.find("./title-group/article-title")))
    case_context = article_type == "case-report" or bool(CASE_TITLE.search(title))
    body = article.find("./body")
    if body is None:
        return done("MANUAL_REVIEW_HOLD", "missing_body")
    if SERIES.search(title):
        return done("MULTI_CASE_HOLD", "series_title_signal")

    sections = list(_sections(body, "body", body.get(XML_LANG, language_tag)))
    if any(_multi_section(s) for s in sections):
        return done("MULTI_CASE_HOLD", "numbered_or_plural_case_section")

    roots = []
    for section in sections:
        rule = _case_rule(section, case_context)
        if rule and not any(section.path.startswith(root.path + "/") for root, _ in roots):
            roots.append((section, rule))
    if not roots:
        return done("MANUAL_REVIEW_HOLD", "unstructured_or_unrecognized_case")
    if len(roots) != 1:
        return done("MULTI_CASE_HOLD", "multiple_case_roots")
    root, rule = roots[0]
    try:
        paragraphs = tuple(_paragraphs(root, case_context))
    except ExtractionError as exc:
        if str(exc) in {"mixed_language_paragraph", "unrecognized_nested_case_section"}:
            return done("MANUAL_REVIEW_HOLD", str(exc))
        raise
    if not paragraphs:
        return done("MANUAL_REVIEW_HOLD", "no_nonempty_case_paragraphs")
    return done("STRUCTURED_CANDIDATE", "manual_review_required",
                section_path=root.path, section_rule=rule, paragraphs=paragraphs)


def extract_batch(raw: bytes, expected_xml_sha256: dict[str, str]) -> tuple[Extraction, ...]:
    """Require exact recorded article hashes before returning any extraction.

    Mapping keys are ordered, trusted PMCIDs; values are F1C-2 canonical
    per-article XML SHA-256 hashes, NOT the raw EFetch response hash.
    Hold dispositions have no paragraphs; candidates are never release-approved.
    """
    if not isinstance(expected_xml_sha256, dict) or not expected_xml_sha256:
        raise ExtractionError("expected_hashes_required")
    ids = list(expected_xml_sha256)
    try:
        state.cohort_ids(ids)
        if len(ids) > live_client.MAX_BATCH or not all(state.is_hash(h) for h in expected_xml_sha256.values()):
            raise ExtractionError("invalid_expected_hashes")
    except state.StateError:
        raise ExtractionError("invalid_expected_hashes") from None
    if not isinstance(raw, bytes) or len(raw) > live_client.MAX_BYTES:
        raise ExtractionError("invalid_batch_bytes")

    try:
        # Reuse the unchanged identity, bounded parse and canonical hash contract.
        screening = live_client.parse_batch(raw, ids)
        rows = {r["pmcid"]: r for r in screening["articles"]}
        if any(rows[i]["article_xml_sha256"] != expected_xml_sha256[i] for i in ids):
            raise ExtractionError("article_fingerprint_mismatch")
        root = pilot.safe_xml(raw)
        articles = [root] if root.tag == "article" else list(root)
        mapping = {live_client.article_id(a): a for a in articles}
        return tuple(_extract(mapping[i], rows[i]) for i in ids)
    except (live_client.RequestFailure, pilot.AcquisitionError, state.StateError,
            ET.ParseError, RecursionError, UnicodeError):
        raise ExtractionError("invalid_or_unsafe_batch") from None
