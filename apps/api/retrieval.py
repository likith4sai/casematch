"""Small, deterministic lexical baseline. No model or network dependency."""
from collections import Counter
import math
import re

STOPWORDS = frozenset("a an the in on with of and or to for is was were be has have had over at from by as this that adult fictional invented scenario describes reports".split())

def tokenize(text: str) -> list[str]:
    return [word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in STOPWORDS]

class BM25:
    def __init__(self, documents: list[str], k1: float = 1.5, b: float = 0.75):
        self.counts = [Counter(tokenize(doc)) for doc in documents]
        self.lengths = [sum(count.values()) for count in self.counts]
        self.avg_length = sum(self.lengths) / max(1, len(documents)) or 1
        df = Counter(word for count in self.counts for word in count)
        n = len(documents)
        self.idf = {word: math.log(1 + (n - freq + 0.5)/(freq + 0.5)) for word, freq in df.items()}
        self.k1, self.b = k1, b

    def rank(self, query: str) -> list[tuple[int, float]]:
        terms = set(tokenize(query))
        ranked = []
        for i, count in enumerate(self.counts):
            length_factor = self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avg_length)
            score = sum(self.idf[word] * count[word] * (self.k1 + 1) / (count[word] + length_factor)
                        for word in sorted(terms) if word in count)
            if score > 0:
                ranked.append((i, score))
        return sorted(ranked, key=lambda row: (-row[1], row[0]))
