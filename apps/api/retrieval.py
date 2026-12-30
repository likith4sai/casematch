"""Small, deterministic lexical baseline. No model or network dependency."""
from collections import Counter
import math
import re

STOPWORDS = frozenset("a an the in on with of and or to for is was were be has have had over at from by as this that adult fictional invented scenario describes reports".split())

def tokenize(text: str) -> list[str]:
    return [word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in STOPWORDS]

# A fixed, small terminology map for retrieval only; not a medical equivalence claim.
# Source: NLM MeSH Dyspnea D004417, Syncope D013575, Vomiting D014839,
# Diplopia D004172, Deglutition Disorders D003680.
TERM_ALIASES = (
    (r"\b(?:shortness of breath|breathlessness|breathless|dyspnoea|dyspnea)\b", "dyspnea"),
    (r"\b(?:fainting|fainted|syncope)\b", "syncope"),
    (r"\b(?:vomiting|vomited|emesis)\b", "vomiting"),
    (r"\b(?:double vision|diplopia)\b", "diplopia"),
    (r"\b(?:difficulty swallowing|swallowing difficulty|dysphagia)\b", "dysphagia"),
)
def terminology_tokens(text: str) -> list[str]:
    text = text.lower()
    for pattern, canonical in TERM_ALIASES:
        text = re.sub(pattern, canonical, text)
    return tokenize(text)


class BM25:
    def __init__(self, documents: list[str], k1: float = 1.5, b: float = 0.75, tokenizer=tokenize):
        self.tokenizer = tokenizer
        self.counts = [Counter(tokenizer(doc)) for doc in documents]
        self.lengths = [sum(count.values()) for count in self.counts]
        self.avg_length = sum(self.lengths) / max(1, len(documents)) or 1
        df = Counter(word for count in self.counts for word in count)
        n = len(documents)
        self.idf = {word: math.log(1 + (n - freq + 0.5)/(freq + 0.5)) for word, freq in df.items()}
        self.k1, self.b = k1, b

    def rank(self, query: str) -> list[tuple[int, float]]:
        terms = set(self.tokenizer(query))
        ranked = []
        for i, count in enumerate(self.counts):
            length_factor = self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avg_length)
            score = sum(self.idf[word] * count[word] * (self.k1 + 1) / (count[word] + length_factor)
                        for word in sorted(terms) if word in count)
            if score > 0:
                ranked.append((i, score))
        return sorted(ranked, key=lambda row: (-row[1], row[0]))

# Fixed, equal-weight RRF. Never combine raw BM25 and cosine scores.
def reciprocal_rank_fusion(*rankings, k=60):
    scores = {}
    for ranking in rankings:
        for pos, (i, _) in enumerate(ranking, 1):
            scores[i] = scores.get(i, 0.0) + 1.0 / (k + pos)
    return sorted(scores.items(), key=lambda row: (-row[1], row[0]))

def case_documents(corpus):
    return [" ".join([c.title, c.summary, *c.tags, *(p.text for p in c.evidence)]) for c in corpus.cases]

class RetrievalEngine:
    """Shared by API and evaluation. Optional dense model, explicit fallback."""
    def __init__(self, documents, dense=None, hybrid_aliases=False, hybrid_guard=False, context_documents=None):
        self.documents = documents
        self.context_documents = context_documents
        self.lexical = BM25(documents)
        self.dense = dense
        self.hybrid_guard = hybrid_guard
        self.hybrid_lexical = BM25(documents, tokenizer=terminology_tokens) if hybrid_aliases else self.lexical
        self.terms = [set(tokenize(d)) for d in documents]

    def search(self, query, method, profile=None):
        if method == "bm25":
            return self.lexical.rank(query), "bm25", None
        if self.dense is None:
            return self.lexical.rank(query), "bm25", "Semantic model unavailable; using keyword retrieval."
        lexical = self.hybrid_lexical.rank(query) if method == "hybrid" else None
        if self.hybrid_guard and method == "hybrid" and not lexical:
            compatible = False
            if self.context_documents is not None:
                from .context import query_context, inspect
                profile = profile or query_context(query)
                compatible = any(m.specific and not m.conflicts for m in
                                 (inspect(profile, doc) for doc in self.context_documents))
            if not compatible:
                return [], "hybrid", "No keyword overlap in this corpus. Try BGE semantic search to explore uncertain candidates."
        try:
            dense = self.dense.rank(query)
        except Exception:
            # Deliberately do not include raw exception details or user query in response/logs.
            return self.lexical.rank(query), "bm25", "Semantic inference failed; using keyword retrieval."
        if method == "semantic":
            return dense, "semantic", None
        if method == "hybrid":
            ranked = reciprocal_rank_fusion(lexical, dense)
            if self.context_documents is not None:
                from .context import query_context, rerank
                ranked = rerank(profile or query_context(query), ranked, self.context_documents)
            return ranked, "hybrid", None
        raise ValueError("Unknown ranker")
