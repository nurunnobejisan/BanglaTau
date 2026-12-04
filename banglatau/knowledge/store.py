"""Effective-dated policy retrieval for C9 (BanglaTau v4.0).

The C9 condition withholds static policy text: agents must call
``search_policies(query, effective_date)`` to fetch the circulars that apply
*as of* a date, then act.  The store is deterministic BM25-lite over a
versioned corpus — no embedding models, no network — so oracle replay and CI
stay sound.

Corpus location: ``tasks/policy_rag/knowledge.jsonl`` (one JSON object per
line, fields matching :class:`banglatau.core.interfaces.PolicyDocument`).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from banglatau.core.interfaces import PolicyDocument
from banglatau.paths import repo_root, tasks_dir

__all__ = ["PolicyStore", "corpus_path", "default_store", "load_corpus"]

_TOKEN_RE = re.compile(r"[\w\u0980-\u09FF]+")


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def corpus_path() -> Path:
    """Default location of the versioned policy corpus."""
    env = None  # kept simple: the corpus ships with the repo/domain folder.
    del env
    return tasks_dir() / "policy_rag" / "knowledge.jsonl"


def load_corpus(path: Path | None = None) -> list[PolicyDocument]:
    path = path or corpus_path()
    if not path.exists():
        return []
    docs: list[PolicyDocument] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        docs.append(
            PolicyDocument(
                doc_id=row["doc_id"],
                title=row["title"],
                text=row["text"],
                domain=row["domain"],
                effective_date=row["effective_date"],
                source=row.get("source", "policy_rag"),
                tags=tuple(row.get("tags") or ()),
            )
        )
    return docs


class PolicyStore:
    """In-memory effective-dated retrieval over policy documents.

    ``search(query, effective_date=...)`` returns only documents that are in
    force *as of* the given date: ``effective_date <= date`` and not yet
    superseded.  Scoring is deterministic token overlap with title boosts.
    """

    def __init__(self, docs: list[PolicyDocument]):
        self._docs = list(docs)
        self._by_id = {d.doc_id: d for d in self._docs}
        self._df: Counter[str] = Counter()
        for doc in self._docs:
            for token in set(_tokens(f"{doc.title} {doc.text}")):
                self._df[token] += 1

    @classmethod
    def from_jsonl(cls, path: Path | None = None) -> PolicyStore:
        return cls(load_corpus(path))

    def count(self) -> int:
        return len(self._docs)

    def get(self, doc_id: str) -> PolicyDocument | None:
        return self._by_id.get(doc_id)

    def is_in_force(self, doc_id: str, as_of: str) -> bool:
        """True when ``doc_id`` is the governing version of its series on ``as_of``."""
        doc = self._by_id.get(doc_id)
        if doc is None or doc.effective_date > as_of:
            return False
        series = _series_of(doc)
        if series is None:
            return True
        return not any(
            other.doc_id != doc_id
            and _series_of(other) == series
            and doc.effective_date < other.effective_date <= as_of
            for other in self._docs
        )

    def all_ids(self) -> list[str]:
        return sorted(self._by_id)

    def _in_force(self, doc: PolicyDocument, as_of: str | None) -> bool:
        if as_of is not None:
            if doc.effective_date > as_of:
                return False
            series = _series_of(doc)
            if series is not None:
                for other in self._docs:
                    if (
                        other.doc_id != doc.doc_id
                        and _series_of(other) == series
                        and other.effective_date > doc.effective_date
                        and other.effective_date <= as_of
                    ):
                        return False  # superseded by a newer circular in the series
        return True

    def search(
        self,
        query: str,
        *,
        effective_date: str | None = None,
        domain: str | None = None,
        k: int = 5,
    ) -> list[PolicyDocument]:
        candidates = [d for d in self._docs if domain is None or d.domain == domain]
        candidates = [d for d in candidates if self._in_force(d, effective_date)]
        q_tokens = _tokens(query)
        if not q_tokens:
            return sorted(candidates, key=lambda d: d.doc_id)[:k]
        scored: list[tuple[float, str, PolicyDocument]] = []
        for doc in candidates:
            title_tokens = set(_tokens(doc.title))
            text_tokens = set(_tokens(doc.text))
            score = 0.0
            for token in q_tokens:
                df = self._df.get(token, 0)
                idf = 1.0 + (len(self._docs) / (1 + df)) ** 0.5
                if token in title_tokens:
                    score += 3.0 * idf
                if token in text_tokens:
                    score += 1.0 * idf
            scored.append((-score, doc.doc_id, doc))
        scored.sort(key=lambda item: (item[0], item[1]))
        return [doc for _s, _id, doc in scored if _s < 0][:k]


def _series_of(doc: PolicyDocument) -> str | None:
    """Series key carried as the first ``series:`` tag (set by the generator)."""
    for tag in doc.tags:
        if tag.startswith("series:"):
            return tag.removeprefix("series:")
    return None


def _same_series(a: PolicyDocument, b: PolicyDocument) -> bool:
    """Same circular series = same tags prefix and base title (before 'vN')."""
    a_base = a.title.split(" v")[0].strip().lower()
    b_base = b.title.split(" v")[0].strip().lower()
    return a_base == b_base


def default_store() -> PolicyStore:
    """Load the shipped C9 corpus; raise a clear error when it is missing."""
    docs = load_corpus()
    if not docs:
        raise FileNotFoundError(
            f"policy corpus not found at {corpus_path()}; run scripts/generate_policy_corpus.py"
        )
    return PolicyStore(docs)


_ = repo_root  # keep import for API symmetry with other path helpers
