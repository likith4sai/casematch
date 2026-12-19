"""Versioned live snapshots; use the legacy bounded ZIP contract, not its schema."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile

from . import state, checkpoints as cp, live_state as live

FILES={"live.sqlite3","config.json","candidate_ids.json","summary.json"}


def describe(db,parent):
    state.require(parent is None or state.is_hash(parent),"invalid_parent_digest")
    view=live.validate(db)
    return {"config.json":state.canonical(view["config"]),
            "candidate_ids.json":state.canonical(view["seed_ids"]+(view["discovered"] or [])),
            "summary.json":state.canonical({"parent_archive_sha256":parent,**live.summary(view)})}


def inspect(payload,target,run_id=None,expected_parent=None):
    target.write_bytes(payload["live.sqlite3"])
    with state.database(target,readonly=True) as db:
        info=cp.strict_json(payload["summary.json"])
        state.require(isinstance(info,dict) and "parent_archive_sha256" in info,"invalid_live_summary")
        parent=info["parent_archive_sha256"]
        state.require(expected_parent is None or expected_parent==parent,"live_parent_mismatch")
        state.require(run_id is None or info.get("run_id")==run_id,"live_run_id_mismatch")
        for name,data in describe(db,parent).items():
            state.require(data==payload[name],"live_snapshot_metadata_mismatch")
        return info


def checkpoint(path,target,*,parent_sha256=None):
    target=Path(target)
    state.require(not target.exists(),"live_checkpoint_exists")
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        tmp=Path(tmp)
        backup=tmp/"live.sqlite3"
        with state.database(path,readonly=True) as db:
            live.validate(db)
            with closing(sqlite3.connect(backup)) as dest:
                db.backup(dest)
        with state.database(backup,readonly=True) as db:
            payload=describe(db,parent_sha256)
        payload["live.sqlite3"]=cp.read_bounded(backup,cp.MAX_MEMBER)
        archive=tmp/"checkpoint.zip"
        cp.write_archive(archive,payload)
        sha=state.file_digest(archive)
        info=inspect(cp.verified_payload(archive,sha,FILES),tmp/"verified.sqlite3")
        cp.publish_new(archive,target)
        return {"archive_sha256":sha,**info}


def restore(archive,target,*,expected_sha256,expected_run_id,expected_parent_sha256=None):
    target=Path(target)
    state.require(not target.exists(),"live_restore_target_exists")
    state.require(isinstance(expected_run_id,str) and bool(expected_run_id),"live_run_id_required")
    payload=cp.verified_payload(archive,expected_sha256,FILES)
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        temp=Path(folder)/"restore.sqlite3"
        info=inspect(payload,temp,expected_run_id,expected_parent_sha256)
        cp.publish_new(temp,target)
        return {"archive_sha256":expected_sha256,**info}
