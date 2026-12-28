"""Explicit one-time download of the pinned local embedding release."""
from pathlib import Path
import hashlib
import sys
import time
from urllib.request import Request, urlopen

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from apps.api.semantic import MODEL_DIR, REVISION, REPO_ID, check_model_files, model_spec

def valid(path, expected):
    if not path.is_file() or path.stat().st_size != expected["bytes"]:
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()==expected["sha256"]

def main():
    MODEL_DIR.mkdir(parents=True,exist_ok=True)
    spec=model_spec()
    if spec["repo"]!=REPO_ID or spec["revision"]!=REVISION:
        raise ValueError("Pinned model specification mismatch")
    for name,expected in spec["files"].items():
        target=MODEL_DIR/name
        if valid(target,expected):continue
        temp=MODEL_DIR/(name+".part")
        url=f"https://huggingface.co/{REPO_ID}/resolve/{REVISION}/{name}?download=true"
        print(f"Downloading {name} ({expected['bytes']/1_000_000:.2f} MB)",flush=True)
        start=time.monotonic()
        try:
            with urlopen(Request(url,headers={"User-Agent":"CaseMatch-local-model-setup/0.2.0"}),timeout=30) as resp, temp.open("wb") as out:
                total=0
                while chunk:=resp.read(1024*1024):
                    total+=len(chunk)
                    if total>expected["bytes"] or time.monotonic()-start>300:
                        raise ValueError("Model download exceeded bound")
                    out.write(chunk)
            if not valid(temp,expected):
                raise ValueError("Model download hash or size mismatch")
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
    check_model_files()
    print("Pinned model files verified. Inference runs locally.",flush=True)

if __name__=="__main__":
    try:main()
    except Exception as e:
        print(f"Model setup failed ({type(e).__name__}). No inference was enabled. Run without --semantic for BM25, or resolve the specific download error.",file=sys.stderr)
        raise SystemExit(1) from None
