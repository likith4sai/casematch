"""Import the verified F1A metadata and F1B preliminary review without elevation."""
from collections import Counter
import csv
import io
from pathlib import Path
import re

from . import checkpoints, state, f1_pilot

REVIEW_FIELDS = tuple("""pmcid source_url automated_license_uri screen_status screen_reason
case_section_count case_paragraph_count review_priority license_and_text_scope single_case
publication_status privacy_screen attribution_available review_decision reviewed_date reviewer
administrative_notes pmid doi article_title journal authors consent_evidence release_status
source_review_scope""".split())


def table(data, fields):
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
        state.require(tuple(reader.fieldnames or []) == tuple(fields), "invalid_review_header")
        rows = list(reader)
        state.require(all(None not in r and all(isinstance(v,str) for v in r.values()) for r in rows),
                      "invalid_review_row")
        return rows
    except (UnicodeError, csv.Error):
        raise state.StateError("invalid_csv") from None


def import_pilot(archive, ledger, target, *, archive_sha256, ledger_sha256):
    payload = checkpoints.verified_payload(archive, archive_sha256, checkpoints.PILOT_FILES)
    review_bytes = checkpoints.read_bounded(ledger, 256 * 1024)
    state.require(state.is_hash(ledger_sha256) and state.digest(review_bytes) == ledger_sha256,
                  "review_ledger_sha256_mismatch")
    search = checkpoints.strict_json(payload["search.json"])
    state.require(isinstance(search,dict) and search.get("pilot_version") == "0.1.0"
                  and search.get("query") == f1_pilot.QUERY
                  and search.get("source_sha256") == state.file_digest(Path(f1_pilot.__file__))
                  and state.is_hash(search.get("search_response_sha256")), "pilot_search_or_code_mismatch")
    uid_list = search.get("uid_list")
    state.require(isinstance(uid_list,list) and 1 <= len(uid_list) <= 20 and
                  all(isinstance(uid,str) and re.fullmatch(r"[1-9][0-9]{0,15}",uid) for uid in uid_list),
                  "invalid_pilot_ids")
    ids = state.cohort_ids("PMC"+uid for uid in uid_list)
    state.require(type(search.get("requested_limit")) is int and len(ids) <= search["requested_limit"] <= 20
                  and type(search.get("reported_hits")) is int and search["reported_hits"] >= len(ids),
                  "invalid_search_count")
    raw_records = [checkpoints.strict_json(line) for line in payload["records.jsonl"].splitlines()]
    state.require(all(isinstance(r,dict) for r in raw_records) and
                  [r.get("pmcid") for r in raw_records] == ids, "incomplete_or_reordered_pilot")
    reviews = table(review_bytes, REVIEW_FIELDS)
    state.require([r["pmcid"] for r in reviews] == ids, "review_cohort_mismatch")
    pilot_csv_fields = ("pmcid","source_url","license_uri","status","reason","case_section_count",
                        "case_paragraph_count","manual_review")
    pilot_csv = table(payload["review.csv"], pilot_csv_fields)
    state.require(len(pilot_csv)==len(ids), "pilot_review_count_mismatch")
    counts = Counter(r.get("status") for r in raw_records)
    reasons = Counter(r.get("reason") for r in raw_records)
    expected_summary = {"schema_version":1,"pilot_version":"0.1.0","selected_count":len(ids),
        "attempted_count":len(ids),"unattempted_count":0,"counts":dict(counts),"reasons":dict(reasons),
        "automated_candidates":counts["candidate"],"human_approved_cases":0}
    state.require(checkpoints.strict_json(payload["summary.json"]) == expected_summary,
                  "pilot_summary_mismatch")
    imported = []
    for raw, old, review in zip(raw_records, pilot_csv, reviews, strict=True):
        pmcid = raw["pmcid"]
        url = "https://pmc.ncbi.nlm.nih.gov/articles/" + pmcid + "/"
        state.require(raw.get("source_url") == url and review["source_url"] == url,
                      "source_url_mismatch")
        screen = state.normalize_screen(raw)
        state.require(all(old[k] == ("" if raw.get(k) is None else str(raw[k])) for k in pilot_csv_fields),
                      "pilot_csv_mismatch")
        for a,b in {"automated_license_uri":"license_uri","screen_status":"status",
                    "screen_reason":"reason","case_section_count":"case_section_count",
                    "case_paragraph_count":"case_paragraph_count"}.items():
            state.require(review[a] == ("" if raw.get(b) is None else str(raw[b])), "review_screen_mismatch")
        decision = review["review_decision"]
        date = review["reviewed_date"] or None
        state.require(decision in state.REVIEWS and
                      (decision == "EXCLUDED_BY_PILOT") == (screen[0] == "SCREENED_OUT")
                      and review["release_status"] == ("EXCLUDED_BY_PILOT" if decision=="EXCLUDED_BY_PILOT"
                                                      else "NOT_APPROVED"), "review_elevation_or_mismatch")
        if decision in ("HOLD","PROVISIONAL_SOURCE_PASS"):
            state.require(review["source_review_scope"]=="ORIGINAL_PMC_HTML_AI_REVIEW_NOT_EXACT_XML_PAYLOAD"
                          and review["reviewer"]=="AI-assisted source screen; human release review pending"
                          and date is not None, "invalid_preliminary_review")
        else:
            state.require(date is None and not review["reviewer"], "unexpected_reviewer")
        # Preserve decisions/date and exact row digest; the original ledger remains
        # the source for free-text notes and bibliographic metadata.
        imported.append({"pmcid":pmcid,"screen":screen,"review_decision":decision,
                         "reviewed_date":date,"review_row_sha256":state.digest(state.canonical(review))})
    source = {"pilot_archive_sha256":archive_sha256,"review_ledger_sha256":ledger_sha256,
              "search_sha256":state.digest(payload["search.json"]),
              "pilot_code_sha256":search["source_sha256"],
              "search_response_sha256":search["search_response_sha256"]}
    config = state.config_for(ids,"pilot_import",source)
    state.create(target,ids,config,imported=imported)
    with state.database(target,readonly=True) as db:
        return state.summary(db)
