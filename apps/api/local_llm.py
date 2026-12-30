"""One-shot, bounded, CPU llama.cpp generation; no server or query persistence."""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
from threading import Lock

ROOT = Path(__file__).resolve().parents[2]
SPEC = Path(__file__).with_name("rag_model_spec.json")
MODEL_PATH = ROOT / "data/models/qwen2.5-0.5b-instruct/model.gguf"
MODEL_NAME = "Qwen2.5-0.5B-Instruct Q4_0"

def specification():
    return json.loads(SPEC.read_text(encoding="utf-8"))

def platform_key():
    if platform.machine().lower() not in {"amd64", "x86_64"}:
        raise ValueError("This local generation runtime requires x86-64.")
    if os.name == "nt":
        return "windows-x64"
    if platform.system() == "Linux":
        return "linux-x64"
    raise ValueError("Unsupported generation runtime platform")

def runtime_dir():
    return ROOT / "data/runtime" / ("llama-b6500-" + platform_key())

def valid_file(path, expected):
    if not path.is_file() or path.stat().st_size != expected["bytes"]:
        return False
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest() == expected["sha256"]

def verify_runtime(directory, spec):
    return directory.is_dir() and {p.name for p in directory.iterdir()} == set(spec["files"]) and all(
        valid_file(directory / name, expected) for name, expected in spec["files"].items()
    )

class LocalLLM:
    def __init__(self):
        spec = specification()
        self.directory = runtime_dir()
        if not valid_file(MODEL_PATH, spec["model"]) or not verify_runtime(self.directory, spec["runtime"][platform_key()]):
            raise ValueError("Generation model/runtime missing or invalid; run --setup-rag")
        self.exe = self.directory / ("llama-cli.exe" if os.name == "nt" else "llama-cli")
        self.lock = Lock()

    def select(self, prompt, grammar):
        # Only one comparison at a time. No queue or background worker.
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("Generation busy")
        try:
            env = {k:v for k,v in os.environ.items() if not k.startswith(("LLAMA_ARG_", "GGML_"))}
            if os.name != "nt":
                env["LD_LIBRARY_PATH"] = str(self.directory)
            completed = subprocess.run(
                [str(self.exe), "-m", str(MODEL_PATH), "-t", "4", "-tb", "4", "-c", "2048",
                 "-n", "32", "--temp", "0", "-ngl", "0", "--no-conversation", "--no-display-prompt",
                 "--simple-io", "--grammar", grammar, "-p", prompt],
                cwd=self.directory, env=env, capture_output=True, encoding="utf-8", errors="replace",
                stdin=subprocess.DEVNULL, timeout=90, check=True)
            # Never log model output, prompt, stderr or exception content.
            output = completed.stdout.strip()
            suffix = "[end of text]"
            if not output.endswith(suffix):
                raise ValueError("Incomplete model generation")
            return output[:-len(suffix)].strip()
        finally:
            self.lock.release()
