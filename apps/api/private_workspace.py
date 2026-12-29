"""Bounded, session-only workspace for fictional, non-identifying reports.

No paths, temporary uploads, persistent indexes, provider requests or subprocesses.
"""
import csv
from dataclasses import dataclass, asdict
import hashlib
import io
import re
import secrets
from threading import Lock
from pydantic import BaseModel, ConfigDict, Field

from .retrieval import tokenize
from .private_retrieval import PrivateRetrieval
from .offline_review import OfflineReview
from .semantic import QUERY_PREFIX
from .private_access import PrivateAccess

MAX_FILES = 5
MAX_FILE_CHARS = 65_536
MAX_CASE_CHARS = 12_000
MAX_CASES = 50
MAX_PASSAGES = 600
PASSAGE_CHARS = 540
MAX_BODY = 2 * 1024 * 1024
NAME = re.compile(r"[A-Za-z0-9 _.-]{1,100}\.(?:txt|csv)", re.I)


class WorkspaceError(Exception):
    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


class InputFile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=104)
    text: str = Field(min_length=1, max_length=MAX_FILE_CHARS)


class Mutation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{32}$")
    fictional_only: bool


class ImportInput(Mutation):
    files: list[InputFile] = Field(min_length=1, max_length=MAX_FILES)


class RemoveInput(Mutation):
    id: str = Field(pattern=r"^PRV-[a-f0-9]{16}$")


@dataclass(frozen=True)
class LocalPassage:
    id: str
    section: str
    text: str
    locator: str


@dataclass(frozen=True)
class LocalCase:
    id: str
    title: str
    summary: str
    tags: tuple
    evidence: tuple[LocalPassage, ...]
    filename: str
    locator: str
    fingerprint: str
    source: None = None

    def detail(self):
        result = asdict(self)
        result.pop("fingerprint")
        return result


@dataclass(frozen=True)
class LocalCorpus:
    cases: tuple[LocalCase, ...]
    release_id: str = "private-session-v1"
    kind: str = "private_workspace"


def cleaned(text):
    # Strict text only. Reject controls, invisible formatting and binary-like payloads.
    if any((ord(c) < 32 and c not in "\t\r\n") or 127 <= ord(c) < 160
           or 0xD800 <= ord(c) <= 0xDFFF or c in "\ufffd\u202e\u202d\u202a\u202b\u202c\u2066\u2067\u2068\u2069" for c in text):
        raise WorkspaceError("Use valid UTF-8 text without control characters.")
    return text.removeprefix("\ufeff")


def spans(text):
    """Exact substrings of decoded report text; prefer paragraphs and sentence boundaries."""
    for paragraph in re.finditer(r"\S.*?(?=\n[ \t\r]*\n|\Z)", text, re.S):
        start, end = paragraph.span()
        while start < end:
            while start < end and text[start].isspace():
                start += 1
            stop = min(start + PASSAGE_CHARS, end)
            if stop < end:
                part = text[start:stop]
                boundaries = list(re.finditer(r"[.!?](?=\s)|\n", part))
                if boundaries and boundaries[-1].end() >= PASSAGE_CHARS // 2:
                    stop = start + boundaries[-1].end()
                else:
                    whitespace = list(re.finditer(r"\s", part))
                    if whitespace:
                        stop = start + whitespace[-1].end()
            last = stop
            while last > start and text[last-1].isspace():
                last -= 1
            if last > start:
                yield start, last
            start = stop


def build_case(name, title, text, locator):
    title, text = cleaned(title).strip(), cleaned(text)
    if not title or len(title) > 120 or any(c in title for c in "\r\n\t"):
        raise WorkspaceError("Report titles must contain 1–120 characters on one line.")
    if not 20 <= len(text.strip()) <= MAX_CASE_CHARS or not tokenize(text):
        raise WorkspaceError("Each report needs 20–12,000 characters of descriptive text.")
    identity = "PRV-" + secrets.token_hex(8)
    passages = tuple(LocalPassage(f"{identity}-E{i}", "Imported observation", text[a:b],
                                  f"{name} · {locator} · characters {a+1}–{b}")
                     for i,(a,b) in enumerate(spans(text), 1))
    if not passages:
        raise WorkspaceError("Report has no usable text.")
    preview = " ".join(text.split())
    digest = hashlib.sha256(" ".join(text.casefold().split()).encode()).hexdigest()
    return LocalCase(identity, title, preview[:260]+("…" if len(preview)>260 else ""),
                     (), passages, name, locator, digest)


