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
    args = parser.parse_args()
    os.environ["CASEMATCH_CORPUS"] = "literature_preview" if args.literature else "fictional"
    if not shutil.which(NPM):
        parser.error("Node 24 and npm are required.")
    if args.setup:
        if not PYTHON.exists():
            venv.EnvBuilder(with_pip=True).create(VENV)
        run(PYTHON, "-m", "pip", "install", "-r", "apps/api/requirements.txt")
        run(NPM, "--prefix", "apps/web", "ci")
    if not PYTHON.exists() or not (ROOT / "apps/web/node_modules").is_dir():
        parser.error("Run python scripts/run_local.py --setup first.")
    if args.literature:
        try:
            run(PYTHON, "-c", "from apps.api.corpus import load_literature; load_literature()")
        except subprocess.CalledProcessError:
            parser.error("Literature corpus missing or invalid. Keep the private Phase 2A data release intact.")
    run(NPM, "--prefix", "apps/web", "run", "build")
    print("Mode: " + os.environ["CASEMATCH_CORPUS"], flush=True)
    print("CaseMatch: http://127.0.0.1:8000 (Ctrl+C to stop)", flush=True)
    try:
        run(PYTHON, "-m", "uvicorn", "apps.api.main:app", "--host", "127.0.0.1", "--port", "8000", "--no-access-log")
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
