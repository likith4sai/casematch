"""Frozen F5 research protocol. Local inputs only; never imported by the application."""
import json
from pathlib import Path
from scripts.f3a import ROOT, DATA, LOCK, HASHES, digest, source_hash, selected, require

PLAN_FILE = ROOT / "evaluation/f5-plan.json"
PLAN = json.loads(PLAN_FILE.read_bytes())
OUT = DATA / "f5-test-v1"


def verify():
    for file, expected in PLAN["source_sha256"].items():
        require(source_hash(ROOT/file) == expected, "Frozen source changed: " + file)
    for file, expected in HASHES.items():
        require(digest(DATA/file) == expected, "Pinned input changed: " + file)


def reserved():
    lock = json.loads(LOCK.read_bytes())
    qids = [q for q in lock["split"]["test"] if q not in lock["no_other_positive"]]
    require(len(qids) == 87 and not set(qids) & set(lock["split"]["development"]), "Wrong split")
    texts = {row["id"]:row["text"] for row in selected("query.jsonl","id",qids)}
    require(set(texts) == set(qids), "Missing query")
    return {q:texts[q] for q in qids}


def offline_linux():
    """Block new sockets and outgoing connections before loading any ML runtime."""
    import ctypes as c
    import errno
    import os
    import socket
    os.environ.update(ORT_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_TELEMETRY="1")
    s = c.CDLL("libseccomp.so.2")
    s.seccomp_init.argtypes = [c.c_uint32]
    s.seccomp_init.restype = c.c_void_p
    s.seccomp_rule_add.argtypes = [c.c_void_p,c.c_uint32,c.c_int,c.c_uint]
    s.seccomp_load.argtypes = [c.c_void_p]
    s.seccomp_release.argtypes = [c.c_void_p]
    s.seccomp_syscall_resolve_name.argtypes = [c.c_char_p]
    ctx = s.seccomp_init(0x7fff0000)
    require(bool(ctx), "Seccomp unavailable")
    for name in (b"socket", b"connect"):
        nr = s.seccomp_syscall_resolve_name(name)
        require(nr >= 0 and s.seccomp_rule_add(ctx,0x50000|errno.EPERM,nr,0)==0, "Network isolation failed")
    require(s.seccomp_load(ctx)==0, "Network isolation failed")
    s.seccomp_release(ctx)
    try:
        probe = socket.socket()
    except PermissionError:
        return
    probe.close()
    raise RuntimeError("Network isolation not active")