def parse_files(files):
    cases = []
    for file in files:
        if not NAME.fullmatch(file.name) or ".." in file.name or file.name.startswith("."):
            raise WorkspaceError("Choose .txt or .csv files with simple filenames (letters, numbers, spaces, dots, dashes, underscores).")
        text = cleaned(file.text)
        if file.name.lower().endswith(".txt"):
            cases.append(build_case(file.name, file.name[:-4], text, "Text report"))
        else:
            try:
                reader = csv.reader(io.StringIO(text, newline=""), strict=True)
                if next(reader, None) != ["title","text"]:
                    raise WorkspaceError("CSV must have exactly the header title,text.")
                before = len(cases)
                for number,row in enumerate(reader, 2):
                    if len(row) != 2:
                        raise WorkspaceError("Every CSV record must have exactly a title and text field.")
                    cases.append(build_case(file.name, row[0], row[1], f"CSV record {number}"))
                    if len(cases)>MAX_CASES:
                        raise WorkspaceError("Collection limit is 50 reports.")
                if len(cases)==before:
                    raise WorkspaceError("CSV contains no reports.")
            except csv.Error:
                raise WorkspaceError("Invalid CSV. Quote fields containing commas or newlines.") from None
    return cases


class PassageDense:
    """One score per report, maximum of its existing passage vectors."""
    def __init__(self, model, vectors):
        self.model, self.vectors = model, vectors

    def rank(self, query):
        with self.model.lock:
            q = self.model._normalize(list(self.model.model.embed([QUERY_PREFIX+query],batch_size=1)))[0]
        scores = [(i,float((vectors @ q).max())) for i,vectors in enumerate(self.vectors)]
        return sorted(scores,key=lambda row:(-row[1],row[0]))


class PrivateWorkspace:
    def __init__(self, dense=None):
        self.dense = dense
        self.access = PrivateAccess()
        self.lock = Lock()
        self.revision = secrets.token_hex(16)
        self.corpus = LocalCorpus(())
        self.vectors = {}
        self.engine = PrivateRetrieval(self.corpus, [])
        self.review = OfflineReview(self.corpus)

    def info(self):
        return {"revision":self.revision,"reports":[{"id":c.id,"title":c.title,"filename":c.filename,
                   "locator":c.locator,"passages":len(c.evidence)} for c in self.corpus.cases],
                "passage_count":sum(len(c.evidence) for c in self.corpus.cases)}

    def check(self, revision):
        if revision!=self.revision:
            raise WorkspaceError("Collection changed. Refresh the collection and search again.",409)

    def _replace(self, cases, vectors):
        new_corpus = LocalCorpus(tuple(cases))
        # BM25 uses all source passages; titles/filenames do not introduce retrieval terms.
        docs = [" ".join(p.text for p in c.evidence) for c in cases]
        adapter = PassageDense(self.dense,[vectors[c.id] for c in cases]) if self.dense and cases else None
        engine = PrivateRetrieval(new_corpus,docs,adapter)
        review = OfflineReview(new_corpus)
        self.corpus,self.vectors,self.engine,self.review = new_corpus,vectors,engine,review
        self.revision=secrets.token_hex(16)

    def add(self, data):
        with self.lock:
            self.check(data.revision)
            incoming = parse_files(data.files)
            seen = {c.fingerprint for c in self.corpus.cases}
            added = []
            duplicates = 0
            for c in incoming:
                if c.fingerprint in seen:
                    duplicates += 1
                else:
                    seen.add(c.fingerprint)
                    added.append(c)
            all_cases = self.corpus.cases+tuple(added)
            if len(all_cases)>MAX_CASES or sum(len(c.evidence) for c in all_cases)>MAX_PASSAGES:
                raise WorkspaceError("Collection limit is 50 reports and 600 passages.")
            if added:
                vectors = self.vectors.copy()
                if self.dense:
                    try:
                        with self.dense.lock:
                            for c in added:
                                vectors[c.id] = self.dense._normalize(list(self.dense.model.embed(
                                    [p.text for p in c.evidence],batch_size=8)))
                                if len(vectors[c.id])!=len(c.evidence):
                                    raise ValueError("Invalid embedding count")
                    except Exception:
                        raise WorkspaceError("Local indexing failed. Existing reports are unchanged.",503) from None
                self._replace(all_cases,vectors)
            return {"collection":self.info(),"added":len(added),"duplicates":duplicates}

    def remove(self, data):
        with self.lock:
            self.check(data.revision)
            if not any(c.id==data.id for c in self.corpus.cases):
                raise WorkspaceError("Report not found.",404)
            self._replace([c for c in self.corpus.cases if c.id!=data.id],
                          {k:v for k,v in self.vectors.items() if k!=data.id})
            return {"collection":self.info()}

    def clear(self, data):
        with self.lock:
            self.check(data.revision)
            self._replace([], {})
            return {"collection":self.info()}
