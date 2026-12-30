"""Local CPU-only dense index. No downloads or external calls during search."""
from pathlib import Path
from threading import Lock
import hashlib
import json
from importlib.metadata import version

MODEL_NAME = "BAAI/bge-small-en-v1.5"
REPO_ID = "Qdrant/bge-small-en-v1.5-onnx-Q"
REVISION = "aa8f8b060edb00e03bfdd08813a2949946c8ba55"
DIM = 384
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
MODEL_DIR = Path(__file__).resolve().parents[2] / "data" / "models" / "bge-small-en-v1.5"
SPEC = Path(__file__).with_name("model_spec.json")

def model_spec():
    return json.loads(SPEC.read_text(encoding="utf-8"))

def check_model_files(root=MODEL_DIR):
    spec = model_spec()
    for name, expected in spec["files"].items():
        path = root / name
        if not path.is_file():
            raise ValueError("Local embedding model missing. Run --setup-ml.")
        if path.stat().st_size != expected["bytes"]:
            raise ValueError("Local embedding model size mismatch")
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected["sha256"]:
                raise ValueError("Local embedding model digest mismatch")
    # Reject unexpected runtime files, which could affect loading.
    if {p.name for p in root.iterdir()} != set(spec["files"]):
        raise ValueError("Unexpected local embedding model files")

class DenseIndex:
    def __init__(self, documents, model_dir=MODEL_DIR):
        import numpy as np
        from fastembed import TextEmbedding
        check_model_files(model_dir)
        for name, expected in model_spec()["runtime"].items():
            if version(name) != expected:
                raise ValueError("Embedding runtime version differs from the tested version")
        self.np = np
        self.lock = Lock()
        self.model = TextEmbedding(model_name=MODEL_NAME, specific_model_path=str(model_dir),
                                   local_files_only=True, providers=["CPUExecutionProvider"], cuda=False, threads=2)
        self.vectors = self._normalize(list(self.model.embed(documents, batch_size=8)))
        if self.vectors.shape != (len(documents), DIM):
            raise ValueError("Unexpected embedding dimensions")

    def _normalize(self, rows):
        np = self.np
        a = np.asarray(rows, dtype=np.float32)
        if a.ndim != 2 or a.shape[1] != DIM or not np.isfinite(a).all():
            raise ValueError("Invalid embedding output")
        norms = np.linalg.norm(a, axis=1, keepdims=True)
        if (norms <= 0).any():
            raise ValueError("Zero embedding vector")
        return a / norms

    def rank(self, query):
        # No user query is persisted. Serialize model access, bounded input validated by API.
        with self.lock:
            q = self._normalize(list(self.model.embed([QUERY_PREFIX + query], batch_size=1)))[0]
        return self._rank_vectors(self.vectors, q)

    def _rank_vectors(self, vectors, query_vector):
        scores = vectors @ query_vector
        return sorted(((i, float(score)) for i, score in enumerate(scores)), key=lambda x: (-x[1], x[0]))

    def rank_documents(self, query, documents):
        # The live candidate set is small and transient. Reuse model and lock; do not
        # mutate the offline index or initialize a second model.
        if not 1 <= len(documents) <= 40:
            raise ValueError("Unexpected live candidate count")
        with self.lock:
            vectors = self._normalize(list(self.model.embed(documents, batch_size=8)))
            q = self._normalize(list(self.model.embed([QUERY_PREFIX + query], batch_size=1)))[0]
        if vectors.shape != (len(documents), DIM):
            raise ValueError("Invalid live vector shape")
        return self._rank_vectors(vectors, q)
