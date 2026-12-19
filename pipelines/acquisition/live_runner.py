"""One bounded request per call; no automatic loops or silent retries."""
from . import state, live_state as ledger, live_client as client


def run_once(path, kind, adapter, *, limit=5, clock=client.now_ms):
    with state.database(path) as db:
        reservation=ledger.reserve(db,kind,limit,clock)
        if reservation is None:
            return {"attempted_ids":[],"request_made":False,**ledger.summary(ledger.validate(db))}
        seq,ids,cfg,seed_ids=reservation
        try:
            if kind=="SEARCH":
                raw=adapter.search(cfg["query"],cfg["retmax"])
                result=client.parse_search(raw,cfg["retmax"],seed_ids,cfg["target_new"])
            else:
                raw=adapter.fetch(ids)
                result=client.parse_batch(raw,ids)
        except client.RequestFailure as fail:
            view=ledger.finish(db,seq,failure=fail,clock=clock)
        except (ValueError,TypeError,AttributeError,RecursionError):
            # Never store exception strings, raw responses, request URLs or contact.
            view=ledger.finish(db,seq,failure=client.RequestFailure("unclassified_client_error"),clock=clock)
        else:
            view=ledger.finish(db,seq,result=result,clock=clock)
        # OS/process termination leaves the reserved row committed for explicit recovery.
        return {"attempted_ids":ids,"request_made":True,**ledger.summary(view)}


def recover_interrupted(path, *, previous_writer_stopped=False, clock=client.now_ms):
    state.require(previous_writer_stopped is True,"confirm_previous_writer_stopped")
    with state.database(path) as db:
        view=ledger.validate(db)
        e=view["inflight"]
        if e is not None:
            view=ledger.finish(db,e["seq"],failure=client.RequestFailure(
                "interrupted",client.DEFAULT_RETRY_MS),clock=clock)
        return {"recovered_reservations":int(e is not None),**ledger.summary(view)}
