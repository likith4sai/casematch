"""Build an allowlisted deployment directory, never the repository or local data.

Run the existing frontend build first. The pinned embedding model is downloaded
and hash-verified during the remote build, never from a public request.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
# No local main, workspace, private literature, evaluation, credentials or Qwen artifacts.
FILES = (
    "apps/__init__.py", "apps/api/__init__.py", "apps/api/public.py",
    "apps/api/search_contract.py", "apps/api/corpus.py", "apps/api/context.py",
    "apps/api/features.py", "apps/api/alignment.py", "apps/api/offline_review.py",
    "apps/api/retrieval.py", "apps/api/semantic.py", "apps/api/rag.py",
    "apps/api/local_llm.py", "apps/api/live.py", "apps/api/hosted.py", "apps/api/model_spec.json",
    "apps/api/fixture_manifest.json", "apps/api/fixtures/cases.json",
    "scripts/prepare_model.py", "scripts/verify_artifacts.py",
    "THIRD_PARTY_NOTICES.md",
)

def export(target):
    target = Path(target).resolve()
    if target.exists():
        raise ValueError("Choose a new, empty destination path (must not exist).")
    if target.is_relative_to(ROOT):
        raise ValueError("Choose a directory outside the repository.")
    sys.path.insert(0, str(ROOT))
    from scripts.verify_artifacts import verify
    verify(ROOT / "apps/api/fixtures", json.loads((ROOT / "apps/api/fixture_manifest.json").read_text()))
    dist = ROOT / "apps/web/dist"
    assets = [p for p in (dist / "assets").glob("*") if p.is_file() and p.suffix in (".js", ".css")]
    if not (dist / "index.html").is_file() or len(assets) != 2:
        raise ValueError("Build the frontend first (npm --prefix apps/web run build).")
    js = [p for p in assets if p.suffix == ".js"]
    notice = (ROOT / "apps/web/node_modules/react/LICENSE").read_text(encoding="utf-8").strip()
    if not js or any(notice not in p.read_text(encoding="utf-8") for p in js):
        raise ValueError("Browser runtime license missing from production JS; rebuild the frontend.")
    target.mkdir(parents=True)
    for entry in FILES + ("apps/web/dist/index.html",) + tuple(p.relative_to(ROOT).as_posix() for p in assets):
        src = ROOT / entry
        if not src.is_file() or any(p.is_symlink() for p in [src, *src.parents] if p.is_relative_to(ROOT)):
            raise ValueError("Unexpected release source path.")
        dst = target / entry
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    (target / "app.py").write_text("from apps.api.public import app\n", encoding="utf-8")
    (target / ".python-version").write_text("3.12\n", encoding="utf-8")
    (target / "requirements.txt").write_text(
        (ROOT / "apps/api/requirements.txt").read_text() + "\n" +
        (ROOT / "apps/api/requirements-ml.txt").read_text(), encoding="utf-8")
    config = {
        "framework": "fastapi",
        "buildCommand": "python3 scripts/prepare_model.py",
        "functions": {"app.py": {"maxDuration": 60,
            "includeFiles": "{apps/**,scripts/**,data/models/bge-small-en-v1.5/**}"}},
        "headers": [{"source": "/(.*)", "headers": [
            {"key": "X-Content-Type-Options", "value": "nosniff"},
            {"key": "Referrer-Policy", "value": "no-referrer"},
            {"key": "X-Frame-Options", "value": "DENY"},
            {"key": "Permissions-Policy", "value": "camera=(), microphone=(), geolocation=()"},
            {"key": "Content-Security-Policy", "value":
                "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"},
        ]}],
    }
    (target / "vercel.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    print(f"Allowlisted public release: {target} ({len(list(p for p in target.rglob('*') if p.is_file()))} files)")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    export(parser.parse_args().destination)
