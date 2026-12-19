"""Versioned live acquisition ledger, with request reservations and replayed state.

Historical v0.2.0 remains immutable. This ledger is intentionally metadata-only.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import tempfile
import uuid
import re

from . import state, checkpoints as old_cp, live_client as client

VERSION="0.3.0"
SCHEMA_VERSION=2
MAX_ATTEMPTS=3
MODULES=("live_client.py","live_state.py","live_runner.py","live_checkpoints.py","live_cli.py")
SCHEMA="""
CREATE TABLE run (
  singleton INTEGER PRIMARY KEY CHECK(singleton=1),
  config TEXT NOT NULL,
  seed_rows TEXT NOT NULL
);
CREATE TABLE request (
  seq INTEGER PRIMARY KEY CHECK(seq>0),
  kind TEXT NOT NULL CHECK(kind IN ('SEARCH','FETCH')),
  ids TEXT NOT NULL,
  started_ms INTEGER NOT NULL,
  outcome TEXT NOT NULL CHECK(outcome IN ('RESERVED','SUCCESS','RETRY','BLOCKED')),
  finished_ms INTEGER,
  reason TEXT,
  delay_ms INTEGER,
  result TEXT
);
"""


def code_digest():
    root=Path(__file__).parent
    return state.digest(state.canonical({
        "legacy":state.code_digest(),
        **{n:state.file_digest(root/n) for n in MODULES}
    }))


def to_text(value):
    return state.canonical(value).decode("ascii")


def initialize(path, seed_archive, seed_sha256, seed_run_id, *, year=2024, count=10):
    """Verify and bridge a historical-only checkpoint into a new live ledger."""
    path=Path(path)
    state.require(not path.exists(),"live_database_exists")
    query=client.query_for(year)
    state.require(type(count) is int and 1<=count<state.MAX_COHORT,"invalid_new_candidate_count")
    state.require(isinstance(seed_run_id,str) and re.fullmatch(r"[0-9a-f]{32}",seed_run_id),
                  "seed_run_id_required")
    with tempfile.TemporaryDirectory() as tmp:
        seed=Path(tmp)/"seed.sqlite3"
        old_cp.restore(seed_archive,seed,expected_sha256=seed_sha256,expected_run_id=seed_run_id)
        with state.database(seed,readonly=True) as db:
            cfg=state.validate(db)
            state.require(cfg["mode"]=="pilot_import","historical_seed_required")
            rows=state.candidate_rows(db)
    state.require(count+len(rows)<=state.MAX_COHORT,"cohort_budget_exceeded")
    config={"schema_version":SCHEMA_VERSION,"pipeline_version":VERSION,"mode":"live_acquisition",
        "run_id":uuid.uuid4().hex,"code_sha256":code_digest(),
        "seed_archive_sha256":seed_sha256,"seed_run_id":seed_run_id,
        "seed_rows_sha256":state.digest(state.canonical(rows)),
        "year":year,"query":query,"target_new":count,"retmax":count+len(rows),
        "max_batch":client.MAX_BATCH,"max_attempts":MAX_ATTEMPTS}
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb"):
        pass
    try:
        with state.database(path) as db:
            db.execute("PRAGMA journal_mode=DELETE")
            db.executescript(SCHEMA)
            db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            with state.transaction(db):
                db.execute("INSERT INTO run VALUES(1,?,?)",(to_text(config),to_text(rows)))
            view=validate(db)
            return summary(view)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _base(db):
    state.require(db.execute("PRAGMA user_version").fetchone()[0]==SCHEMA_VERSION,"live_schema_mismatch")
    tables={r[0]:r[1] for r in db.execute("SELECT name,type FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
    state.require(tables=={"run":"table","request":"table"},"unexpected_live_schema")
    state.require([r[0] for r in db.execute("PRAGMA integrity_check")]==["ok"],"live_integrity_failed")
    records=db.execute("SELECT * FROM run").fetchall()
    state.require(len(records)==1 and records[0]["singleton"]==1,"invalid_live_run")
    cfg=old_cp.strict_json(records[0]["config"])
    rows=old_cp.strict_json(records[0]["seed_rows"])
    state.require(isinstance(cfg,dict) and set(cfg)=={
        "schema_version","pipeline_version","mode","run_id","code_sha256",
        "seed_archive_sha256","seed_run_id","seed_rows_sha256","year","query",
        "target_new","retmax","max_batch","max_attempts"},"invalid_live_config")
    state.require(cfg["schema_version"]==SCHEMA_VERSION and cfg["pipeline_version"]==VERSION
                  and cfg["mode"]=="live_acquisition" and cfg["code_sha256"]==code_digest()
                  and cfg["max_batch"]==client.MAX_BATCH and cfg["max_attempts"]==MAX_ATTEMPTS,
                  "incompatible_live_code_or_config")
    state.require(all(isinstance(cfg[k],str) and re.fullmatch(r"[0-9a-f]{32}",cfg[k])
                      for k in ("run_id","seed_run_id")) and state.is_hash(cfg["seed_archive_sha256"]),
                  "invalid_live_provenance")
    state.require(isinstance(rows,list) and cfg["seed_rows_sha256"]==state.digest(state.canonical(rows)),
                  "historical_seed_digest_mismatch")
    # The complete old rows were checked by the v0.2.0 restorer before import.
    ids=state.cohort_ids(r["pmcid"] for r in rows)
    state.require([r["ordinal"] for r in rows]==list(range(len(rows))) and
                  all(r["origin"]=="pilot" and r["status"] in ("CANDIDATE","SCREENED_OUT")
                      and r["review_decision"] in state.REVIEWS and state.is_hash(r["review_row_sha256"])
                      for r in rows),"invalid_historical_seed_rows")
    state.require(type(cfg["target_new"]) is int and 1<=cfg["target_new"]<=state.MAX_COHORT-len(ids)
                  and cfg["retmax"]==len(ids)+cfg["target_new"]
                  and cfg["query"]==client.query_for(cfg["year"]),"invalid_discovery_config")
    return cfg,rows,ids


def _response(meta):
    state.require(state.is_hash(meta.get("response_sha256")) and
                  type(meta.get("response_bytes")) is int and 1<=meta["response_bytes"]<=client.MAX_BYTES,
                  "invalid_live_response_metadata")


def _search_result(result,cfg,seed_ids):
    state.require(isinstance(result,dict) and set(result)=={
        "response_sha256","response_bytes","reported_hits","returned_ids","selected_ids",
        "translation_sha256"},"invalid_discovery_result")
    _response(result)
    returned=state.cohort_ids(result["returned_ids"])
    expected=[i for i in returned if i not in set(seed_ids)][:cfg["target_new"]]
    state.require(len(returned)<=cfg["retmax"] and type(result["reported_hits"]) is int and
                  result["reported_hits"]>=len(returned) and bool(expected) and
                  expected==result["selected_ids"],"discovery_selection_mismatch")
    state.require(result["translation_sha256"] is None or state.is_hash(result["translation_sha256"]),
                  "invalid_translation_digest")
    return expected


def _fetch_result(result,ids):
    state.require(isinstance(result,dict) and set(result)=={"response_sha256","response_bytes","articles"},
                  "invalid_batch_result")
    _response(result)
    articles=result["articles"]
    state.require(isinstance(articles,list) and [a.get("pmcid") for a in articles]==ids,
                  "invalid_batch_result_ids")
    for row in articles:
        state.require(set(row)=={"pmcid","status","reason","article_xml_sha256","article_xml_bytes",
            "retrieved_utc","license_uri","section_count","paragraph_count"},"invalid_live_article_metadata")
        status,reason=row["status"],row["reason"]
        state.require(status in ("CANDIDATE","SCREENED_OUT") and reason in client.SCREEN_REASONS and
                      (status=="CANDIDATE")==(reason=="manual_review_required"),"invalid_live_screen")
        # Reuse legacy validation for screened-out notices with a conservative equivalent
        # reason; preserve the actual more specific reason in the live event.
        state.normalize_screen({
            "status":"candidate" if status=="CANDIDATE" else "rejected",
            "reason":"excluded_article_type" if reason=="publication_notice_signal" else reason,
            "manual_review":"pending" if status=="CANDIDATE" else "not_approved",
            "response_sha256":row["article_xml_sha256"],"response_bytes":row["article_xml_bytes"],
            "retrieved_utc":row["retrieved_utc"],"license_uri":row["license_uri"],
            "case_section_count":row["section_count"],"case_paragraph_count":row["paragraph_count"]})
    return articles


def validate(db):
    """Replay bounded immutable request history, rejecting impossible transitions."""
    cfg,seed,seed_ids=_base(db)
    discovered=None
    search_attempts=0
    per_id={}
    statuses={}
    articles={}
    blocked=False
    inflight=None
    not_before=0
    requests=[dict(r) for r in db.execute("SELECT * FROM request ORDER BY seq")]
    state.require(len(requests)<=MAX_ATTEMPTS*(cfg["target_new"]+1),"request_budget_exceeded")
    for seq,event in enumerate(requests,1):
        state.require(event["seq"]==seq and inflight is None and not blocked,"event_after_stop")
        start=event["started_ms"]
        state.require(type(start) is int and start>=not_before,"request_before_cooldown")
        ids=old_cp.strict_json(event["ids"])
        kind=event["kind"]
        if kind=="SEARCH":
            state.require(discovered is None and ids==[] and search_attempts<MAX_ATTEMPTS,
                          "invalid_search_reservation")
            search_attempts+=1
            exhausted=search_attempts==MAX_ATTEMPTS
        else:
            state.require(kind=="FETCH" and discovered is not None and isinstance(ids,list) and
                          1<=len(ids)<=client.MAX_BATCH,"invalid_fetch_reservation")
            pending=[i for i in discovered if statuses[i] in ("PENDING","RETRYABLE_ERROR")]
            state.require(ids==pending[:len(ids)] and all(per_id[i]<MAX_ATTEMPTS for i in ids),
                          "invalid_fetch_order_or_budget")
            for i in ids:
                per_id[i]+=1
            exhausted=any(per_id[i]==MAX_ATTEMPTS for i in ids)
        outcome=event["outcome"]
        if outcome=="RESERVED":
            state.require(all(event[k] is None for k in ("finished_ms","reason","delay_ms","result")),
                          "invalid_inflight_request")
            inflight=event
            continue
        end=event["finished_ms"]
        state.require(type(end) is int and end>=start,"invalid_request_finish")
        not_before=end+client.MIN_INTERVAL_MS
        if outcome=="SUCCESS":
            state.require(event["reason"] is None and event["delay_ms"] is None and event["result"] is not None,
                          "invalid_success_request")
            result=old_cp.strict_json(event["result"])
            if kind=="SEARCH":
                discovered=_search_result(result,cfg,seed_ids)
                per_id={i:0 for i in discovered}
                statuses={i:"PENDING" for i in discovered}
            else:
                for a in _fetch_result(result,ids):
                    statuses[a["pmcid"]]=a["status"]
                    articles[a["pmcid"]]=a
        elif outcome=="RETRY":
            delay=event["delay_ms"]
            state.require(event["reason"] in client.RETRY_CODES and event["result"] is None and
                          type(delay) is int and client.DEFAULT_RETRY_MS<=delay<=client.MAX_RETRY_MS,
                          "invalid_retry_request")
            not_before=max(not_before,end+delay)
            blocked=exhausted
            for i in ids:
                statuses[i]="BLOCKED" if exhausted else "RETRYABLE_ERROR"
        else:
            state.require(outcome=="BLOCKED" and event["reason"] in client.BLOCK_CODES and
                          event["delay_ms"] is None and event["result"] is None,"invalid_blocked_request")
            blocked=True
            for i in ids:
                statuses[i]="BLOCKED"
    return {"config":cfg,"seed_rows":seed,"seed_ids":seed_ids,"discovered":discovered,
            "statuses":statuses,"articles":articles,"per_id":per_id,"search_attempts":search_attempts,
            "blocked":blocked,"inflight":inflight,"not_before_ms":not_before,"requests":requests}


def summary(view):
    cfg=view["config"]
    old=Counter(r["status"] for r in view["seed_rows"])
    review=Counter(r["review_decision"] for r in view["seed_rows"])
    new=Counter(view["statuses"].values())
    events=view["requests"]
    last=events[-1] if events else None
    discovery=next((old_cp.strict_json(e["result"]) for e in events
                    if e["kind"]=="SEARCH" and e["outcome"]=="SUCCESS"),None)
    return {"run_id":cfg["run_id"],"mode":cfg["mode"],"year":cfg["year"],"query":cfg["query"],
        "seed_count":len(view["seed_rows"]),"seed_review_counts":{k:review[k] for k in state.REVIEWS},
        "seed_acquisition_counts":{k:old[k] for k in state.STATUSES},
        "target_new":cfg["target_new"],"discovery_frozen":view["discovered"] is not None,
        "new_selected_count":len(view["discovered"] or []),
        "frozen_new_ids":view["discovered"] or [],
        "search_reported_hits":None if discovery is None else discovery["reported_hits"],
        "search_returned_count":None if discovery is None else len(discovery["returned_ids"]),
        "search_translation_sha256":None if discovery is None else discovery["translation_sha256"],
        "new_acquisition_counts":{k:new[k] for k in state.STATUSES},
        "new_candidate_manual_review_pending":new["CANDIDATE"],"release_approved":0,
        "request_attempt_count":len(events),"search_attempt_count":view["search_attempts"],
        "article_attempt_count":sum(view["per_id"].values()),
        "reserved_request_count":int(view["inflight"] is not None),
        "last_request_outcome":None if last is None else last["outcome"],
        "last_request_reason":None if last is None else last["reason"],
        "blocked":view["blocked"],"not_before_ms":view["not_before_ms"]}


def reserve(db,kind,limit,clock=client.now_ms):
    """Commit a reservation before any I/O; exactly one in-flight request allowed."""
    state.require(kind in ("SEARCH","FETCH") and type(limit) is int and
                  1<=limit<=client.MAX_BATCH,"invalid_request_kind_or_limit")
    with state.transaction(db):
        view=validate(db)
        state.require(view["inflight"] is None,"unfinished_request_recover_explicitly")
        state.require(not view["blocked"],"blocked_run_requires_operator_review")
        if kind=="SEARCH":
            if view["discovered"] is not None:
                return None
            ids=[]
        else:
            state.require(view["discovered"] is not None,"discovery_not_frozen")
            ids=[i for i in view["discovered"] if view["statuses"][i] in
                 ("PENDING","RETRYABLE_ERROR")][:limit]
            if not ids:
                return None
        stamp=clock()
        state.require(type(stamp) is int and stamp>=view["not_before_ms"],"cooldown_active")
        seq=len(view["requests"])+1
        db.execute("INSERT INTO request(seq,kind,ids,started_ms,outcome) VALUES(?,?,?,?,'RESERVED')",
                   (seq,kind,to_text(ids),stamp))
        validate(db)
        return seq,ids,view["config"],view["seed_ids"]


def finish(db,seq,*,result=None,failure=None,clock=client.now_ms):
    state.require((result is None)!=(failure is None),"one_live_result_required")
    with state.transaction(db):
        view=validate(db)
        e=view["inflight"]
        state.require(e is not None and e["seq"]==seq,"stale_live_reservation")
        end=clock()
        state.require(type(end) is int and end>=e["started_ms"],"clock_moved_backwards")
        if result is not None:
            outcome,reason,delay,data="SUCCESS",None,None,to_text(result)
        else:
            code=failure.code
            if code in client.RETRY_CODES and type(failure.retry_ms) is int and (
                client.DEFAULT_RETRY_MS<=failure.retry_ms<=client.MAX_RETRY_MS):
                outcome,reason,delay,data="RETRY",code,failure.retry_ms,None
            else:
                outcome,reason,delay,data="BLOCKED",code if code in client.BLOCK_CODES else "unclassified_client_error",None,None
        db.execute("UPDATE request SET outcome=?,finished_ms=?,reason=?,delay_ms=?,result=? WHERE seq=?",
                   (outcome,end,reason,delay,data,seq))
        return validate(db)
