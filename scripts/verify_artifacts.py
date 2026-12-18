"""Dependency-free verification of static assets and persisted checkpoint payloads."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

MAX_BYTES = 25 * 1024 * 1024
MAX_FILES = 20_000


def files_under(root):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"Not a real directory: {root}")
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Symbolic link is not supported: {path}")
        if path.is_file():
            files.append(path)
        elif not path.is_dir():
            raise ValueError(f"Unsupported entry: {path}")
    if not files:
        raise ValueError("Directory contains no files")
    return files


def asset_budget(root, max_bytes=MAX_BYTES, max_files=MAX_FILES):
    root = Path(root)
    files = files_under(root)
    if len(files) > max_files:
        raise ValueError(f"{len(files)} files exceeds {max_files}")
    sizes = [(path, path.stat().st_size) for path in files]
    oversized = [f"{p.relative_to(root)} ({n} bytes)" for p, n in sizes if n > max_bytes]
    if oversized:
        raise ValueError("Oversized assets: " + ", ".join(oversized))
    return {"file_count": len(files), "total_bytes": sum(n for _, n in sizes),
            "largest_bytes": max(n for _, n in sizes)}


def snapshot(root):
    root = Path(root)
    entries = {}
    for path in files_under(root):
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        entries[path.relative_to(root).as_posix()] = {
            "bytes": path.stat().st_size, "sha256": digest
        }
    return {"schema_version": 1, "files": entries}


def separate_manifest(root, manifest):
    if manifest.resolve().is_relative_to(root.resolve()):
        raise ValueError("Manifest must be outside the payload directory")


def verify(root, expected):
    actual = snapshot(root)
    if actual != expected:
        raise ValueError("Checkpoint differs from the saved manifest")
    return {"verified_files": len(actual["files"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("assets", "snapshot", "verify"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("manifest", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "assets":
            if args.manifest is not None:
                raise ValueError("assets accepts only a directory")
            result = asset_budget(args.directory)
        else:
            if args.manifest is None:
                raise ValueError("snapshot/verify require a manifest path")
            separate_manifest(args.directory, args.manifest)
            if args.action == "snapshot":
                data = snapshot(args.directory)
                # Never replace an existing checkpoint manifest accidentally.
                with args.manifest.open("x", encoding="utf-8") as handle:
                    json.dump(data, handle, indent=2, sort_keys=True)
                    handle.write("\n")
                result = {"snapshotted_files": len(data["files"])}
            else:
                expected = json.loads(args.manifest.read_text(encoding="utf-8"))
                result = verify(args.directory, expected)
        print(json.dumps({"status": "pass", **result}, indent=2))
    except (OSError, ValueError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
