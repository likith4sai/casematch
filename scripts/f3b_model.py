"""Research-only MedCPT runtime. Only the explicit setup command can download files."""
import json
from pathlib import Path
from time import perf_counter

from apps.api.retrieval import tokenize
from scripts.f3a import ROOT, digest, require

PLAN_PATH = ROOT / "evaluation/f3b-plan.json"
PLAN = json.loads(PLAN_PATH.read_bytes())
MODEL = ROOT / "data/models/medcpt-q8"


def prepare():
    from urllib.request import urlopen
    from tempfile import TemporaryDirectory
    MODEL.mkdir(parents=True, exist_ok=True)
    for file, expected in PLAN["files"].items():
        dest = MODEL/Path(file).name
        if not dest.exists():
            url = f"https://huggingface.co/{PLAN['conversion']}/resolve/{PLAN['revision']}/{file}"
            with TemporaryDirectory(dir=MODEL) as tmp:
                temp = Path(tmp)/dest.name
                with urlopen(url, timeout=120) as response, temp.open("xb") as out:
                    while block := response.read(1024*1024):
                        require(out.tell()+len(block) <= 111_000_000, "Oversized model")
                        out.write(block)
                require(digest(temp) == expected, "Download checksum mismatch")
                temp.replace(dest)
        require(digest(dest) == expected, "Unexpected model file")


def passage(text, offsets, terms, size):
    """Pick one passage, without consulting relevance labels or candidate scores."""
    best, start = -1, 0
    for a in range(0, len(offsets), size-PLAN["overlap"]):
        b = min(a+size, len(offsets))
        overlap = len(terms.intersection(tokenize(text[offsets[a][0]:offsets[b-1][1]])))
        if overlap > best:
            best, start = overlap, a
        if b == len(offsets):
            break
    return start


class MedCPT:
    def __init__(self):
        import onnxruntime as ort
        ort.disable_telemetry_events()
        from tokenizers import Tokenizer
        for name, sha in PLAN["files"].items():
            require(digest(MODEL/Path(name).name) == sha, "Missing or changed model")
        self.tok = Tokenizer.from_file(str(MODEL/"tokenizer.json"))
        self.tok.no_padding()
        self.tok.no_truncation()
        self.cls, self.sep, self.pad = [self.tok.token_to_id(s) for s in ("[CLS]", "[SEP]", "[PAD]")]
        options = ort.SessionOptions()
        options.intra_op_num_threads = PLAN["threads"]
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(MODEL/"model_quantized.onnx"), options,
                                            providers=["CPUExecutionProvider"])
        require({x.name for x in self.session.get_inputs()} ==
                {"input_ids", "attention_mask", "token_type_ids"}, "Unexpected ONNX inputs")

    def rank(self, query, documents):
        import numpy as np
        start = perf_counter()
        query_ids = self.tok.encode(query, add_special_tokens=False).ids
        limit = PLAN["query_tokens"]
        truncated = len(query_ids) > limit
        if truncated:
            query_ids = query_ids[:limit//2] + query_ids[-limit//2:]
        prefix = [self.cls, *query_ids, self.sep]
        budget = PLAN["pair_tokens"] - len(prefix) - 1
        terms = set(tokenize(query))
        pairs = []
        long_docs = later = 0
        for doc in documents:
            enc = self.tok.encode(doc, add_special_tokens=False)
            offset = passage(doc, enc.offsets, terms, budget)
            later += int(offset > 0)
            long_docs += int(len(enc.ids) > budget)
            pairs.append(prefix + enc.ids[offset:offset+budget] + [self.sep])
        scores = []
        forward = 0.
        for i in range(0, len(pairs), PLAN["batch"]):
            batch = pairs[i:i+PLAN["batch"]]
            ids = np.full((len(batch), max(map(len, batch))), self.pad, dtype=np.int64)
            mask, types = np.zeros_like(ids), np.zeros_like(ids)
            for j, row in enumerate(batch):
                ids[j, :len(row)] = row
                mask[j, :len(row)] = 1
                types[j, len(prefix):len(row)] = 1
            tick = perf_counter()
            logits = self.session.run(None, {"input_ids": ids, "attention_mask": mask,
                                             "token_type_ids": types})[0]
            forward += perf_counter()-tick
            require(logits.size == len(batch) and np.isfinite(logits).all(), "Invalid logits")
            scores.extend(logits.flatten().tolist())
        return sorted(range(len(scores)), key=lambda i:-scores[i]), {
            "seconds": round(perf_counter()-start, 5), "forward": round(forward, 5),
            "long_query": int(truncated), "long_docs": long_docs, "later": later}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", required=True, action="store_true")
    parser.parse_args()
    prepare()
