"""Opt-in private research inputs only. Never imported by the app."""
import argparse
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen

from scripts.evaluate_f1 import DATA, REVISION, HASHES, digest, require

SIZES = {"corpus.jsonl": 128933888, "query.jsonl": 113040, "qrels.jsonl": 15125}


def fetch(name):
    target = DATA / name
    if target.exists():
        require(digest(target) == HASHES[name], "Local file differs, refusing overwrite: " + name)
        return
    url = f"https://huggingface.co/datasets/R2MED/PMC-Clinical/resolve/{REVISION}/{name}"
    fd, tmp = tempfile.mkstemp(dir=DATA)
    try:
        with os.fdopen(fd, "wb") as out, urlopen(url, timeout=90) as stream:
            while chunk := stream.read(1024 * 1024):
                require(out.tell() + len(chunk) <= SIZES[name], "Unexpected response size")
                out.write(chunk)
        require(digest(Path(tmp)) == HASHES[name], "Dataset checksum mismatch")
        os.replace(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-research", action="store_true", required=True,
                        help="Read docs/f1-benchmark.md first. Download three pinned inputs (~123 MiB).")
    parser.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    for name in HASHES:
        fetch(name)
        print(name, "verified")
