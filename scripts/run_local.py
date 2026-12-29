"""Windows-friendly launcher: setup once, build and run on loopback."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
NPM = "npm.cmd" if os.name == "nt" else "npm"

def run(*args):
    subprocess.run([str(arg) for arg in args], cwd=ROOT, check=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setup", action="store_true", help="Install pinned dependencies before running.")
    parser.add_argument("--literature", action="store_true", help="Use the private, source-screened literature preview (local only).")
    parser.add_argument("--setup-ml", action="store_true", help="Install optional ML runtime and download pinned model once.")
    parser.add_argument("--semantic", action="store_true", help="Enable installed local model and semantic/hybrid search.")
    parser.add_argument("--setup-rag", action="store_true", help="Download the pinned local CPU model and runtime once.")
    parser.add_argument("--rag", action="store_true", help="Enable local evidence comparison.")
    parser.add_argument("--live", action="store_true", help="Enable opt-in live metadata discovery (local only).")
    parser.add_argument("--private", action="store_true", help="Separate in-memory fictional report workspace on port 8001.")
    args = parser.parse_args()
    if args.private and any((args.literature,args.live,args.rag,args.setup,args.setup_ml,args.setup_rag)):
        parser.error("--private must run separately. Install dependencies and models before opening it.")
    port = "8001" if args.private else "8000"
    os.environ["CASEMATCH_LIVE"] = "1" if args.live else "0"
    os.environ["CASEMATCH_RAG"] = "1" if args.rag or args.setup_rag else "0"
    os.environ["CASEMATCH_SEMANTIC"] = "1" if args.semantic or args.setup_ml else "0"
    os.environ["CASEMATCH_CORPUS"] = "private_workspace" if args.private else ("literature_preview" if args.literature else "fictional")
    if not shutil.which(NPM):
        parser.error("Node 24 and npm are required.")
    if args.setup:
        if not PYTHON.exists():
            venv.EnvBuilder(with_pip=True).create(VENV)
        run(PYTHON, "-m", "pip", "install", "-r", "apps/api/requirements.txt")
        run(NPM, "--prefix", "apps/web", "ci")
    if not PYTHON.exists() or not (ROOT / "apps/web/node_modules").is_dir():
        parser.error("Run python scripts/run_local.py --setup first.")
    if args.setup_ml:
        try:
            run(PYTHON, "-m", "pip", "install", "-r", "apps/api/requirements-ml.txt")
            run(PYTHON, "scripts/prepare_model.py")
        except subprocess.CalledProcessError:
            parser.error("Optional semantic setup failed. Start without --setup-ml or --semantic for keyword retrieval.")
    if args.setup_rag:
        try:
            run(PYTHON, "scripts/prepare_rag.py")
        except subprocess.CalledProcessError:
            parser.error("Optional generation setup failed. Start without --setup-rag or --rag for retrieval only.")
    if args.literature:
        try:
            run(PYTHON, "-c", "from apps.api.corpus import load_literature; load_literature()")
        except subprocess.CalledProcessError:
            parser.error("Literature corpus missing or invalid. Keep the private Phase 2A data release intact.")
    run(NPM, "--prefix", "apps/web", "run", "build")
    print("Mode: " + os.environ["CASEMATCH_CORPUS"] + " | Semantic requested: " + os.environ["CASEMATCH_SEMANTIC"] + " | RAG requested: " + os.environ["CASEMATCH_RAG"] + " | Live discovery: " + os.environ["CASEMATCH_LIVE"], flush=True)
    print(f"CaseMatch: http://127.0.0.1:{port} (Ctrl+C to stop)", flush=True)
    try:
        run(PYTHON, "-m", "uvicorn", "apps.api.main:app", "--host", "127.0.0.1", "--port", port, "--no-access-log", "--no-proxy-headers")
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
