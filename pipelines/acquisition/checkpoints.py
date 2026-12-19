"""Bounded, exact-member ZIP verification and SQLite snapshots (metadata only)."""
from __future__ import annotations
from contextlib import closing
import io
import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import zipfile

from . import state

MAX_ARCHIVE = 16 * 1024 * 1024
MAX_MEMBER = 8 * 1024 * 1024
PILOT_FILES = {"search.json", "records.jsonl", "summary.json", "review.csv"}
FILES = {"acquisition.sqlite3", "config.json", "candidate_ids.json", "summary.json"}


def read_bounded(path, limit=MAX_ARCHIVE):
    with Path(path).open("rb") as f:
        data = f.read(limit + 1)
    state.require(len(data) <= limit, "file_size_limit")
    return data


def strict_json(data):
    def unique(pairs):
        obj = {}
        for k, v in pairs:
            state.require(k not in obj, "duplicate_json_key")
            obj[k] = v
        return obj
    try:
        return json.loads(data, object_pairs_hook=unique,
                          parse_constant=lambda _: (_ for _ in ()).throw(state.StateError("invalid_json_constant")))
    except (ValueError, UnicodeError) as e:
        if isinstance(e, state.StateError):
            raise
        raise state.StateError("invalid_json") from None


def verified_payload(archive, expected_sha256, expected_files):
    """Read only the known members into bounded memory; never extract ZIP paths."""
    state.require(state.is_hash(expected_sha256), "expected_archive_hash_required")
    raw = read_bounded(archive)
    state.require(state.digest(raw) == expected_sha256, "archive_sha256_mismatch")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            expected_names = {"manifest.json"} | {"payload/" + n for n in expected_files}
            infos = z.infolist()
            state.require(len(infos) == len(expected_names) and
                          {i.filename for i in infos} == expected_names, "unexpected_zip_members")
            for i in infos:
                kind = stat.S_IFMT(i.external_attr >> 16)
                state.require(i.file_size <= MAX_MEMBER and not i.is_dir() and
                              not i.flag_bits & 1 and kind in (0, stat.S_IFREG), "unsafe_zip_member")
            state.require(sum(i.file_size for i in infos) <= MAX_ARCHIVE, "zip_expansion_limit")
            manifest = strict_json(z.read("manifest.json"))
            state.require(isinstance(manifest, dict) and set(manifest) == {"schema_version","files"}
                          and type(manifest["schema_version"]) is int and manifest["schema_version"] == 1
                          and isinstance(manifest["files"], dict)
                          and set(manifest["files"]) == expected_files, "invalid_manifest")
            result = {}
            for name in sorted(expected_files):
                payload = z.read("payload/" + name)
                expected = manifest["files"][name]
                state.require(isinstance(expected, dict) and set(expected) == {"bytes","sha256"}
                              and type(expected["bytes"]) is int and expected["bytes"] == len(payload)
                              and expected["sha256"] == state.digest(payload), "payload_integrity_failed")
                result[name] = payload
            return result
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, OSError):
        raise state.StateError("invalid_checkpoint_zip") from None


def publish_new(temp, target):
    """Atomic no-clobber publication on the same local filesystem."""
    os.link(temp, target)  # fails if target already exists; never replaces a checkpoint


def write_archive(path, payload):
    manifest = {"schema_version": 1, "files": {
        n: {"bytes": len(b), "sha256": state.digest(b)} for n,b in payload.items()}}
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for n,b in sorted(payload.items()):
            z.writestr("payload/" + n,b)
        z.writestr("manifest.json",state.canonical(manifest))


def describe_snapshot(db, parent_sha256):
    state.require(parent_sha256 is None or state.is_hash(parent_sha256), "invalid_parent_digest")
    config = state.validate(db)
    return {
        "config.json":state.canonical(config),
        "candidate_ids.json":state.canonical([r["pmcid"] for r in state.candidate_rows(db)]),
        "summary.json":state.canonical({"parent_archive_sha256": parent_sha256, **state.summary(db)}),
    }


def inspect_snapshot(payload, path, *, expected_run_id=None, expected_parent_sha256=None):
    """Check the restored DB against redundant frozen artifacts before publishing."""
    path.write_bytes(payload["acquisition.sqlite3"])
    try:
        with state.database(path, readonly=True) as db:
            info = strict_json(payload["summary.json"])
            state.require(isinstance(info, dict) and "parent_archive_sha256" in info, "invalid_summary")
            parent = info["parent_archive_sha256"]
            if expected_parent_sha256 is not None:
                state.require(parent == expected_parent_sha256, "parent_archive_mismatch")
            actual = describe_snapshot(db, parent)
            for name, data in actual.items():
                state.require(payload[name] == data, "snapshot_metadata_mismatch")
            if expected_run_id is not None:
                state.require(info["run_id"] == expected_run_id, "run_id_mismatch")
            return info
    except sqlite3.DatabaseError:
        raise state.StateError("database_integrity_failed") from None


def checkpoint(db_path, target, *, parent_sha256=None):
    """Backup a consistent standalone SQLite DB, verify and publish a new ZIP."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    state.require(not target.exists(), "checkpoint_exists")
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        tmp = Path(tmp)
        backup = tmp / "backup.sqlite3"
        with state.database(db_path, readonly=True) as source:
            state.validate(source)
            with closing(sqlite3.connect(backup)) as dest:
                source.backup(dest)
        with state.database(backup, readonly=True) as db:
            payload = describe_snapshot(db, parent_sha256)
        payload["acquisition.sqlite3"] = read_bounded(backup, MAX_MEMBER)
        pending = tmp / "checkpoint.zip"
        write_archive(pending, payload)
        sha = state.file_digest(pending)
        verified = verified_payload(pending, sha, FILES)
        info = inspect_snapshot(verified, tmp / "verified.sqlite3")
        publish_new(pending, target)
    return {"archive_sha256":sha, **info}


def restore(archive, target, *, expected_sha256, expected_run_id=None, expected_parent_sha256=None):
    target = Path(target)
    state.require(not target.exists(), "restore_target_exists")
    payload = verified_payload(archive, expected_sha256, FILES)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        temp = Path(folder) / "restore.sqlite3"
        info = inspect_snapshot(payload, temp, expected_run_id=expected_run_id,
                                expected_parent_sha256=expected_parent_sha256)
        publish_new(temp, target)
    return {"archive_sha256":expected_sha256, **info}
