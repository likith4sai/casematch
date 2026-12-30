"""Explicit, one-time pinned generation runtime/model download."""
import os
from pathlib import Path
import sys
import tempfile
import time
from urllib.request import Request, urlopen
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from apps.api.local_llm import MODEL_PATH, platform_key, runtime_dir, specification, valid_file, verify_runtime

def download(url, target, expected):
    if valid_file(target, expected):
        return
    target.parent.mkdir(parents=True,exist_ok=True)
    partial=target.with_name(target.name+".part")
    print(f"Downloading {target.name} ({expected['bytes']/1_000_000:.1f} MB)",flush=True)
    started=time.monotonic()
    try:
        with urlopen(Request(url,headers={"User-Agent":"CaseMatch-local-rag/0.3.0"}),timeout=45) as response, partial.open("wb") as handle:
            size=0
            while chunk:=response.read(1024*1024):
                size+=len(chunk)
                if size>expected["bytes"] or time.monotonic()-started>900:
                    raise ValueError("Download exceeded bound")
                handle.write(chunk)
        if not valid_file(partial,expected):
            raise ValueError("Downloaded file failed integrity check")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)

def install_runtime(archive, destination, details):
    destination.parent.mkdir(parents=True,exist_ok=True)
    if not valid_file(archive,details):
        raise ValueError("Runtime archive integrity mismatch")
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp, zipfile.ZipFile(archive) as package:
        stage=Path(tmp)/"runtime"
        stage.mkdir()
        for name, item in details["files"].items():
            # Never extract arbitrary members or paths.
            if Path(name).name != name:
                raise ValueError("Invalid runtime filename")
            target=stage/name
            with package.open(item["member"]) as source, target.open("wb") as handle:
                handle.write(source.read(item["bytes"]+1))
            if not valid_file(target,item):
                raise ValueError("Runtime member hash mismatch")
            if os.name!="nt" and name=="llama-cli":
                target.chmod(0o755)
        if destination.exists():
            raise ValueError("Runtime directory exists but is invalid; remove only that directory and run setup again.")
        stage.replace(destination)

def main():
    spec=specification()
    details=spec["runtime"][platform_key()]
    destination=runtime_dir()
    if not verify_runtime(destination, details):
        if destination.exists():
            raise ValueError("Existing runtime directory invalid; remove only that directory before setup.")
        destination.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
            archive=Path(tmp)/details["filename"]
            download(f"https://github.com/ggml-org/llama.cpp/releases/download/{spec['runtime_version']}/{details['filename']}",archive,details)
            install_runtime(archive,destination,details)
    model=spec["model"]
    download(f"https://huggingface.co/{model['repo']}/resolve/{model['revision']}/{model['filename']}?download=true",MODEL_PATH,model)
    print("Pinned local generation model and runtime verified.",flush=True)

if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        print(f"Generation setup failed ({type(exc).__name__}): {exc}. Search remains available without --rag.",file=sys.stderr)
        raise SystemExit(1) from None
