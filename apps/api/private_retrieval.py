"""Conservative, source-linked private retrieval, with the existing model and RRF."""
from .alignment import align, features_by_name, support
from .features import spans, projection
from .retrieval import BM25, RetrievalEngine, tokenize


def concept_tokens(text):
    # Longest recognized concept wins; reuse F2 alias patterns. Keep the
    # surrounding literal terms. No model-based query expansion or new ontology.
    normalized, _ = projection(text)
    output = []
    position = 0
    for start, end, name in spans(normalized):
        output.extend(tokenize(normalized[position:start]))
        output.append("concept:" + name)
        position = end
    output.extend(tokenize(normalized[position:]))
    return output


class PrivateRetrieval(RetrievalEngine):
    def __init__(self, corpus, documents, dense=None):
        super().__init__(documents,dense)
        self.corpus = corpus
        self.lexical = self.hybrid_lexical = BM25(documents, tokenizer=concept_tokens)

    def search(self, query, method, profile=None):
        # Search is bounded to 50 reports and 600 passages. The source gate,
        # not an uncalibrated model score, determines which ranks are shown.
        ranked, effective, warning = super().search(query,method,profile)
        wanted = features_by_name(query)
        eligible = []
        for i, score in ranked:
            rows = align(wanted,self.corpus.cases[i].evidence)
            labels = {label for values in support(rows).values() for label in values}
            if labels:
                eligible.append((i,score))
        withheld = len(ranked)-len(eligible)
        if withheld or (not eligible and self.corpus.cases):
            detail = (f"{withheld} ranked candidate(s) withheld. " if withheld else "") + (
                "Only reports with supported recognized findings and no detected polarity or side conflict are shown. "
                "The vocabulary is limited; valid reports can be omitted.")
            warning = f"{warning} {detail}" if warning else detail
        return eligible,effective,warning
