"""Offline-only mock runner; the F1C-1 CLI cannot call the network."""
from __future__ import annotations

from . import f1_pilot as pilot, state

MAX_BATCH = 20


def demo_xml(pmcid):
    state.cohort_ids([pmcid])
    return (f'<article xmlns:xlink="http://www.w3.org/1999/xlink" article-type="case-report">'
            f'<front><article-meta><article-id pub-id-type="pmc">{pmcid}</article-id>'
            '<permissions><license xlink:href="https://creativecommons.org/licenses/by/4.0/"/>'
            '</permissions></article-meta></front>'
            '<body><sec><title>Case presentation</title><p>SYNTHETIC_ONLY_TEST_NARRATIVE</p>'
            '</sec></body></article>').encode()


def init_demo(path, count=10):
    state.require(type(count) is int and 1 <= count <= state.MAX_COHORT, "invalid_demo_size")
    ids = [f"PMC{i}" for i in range(1,count+1)]
    return state.create(path,ids,state.config_for(ids,"synthetic"))


def ensure_demo(db):
    state.require(state.read_config(db)["mode"]=="synthetic", "live_acquisition_disabled")


def reserve(db):
    """Reserve one attempt before simulated I/O; a crash consumes budget."""
    with state.transaction(db):
        ensure_demo(db)
        state.require(not db.execute("SELECT 1 FROM attempt WHERE outcome='RESERVED'").fetchone(),
                      "unfinished_attempt_requires_explicit_recovery")
        state.require(not db.execute("SELECT 1 FROM candidate WHERE status='BLOCKED'").fetchone(),
                      "blocked_run_requires_operator_review")
        row = db.execute("SELECT pmcid FROM candidate WHERE status IN ('PENDING','RETRYABLE_ERROR')"
                         " ORDER BY ordinal LIMIT 1").fetchone()
        if row is None:
            return None
        pmcid = row["pmcid"]
        seq = db.execute("SELECT COUNT(*)+1 FROM attempt WHERE pmcid=?",(pmcid,)).fetchone()[0]
        state.require(seq <= state.MAX_ATTEMPTS, "retry_budget_exhausted")
        db.execute("INSERT INTO attempt VALUES(?,?,'RESERVED',NULL,?,NULL)",(pmcid,seq,pilot.utc_now()))
        return pmcid,seq


def finish(db, reservation, *, screen=None, error=None):
    pmcid,seq = reservation
    state.require((screen is None) != (error is None), "one_result_required")
    with state.transaction(db):
        ensure_demo(db)
        a = db.execute("SELECT outcome FROM attempt WHERE pmcid=? AND seq=?",reservation).fetchone()
        state.require(a is not None and a["outcome"]=="RESERVED", "stale_or_missing_reservation")
        if screen is not None:
            # normalize_screen constructs this tuple; do not persist arbitrary text.
            status,reason,*_ = screen
            state.require(status in ("CANDIDATE","SCREENED_OUT") and reason in state.SCREEN_REASONS,
                          "invalid_screen_completion")
            state.set_screen(db,pmcid,screen)
        else:
            if error in state.RETRY_REASONS:
                status,reason = ("RETRYABLE_ERROR",error) if seq < state.MAX_ATTEMPTS else (
                    "BLOCKED","retry_budget_exhausted")
            else:
                status,reason = "BLOCKED", error if error in state.BLOCK_REASONS else "unclassified_fetch_error"
            db.execute("UPDATE candidate SET status=?,reason=? WHERE pmcid=?",(status,reason,pmcid))
        db.execute("UPDATE attempt SET outcome=?,reason=?,ended_utc=? WHERE pmcid=? AND seq=?",
                   (status,reason,pilot.utc_now(),pmcid,seq))
        state.validate(db)
    return status


def recover_interrupted(db_path):
    """Only call after confirming previous writer has stopped."""
    with state.database(db_path) as db:
        state.validate(db)
        ensure_demo(db)
        attempts = list(db.execute("SELECT pmcid,seq FROM attempt WHERE outcome='RESERVED'"))
        if not attempts:
            return 0
        finish(db,tuple(attempts[0]),error="interrupted")
        return 1


def run_mock_batch(db_path, limit, *, fetch=None):
    """At most 20 synthetic fetch attempts. Injection is for offline tests only."""
    state.require(type(limit) is int and 1 <= limit <= MAX_BATCH, "invalid_batch_limit")
    if fetch is None:
        fetch = lambda uid: demo_xml("PMC" + uid)
    processed = []
    with state.database(db_path) as db:
        state.validate(db)
        ensure_demo(db)
        for _ in range(limit):
            reservation = reserve(db)
            if reservation is None:
                break
            pmcid,seq = reservation
            try:
                raw = fetch(pmcid[3:])
            except pilot.AcquisitionError as exc:
                status = finish(db,reservation,error=str(exc))
            else:
                try:
                    screen = state.screen_data(pmcid,raw)
                except (state.StateError, TypeError, AttributeError):
                    status = finish(db,reservation,error="unsafe_screen_result")
                else:
                    # Unsafe XML and wrong IDs must stop, not count as normal
                    # article ineligibility; preserve only the safe reason.
                    unsafe = {"xml_too_large","unsupported_expat_version","unsafe_xml_entity_or_encoding",
                              "invalid_xml","unexpected_xml_root","unexpected_article_count",
                              "missing_article_metadata","pmcid_mismatch_or_missing"}
                    if screen[1] in unsafe:
                        status = finish(db,reservation,error="unsafe_screen_result")
                    else:
                        status = finish(db,reservation,screen=screen)
            processed.append(pmcid)
            if status in ("RETRYABLE_ERROR","BLOCKED"):
                break
        return {"attempted_this_batch":processed, **state.summary(db)}
