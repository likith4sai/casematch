"""Bounded offline document screen for selected Europe PMC CC BY case reports.

Outputs review candidates, never approval or patient narrative. Metadata must
come from the official Europe PMC core results, XML from the fullTextXML API.
Independent assessment of age, scope, sensitivity and paraphrase is mandatory.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipelines.acquisition.f1_pilot import (
    safe_xml, normalized_text, article_license, canonical_license, CASE_HEADING, XLINK, AcquisitionError,
)

CCBY = "https://creativecommons.org/licenses/by/4.0/"
CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"
MAX_RECORDS = 24

def scoped_article_license(meta):
    """Precisely acknowledge the separate standard BMC data-only CC0 waiver.

    Historical parser rejects mixed URIs; this narrowly scoped exception
    requires one explicit article CC BY 4.0 license and the exact data waiver.
    No images, additional files or underlying datasets are used.
    """
    uri, reason = article_license(meta)
    if uri == CCBY and reason is None:
        return CCBY
    nodes = meta.findall("./permissions/license")
    if reason != "conflicting_article_licenses" or len(nodes) != 1:
        return None
    node = nodes[0]
    text = normalized_text(node)
    # Confirm explicit scope and reject any other licence link.
    links = []
    for child in node.iter():
        href = child.get(XLINK) or child.get("href")
        if href and "creativecommons.org" in href.lower():
            links.append(canonical_license(href))
    if set(links) != {CCBY, CC0}:
        return None
    if not re.search(r"This article is (?:licensed under a|distributed under the terms of the) Creative Commons Attribution 4\.0 International Licen[cs]e", text, re.I):
        return None
    if not re.search(r"Creative Commons Public Domain Dedication waiver \(https?://creativecommons\.org/publicdomain/zero/1\.0/?\) applies to the data made available in this article", text, re.I):
        return None
    return CCBY

def screen(metadata, raw):
    pid = metadata.get("pmcid", "")
    result = {"pmcid":pid, "metadata_sha256":hashlib.sha256(json.dumps(metadata,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
              "xml_sha256":hashlib.sha256(raw).hexdigest(), "xml_bytes":len(raw),
              "source_endpoint":"https://www.ebi.ac.uk/europepmc/webservices/rest/"+pid+"/fullTextXML",
              "state":"rejected", "reason":None}
    def reject(reason):
        return {**result, "reason":reason}
    if (not re.fullmatch(r"PMC[1-9][0-9]*",pid) or metadata.get("source")!="MED"
        or metadata.get("isOpenAccess")!="Y" or metadata.get("license")!="cc by"
        or "Case Reports" not in metadata.get("pubTypeList",{}).get("pubType",[])
        or not str(metadata.get("doi","")).startswith("10.1186/") or metadata.get("commentCorrectionList")):
        return reject("metadata_ineligible_or_linked_notice")
    try:
        article = safe_xml(raw)
    except AcquisitionError as exc:
        return reject(str(exc))
    meta = article.find("./front/article-meta")
    body = article.find("./body")
    if article.tag!="article" or article.get("article-type")!="case-report" or meta is None or body is None:
        return reject("not_single_case_report_structure")
    for key in ("pmcid","pmid","doi"):
        values = {normalized_text(x) for x in meta.findall("article-id") if x.get("pub-id-type")==key}
        if values != {metadata.get(key)}:
            return reject("article_identity_mismatch")
    if meta.findall(".//related-article"):
        return reject("related_article_signal")
    if scoped_article_license(meta)!=CCBY:
        return reject("unsupported_or_ambiguous_article_license")
    case_sections = [s for s in body.iter("sec") if CASE_HEADING.fullmatch(normalized_text(s.find("title")).strip(" :.-"))
                     and any(normalized_text(p) for p in s.findall("p"))]
    if len(case_sections)!=1:
        return reject("ambiguous_case_section")
    # Consent may occur in back declarations or in body declaration paragraphs.
    # A human must still confirm that the patient, not a representative, consented.
    consent_locator = None
    for sec in article.iter("sec"):
        heading=normalized_text(sec.find("title"))
        txt=" ".join(normalized_text(p) for p in sec.findall("p"))
        if heading.lower()=="consent for publication" and re.search(r"\b(?:written|signed)\b",txt,re.I) and re.search(r"\bconsent\b",txt,re.I):
            if re.search(r"\b(?:parental|next of kin|guardian|representative|deceased)\b",txt,re.I):
                return reject("representative_or_ambiguous_consent")
            consent_locator="JATS section: Consent for publication"
            break
    if consent_locator is None:
        for p in article.iter("p"):
            txt=normalized_text(p)
            if len(txt)<1000 and re.search(r"\b(?:written|signed)\b",txt,re.I) and re.search(r"\bconsent\b",txt,re.I) and re.search(r"\b(?:publication|publish|published)\b",txt,re.I) and re.search(r"\bpatient\b",txt,re.I):
                if re.search(r"\b(?:parental|next of kin|guardian|representative|deceased)\b",txt,re.I):
                    return reject("representative_or_ambiguous_consent")
                consent_locator="JATS declarations: written publication consent paragraph"
                break
    if not consent_locator:
        return reject("publication_consent_not_located")
    return {**result,"state":"candidate","reason":"manual_review_required",
            "license_uri":CCBY,"case_locator":"JATS body section: "+normalized_text(case_sections[0].find("title")),
            "consent_locator":consent_locator,
            "copyright_notice":normalized_text(meta.find("./permissions/copyright-statement"))}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata",type=Path,help="Selected core metadata JSON object keyed by PMCID")
    parser.add_argument("xml_dir",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    if args.metadata.stat().st_size>5*1024*1024:
        parser.error("Metadata exceeds bound")
    items=json.loads(args.metadata.read_text(encoding="utf-8"))
    if not isinstance(items,dict) or not 0<len(items)<=MAX_RECORDS:
        parser.error("Provide at most 24 preselected metadata records")
    results=[]
    for pid, metadata in items.items():
        if not re.fullmatch(r"PMC[1-9][0-9]*",pid) or metadata.get("pmcid")!=pid:
            parser.error("Wrong metadata identity")
        file=args.xml_dir/(pid+".xml")
        if not file.is_file():
            results.append({"pmcid":pid,"state":"rejected","reason":"source_unavailable"})
        elif file.stat().st_size>8*1024*1024:
            results.append({"pmcid":pid,"state":"rejected","reason":"xml_too_large"})
        else:
            results.append(screen(metadata,file.read_bytes()))
    with args.output.open("x",encoding="utf-8") as out:
        json.dump(results,out,indent=2,ensure_ascii=False);out.write("\n")
    for r in results:
        print(r["pmcid"],r["state"],r["reason"])

if __name__=="__main__":
    main()
