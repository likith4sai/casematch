"""F1C-1 metadata-only SQLite ledger. No publication or approval capability."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import uuid

from . import f1_pilot as pilot

VERSION = "0.2.0"
SCHEMA_VERSION = 1
MAX_COHORT = 150
MAX_ATTEMPTS = 3
MODULES = ("f1_pilot.py", "state.py", "pilot_import.py", "runner.py", "checkpoints.py", "cli.py")
STATUSES = ("PENDING", "CANDIDATE", "SCREENED_OUT", "RETRYABLE_ERROR", "BLOCKED")
REVIEWS = ("PENDING", "PROVISIONAL_SOURCE_PASS", "HOLD", "EXCLUDED_BY_PILOT")
LICENSES = frozenset(pilot.LICENSE_PATHS.values())
SCREEN_REASONS = frozenset({
    "manual_review_required", "xml_too_large", "unsupported_expat_version",
    "unsafe_xml_entity_or_encoding", "invalid_xml", "unexpected_xml_root",
    "unexpected_article_count", "missing_article_metadata", "pmcid_mismatch_or_missing",
    "excluded_article_type", "retraction_or_concern_signal", "missing_article_license",
    "unsupported_or_ambiguous_license", "conflicting_article_licenses", "missing_body",
    "no_nonempty_case_section",
})
RETRY_REASONS = frozenset({"network_failure", "http_408", "http_429", "http_500",
    "http_502", "http_503", "http_504", "retry_after_exceeds_pilot_budget",
    "interrupted"})
BLOCK_REASONS = frozenset({"http_401", "http_403", "response_too_large",
                           "unclassified_fetch_error", "retry_budget_exhausted",
                           "unsafe_screen_result"})
HEX = re.compile(r"[0-9a-f]{64}")
PMCID = re.compile(r"PMC[1-9][0-9]{0,15}")
UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.]+\+00:00")

SCHEMA = """
CREATE TABLE run (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    config TEXT NOT NULL
);
CREATE TABLE candidate (
    pmcid TEXT PRIMARY KEY,
    ordinal INTEGER NOT NULL UNIQUE CHECK(ordinal>=0),
    status TEXT NOT NULL CHECK(status IN ('PENDING','CANDIDATE','SCREENED_OUT','RETRYABLE_ERROR','BLOCKED')),
    reason TEXT,
    response_sha256 TEXT,
    response_bytes INTEGER,
    retrieved_utc TEXT,
    license_uri TEXT,
    section_count INTEGER,
    paragraph_count INTEGER,
    origin TEXT NOT NULL CHECK(origin IN ('pilot','synthetic')),
    review_decision TEXT NOT NULL CHECK(review_decision IN ('PENDING','PROVISIONAL_SOURCE_PASS','HOLD','EXCLUDED_BY_PILOT')),
    reviewed_date TEXT,
    review_row_sha256 TEXT
);
CREATE TABLE attempt (
    pmcid TEXT NOT NULL REFERENCES candidate(pmcid),
    seq INTEGER NOT NULL CHECK(seq BETWEEN 1 AND 3),
    outcome TEXT NOT NULL CHECK(outcome IN ('RESERVED','CANDIDATE','SCREENED_OUT','RETRYABLE_ERROR','BLOCKED')),
    reason TEXT,
    started_utc TEXT NOT NULL,
    ended_utc TEXT,
    PRIMARY KEY(pmcid,seq)
);
"""


class StateError(ValueError):
    """Safe invariant failure; never reports raw article data."""


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                       allow_nan=False) + "\n").encode("ascii")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def is_hash(value):
    return isinstance(value, str) and HEX.fullmatch(value) is not None


def require(condition, reason):
    if not condition:
        raise StateError(reason)


def code_digest():
    folder = Path(__file__).parent
    return digest(canonical({name: file_digest(folder / name) for name in MODULES}))


def cohort_ids(ids):
    ids = list(ids)
    require(1 <= len(ids) <= MAX_COHORT, "invalid_cohort_size")
    require(all(isinstance(i, str) and PMCID.fullmatch(i) for i in ids), "invalid_pmcid")
    require(len(set(ids)) == len(ids), "duplicate_pmcid")
    return ids


def config_for(ids, mode, source=None):
    require(mode in ("synthetic", "pilot_import"), "invalid_mode")
    return {
        "schema_version": SCHEMA_VERSION, "pipeline_version": VERSION,
        "run_id": uuid.uuid4().hex, "mode": mode, "code_sha256": code_digest(),
        "cohort_sha256": digest(canonical(cohort_ids(ids))), "max_attempts": MAX_ATTEMPTS,
        "source": source,
    }


def validate_config(config, ids):
    require(isinstance(config, dict) and set(config) == {
        "schema_version", "pipeline_version", "run_id", "mode", "code_sha256",
        "cohort_sha256", "max_attempts", "source"}, "invalid_config")
    require(type(config["schema_version"]) is int and config["schema_version"] == SCHEMA_VERSION
            and config["pipeline_version"] == VERSION and config["code_sha256"] == code_digest()
            and type(config["max_attempts"]) is int and config["max_attempts"] == MAX_ATTEMPTS,
            "incompatible_code_or_config")
    require(isinstance(config["run_id"], str) and re.fullmatch(r"[0-9a-f]{32}", config["run_id"]),
            "invalid_run_id")
    require(config["cohort_sha256"] == digest(canonical(cohort_ids(ids))), "cohort_digest_mismatch")
    require(config["mode"] in ("synthetic", "pilot_import"), "invalid_mode")
    source = config["source"]
    if config["mode"] == "synthetic":
        require(source is None, "unexpected_synthetic_source")
    else:
        require(isinstance(source, dict) and set(source) ==
                {"pilot_archive_sha256", "review_ledger_sha256", "search_sha256",
                 "pilot_code_sha256", "search_response_sha256"}, "invalid_import_provenance")
        require(all(is_hash(v) for v in source.values()), "invalid_import_digest")


@contextmanager
def transaction(conn):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


def connect(path, readonly=False):
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), "database_not_found")
    mode = "ro" if readonly else "rw"
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode,
                           uri=True, isolation_level=None, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA trusted_schema=OFF")
    if not readonly:
        conn.execute("PRAGMA synchronous=FULL")
    return conn


def create(path, ids, config, imported=None):
    """Create only a new database. Imported rows are already strictly validated."""
    path = Path(path)
    ids = cohort_ids(ids)
    validate_config(config, ids)
    require((imported is None) == (config["mode"] == "synthetic"), "import_mode_mismatch")
    if imported is not None:
        require([r["pmcid"] for r in imported] == ids, "import_order_mismatch")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb"):
        pass
    try:
        with database(path) as db:
            db.execute("PRAGMA journal_mode=DELETE")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript(SCHEMA)
            db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            with transaction(db):
                db.execute("INSERT INTO run VALUES(1,?)", (canonical(config).decode(),))
                for n, pmcid in enumerate(ids):
                    db.execute("INSERT INTO candidate(pmcid,ordinal,status,origin,review_decision)"
                               " VALUES(?,?,?,?,?)",
                               (pmcid, n, "PENDING", "pilot" if imported else "synthetic", "PENDING"))
                    if imported is not None:
                        row = imported[n]
                        set_screen(db, pmcid, row["screen"])
                        db.execute("UPDATE candidate SET review_decision=?,reviewed_date=?,"
                                   "review_row_sha256=? WHERE pmcid=?",
                                   (row["review_decision"], row["reviewed_date"],
                                    row["review_row_sha256"], pmcid))
            validate(db)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


@contextmanager
def database(path, readonly=False):
    conn = connect(path, readonly)
    try:
        yield conn
    finally:
        conn.close()


def read_config(db):
    rows = db.execute("SELECT singleton,config FROM run").fetchall()
    require(len(rows) == 1 and rows[0]["singleton"] == 1, "invalid_run_count")
    try:
        return json.loads(rows[0]["config"])
    except (TypeError, ValueError):
        raise StateError("invalid_config_json") from None


def candidate_rows(db):
    return [dict(row) for row in db.execute("SELECT * FROM candidate ORDER BY ordinal")]


def screen_data(pmcid, raw):
    """Whitelist the existing metadata-only parser output, discarding all other fields."""
    out = pilot.inspect_article(pmcid[3:], raw)
    require(out["pmcid"] == pmcid, "screen_id_mismatch")
    return normalize_screen(out)


def normalize_screen(out):
    status = {"candidate": "CANDIDATE", "rejected": "SCREENED_OUT"}.get(out.get("status"))
    reason = out.get("reason")
    require(status is not None and reason in SCREEN_REASONS, "invalid_screen_outcome")
    require((status == "CANDIDATE") == (reason == "manual_review_required"), "screen_reason_mismatch")
    require(out.get("manual_review") == ("pending" if status == "CANDIDATE" else "not_approved"),
            "invalid_screen_review")
    sha, size, utc = (out.get(k) for k in ("response_sha256", "response_bytes", "retrieved_utc"))
    require(is_hash(sha) and type(size) is int and 0 <= size <= pilot.MAX_BYTES + 1
            and isinstance(utc, str) and UTC.fullmatch(utc), "invalid_response_metadata")
    license_uri, sec, para = (out.get(k) for k in ("license_uri", "case_section_count",
                                                  "case_paragraph_count"))
    require(license_uri is None or license_uri in LICENSES, "invalid_license_uri")
    if status == "CANDIDATE":
        require(license_uri in LICENSES and type(sec) is int and type(para) is int
                and 1 <= sec <= para <= 100000, "invalid_case_counts")
    else:
        require(sec is None and para is None, "unexpected_rejected_counts")
    return (status, reason, sha, size, utc, license_uri, sec, para)


def set_screen(db, pmcid, screen):
    db.execute("UPDATE candidate SET status=?,reason=?,response_sha256=?,response_bytes=?,"
               "retrieved_utc=?,license_uri=?,section_count=?,paragraph_count=? WHERE pmcid=?",
               (*screen, pmcid))


def validate(db):
    """Physical, relational and logical verification; no implicit migration."""
    require(db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION, "schema_version_mismatch")
    tables = {r[0]: r[1] for r in db.execute("SELECT name,type FROM sqlite_master "
                                            "WHERE name NOT LIKE 'sqlite_%'")}
    require(tables == {"run": "table", "candidate": "table", "attempt": "table"}, "unexpected_schema")
    require([r[0] for r in db.execute("PRAGMA integrity_check")] == ["ok"], "database_integrity_failed")
    require(not db.execute("PRAGMA foreign_key_check").fetchall(), "foreign_key_check_failed")
    config = read_config(db)
    rows = candidate_rows(db)
    ids = [r["pmcid"] for r in rows]
    validate_config(config, ids)
    require([r["ordinal"] for r in rows] == list(range(len(rows))), "invalid_ordinal")
    reserved_count = 0
    for r in rows:
        status, reason, review = r["status"], r["reason"], r["review_decision"]
        require(status in STATUSES and review in REVIEWS, "invalid_candidate_state")
        attempts = list(db.execute("SELECT * FROM attempt WHERE pmcid=? ORDER BY seq", (r["pmcid"],)))
        require([a["seq"] for a in attempts] == list(range(1, len(attempts)+1))
                and len(attempts) <= MAX_ATTEMPTS, "attempt_sequence_invalid")
        for a in attempts:
            require(isinstance(a["started_utc"], str) and UTC.fullmatch(a["started_utc"]),
                    "invalid_attempt_time")
            if a["outcome"] == "RESERVED":
                reserved_count += 1
                require(a["ended_utc"] is None and a["reason"] is None and a["seq"] == len(attempts),
                        "invalid_reservation")
            else:
                require(isinstance(a["ended_utc"], str) and UTC.fullmatch(a["ended_utc"]),
                        "invalid_attempt_end")
                valid = (a["outcome"] in ("CANDIDATE","SCREENED_OUT") and a["reason"] in SCREEN_REASONS
                         or a["outcome"] == "RETRYABLE_ERROR" and a["reason"] in RETRY_REASONS
                         or a["outcome"] == "BLOCKED" and a["reason"] in BLOCK_REASONS)
                require(valid, "invalid_attempt_outcome")
        if config["mode"] == "pilot_import":
            require(r["origin"] == "pilot" and not attempts and status in ("CANDIDATE","SCREENED_OUT")
                    and is_hash(r["review_row_sha256"]), "invalid_import_state")
            require((review == "EXCLUDED_BY_PILOT") == (status == "SCREENED_OUT"), "import_review_mismatch")
            require((review in ("HOLD","PROVISIONAL_SOURCE_PASS") and
                    isinstance(r["reviewed_date"], str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["reviewed_date"]))
                    or (review in ("PENDING","EXCLUDED_BY_PILOT") and r["reviewed_date"] is None),
                    "invalid_review_date")
        else:
            require(r["origin"] == "synthetic" and review == "PENDING" and
                    r["reviewed_date"] is None and r["review_row_sha256"] is None, "synthetic_review_invalid")
            completed = [a for a in attempts if a["outcome"] != "RESERVED"]
            require(all(a["outcome"] == "RETRYABLE_ERROR" for a in completed[:-1]),
                    "attempt_after_terminal")
            require((not completed and status == "PENDING" and reason is None)
                    or (completed and (status,reason) == (completed[-1]["outcome"],completed[-1]["reason"])),
                    "candidate_attempt_mismatch")
            if attempts and attempts[-1]["outcome"] == "RESERVED":
                require(status in ("PENDING","RETRYABLE_ERROR"), "reservation_after_terminal")
            if status == "RETRYABLE_ERROR":
                require(len(completed) < MAX_ATTEMPTS, "retry_budget_inconsistent")
        values = (r["response_sha256"],r["response_bytes"],r["retrieved_utc"],
                  r["license_uri"],r["section_count"],r["paragraph_count"])
        if status in ("CANDIDATE","SCREENED_OUT"):
            normalize_screen(dict(status="candidate" if status == "CANDIDATE" else "rejected",
                reason=reason,manual_review="pending" if status == "CANDIDATE" else "not_approved",
                response_sha256=values[0],response_bytes=values[1],retrieved_utc=values[2],
                license_uri=values[3],case_section_count=values[4],case_paragraph_count=values[5]))
        else:
            require(all(v is None for v in values), "unexpected_response_fields")
    require(reserved_count <= 1, "multiple_inflight_attempts")
    return config


def summary(db):
    config = read_config(db)
    counts = {k: 0 for k in STATUSES}
    reviews = {k: 0 for k in REVIEWS}
    for row in candidate_rows(db):
        counts[row["status"]] += 1
        reviews[row["review_decision"]] += 1
    return {"run_id": config["run_id"], "mode": config["mode"], "selected_count": sum(counts.values()),
            "acquisition_counts": counts, "review_counts": reviews, "release_approved": 0,
            "reserved_attempts": db.execute("SELECT COUNT(*) FROM attempt WHERE outcome='RESERVED'").fetchone()[0],
            "attempt_count": db.execute("SELECT COUNT(*) FROM attempt").fetchone()[0]}
