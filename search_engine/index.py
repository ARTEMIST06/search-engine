"""Inverted index + BM25 ranking.

An inverted index maps each term to the documents containing it (the
"postings list"), which is what makes search fast: a query only touches
documents that contain at least one query term, instead of scanning
every document.

    postings["python"] = {doc_id_3: tf=5, doc_id_7: tf=1, ...}

Ranking uses BM25, the standard probabilistic ranking function used by
Lucene/Elasticsearch in spirit. For each query term in a document:

    score += idf(term) * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl/avgdl))

where tf = term frequency in the document, dl = document length,
avgdl = average document length, and idf rewards rare terms. The
``dl/avgdl`` part is length normalisation: a long document mentioning a
term once is weaker evidence than a short document mentioning it once.
"""

import json
import math
from collections import Counter
from dataclasses import dataclass, field

from .tokenizer import tokenize


@dataclass
class Document:
    doc_id: int
    url: str        # page URL, or a file path / sample name offline
    title: str
    text: str


@dataclass
class SearchResult:
    document: Document
    score: float
    snippet: str


@dataclass
class InvertedIndex:
    # term -> {doc_id: term_frequency}
    postings: dict[str, dict[int, int]] = field(default_factory=dict)
    documents: dict[int, Document] = field(default_factory=dict)
    doc_lengths: dict[int, int] = field(default_factory=dict)  # in tokens
    _next_id: int = 0

    # BM25 tuning constants (standard defaults).
    K1 = 1.5   # term-frequency saturation: repeats help, with diminishing returns
    B = 0.75   # strength of document-length normalisation (0 = none, 1 = full)

    # -- indexing ------------------------------------------------------------
    def add_document(self, url: str, title: str, text: str) -> int:
        """Index one document and return its doc_id."""
        doc_id = self._next_id
        self._next_id += 1
        self.documents[doc_id] = Document(doc_id, url, title, text)

        # Title terms are indexed twice: a title match is a strong signal.
        tokens = tokenize(title) * 2 + tokenize(text)
        self.doc_lengths[doc_id] = len(tokens)
        for term, tf in Counter(tokens).items():
            self.postings.setdefault(term, {})[doc_id] = tf
        return doc_id

    # -- statistics ------------------------------------------------------------
    @property
    def num_docs(self) -> int:
        return len(self.documents)

    @property
    def avg_doc_length(self) -> float:
        if not self.doc_lengths:
            return 0.0
        return sum(self.doc_lengths.values()) / len(self.doc_lengths)

    def document_frequency(self, term: str) -> int:
        """How many documents contain ``term``."""
        return len(self.postings.get(term, {}))

    def idf(self, term: str) -> float:
        """Inverse document frequency (Robertson/Spärck Jones form).

        The ``1 +`` inside the log keeps the value non-negative even for
        terms appearing in more than half the corpus.
        """
        df = self.document_frequency(term)
        n = self.num_docs
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    # -- searching ---------------------------------------------------------------
    def search(self, query: str, limit: int = 10) -> list[SearchResult]:
        """Return the top-``limit`` documents for ``query``, best first.

        Only documents in the postings lists of the query terms are
        scored — that is the whole point of the inverted index.
        """
        terms = tokenize(query)
        if not terms or self.num_docs == 0:
            return []

        avgdl = self.avg_doc_length or 1.0
        scores: Counter[int] = Counter()
        for term in terms:
            idf = self.idf(term)
            for doc_id, tf in self.postings.get(term, {}).items():
                dl = self.doc_lengths[doc_id]
                norm = 1 - self.B + self.B * (dl / avgdl)
                scores[doc_id] += idf * (tf * (self.K1 + 1)) / (tf + self.K1 * norm)

        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
        return [
            SearchResult(self.documents[doc_id], score,
                         make_snippet(self.documents[doc_id].text, terms))
            for doc_id, score in ranked[:limit]
        ]

    # -- persistence ---------------------------------------------------------------
    def save(self, path: str) -> None:
        """Persist the index as JSON so `index` and `search` are separate runs."""
        data = {
            "next_id": self._next_id,
            "documents": [
                {"doc_id": d.doc_id, "url": d.url, "title": d.title, "text": d.text}
                for d in self.documents.values()
            ],
            # JSON object keys must be strings; convert doc_ids back on load.
            "postings": {
                term: {str(doc_id): tf for doc_id, tf in docs.items()}
                for term, docs in self.postings.items()
            },
            "doc_lengths": {str(k): v for k, v in self.doc_lengths.items()},
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    @classmethod
    def load(cls, path: str) -> "InvertedIndex":
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        index = cls()
        index._next_id = data["next_id"]
        index.documents = {
            d["doc_id"]: Document(**d) for d in data["documents"]
        }
        index.postings = {
            term: {int(doc_id): tf for doc_id, tf in docs.items()}
            for term, docs in data["postings"].items()
        }
        index.doc_lengths = {int(k): v for k, v in data["doc_lengths"].items()}
        return index


def make_snippet(text: str, terms: list[str], width: int = 160) -> str:
    """A short excerpt of ``text`` centred on the first matching term."""
    flat = " ".join(text.split())
    lower = flat.lower()
    positions = [lower.find(t) for t in terms if lower.find(t) != -1]
    if not positions:
        return flat[:width] + ("…" if len(flat) > width else "")
    start = max(0, min(positions) - width // 3)
    end = start + width
    snippet = flat[start:end]
    if start > 0:
        snippet = "…" + snippet
    if end < len(flat):
        snippet += "…"
    return snippet
