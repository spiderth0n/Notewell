"""A lunr-style search index: prebuilt JSON, queried identically in Python and JavaScript.

Index shape::

    {"version": 1,
     "docs":  [{"id": slug, "title": str, "tags": [str], "snippet": str}, ...],
     "index": {term: [idf, [[docIndex, weight], ...]], ...}}

The tokenizer, stemmer and ranking here are mirrored by web/search.js.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from typing import Any

from .core import Note, strip_code

STOPWORDS = frozenset(
    "a an and are as at be but by for if in into is it no not of on or such that the their "
    "then there these they this to was will with".split()
)
FIELD_WEIGHTS = {"title": 5.0, "tags": 3.0, "body": 1.0}
_TOKEN = re.compile(r"[a-z0-9]+")
_COMBINING = re.compile("[\u0300-\u036f]")


def fold(text: str) -> str:
    return _COMBINING.sub("", unicodedata.normalize("NFKD", text)).lower()


def stem(token: str) -> str:
    """A deliberately tiny stemmer: strips -ing, -ed and plural -s."""
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def raw_tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(fold(text)) if t not in STOPWORDS]


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in raw_tokens(text)]


def plain_text(markdown: str) -> str:
    text = strip_code(markdown)
    text = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[#*_>|~-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def build_index(notes: list[Note]) -> dict[str, Any]:
    docs: list[dict[str, Any]] = []
    postings: dict[str, dict[int, float]] = {}
    for n, note in enumerate(sorted(notes, key=lambda x: x.slug)):
        text = plain_text(note.body)
        docs.append(
            {"id": note.slug, "title": note.title, "tags": note.tags, "snippet": text[:160]}
        )
        fields = {
            "title": tokenize(note.title),
            "tags": [t for tag in note.tags for t in tokenize(tag.replace("/", " "))],
            "body": tokenize(text),
        }
        weights: dict[str, float] = {}
        for name, tokens in fields.items():
            for term, tf in Counter(tokens).items():
                weights[term] = weights.get(term, 0.0) + FIELD_WEIGHTS[name] * (1 + math.log(tf))
        for term, weight in weights.items():
            postings.setdefault(term, {})[n] = round(weight, 3)
    total = max(len(docs), 1)
    index = {
        term: [round(math.log(1 + total / len(p)), 4), [[d, w] for d, w in sorted(p.items())]]
        for term, p in sorted(postings.items())
    }
    return {"version": 1, "docs": docs, "index": index}


def search(index: dict[str, Any], query: str, limit: int = 10) -> list[dict[str, Any]]:
    """AND search; the last query term also matches as a prefix (half weight)."""
    terms = raw_tokens(query)
    if not terms:
        return []
    scores: dict[int, float] | None = None
    for i, raw in enumerate(terms):
        part: dict[int, float] = {}
        exact = stem(raw)
        for key, entry in index["index"].items():
            if key == exact:
                factor = 1.0
            elif i == len(terms) - 1 and key.startswith(raw):
                factor = 0.5
            else:
                continue
            for doc, weight in entry[1]:
                part[doc] = part.get(doc, 0.0) + factor * entry[0] * weight
        scores = part if scores is None else {d: s + part[d] for d, s in scores.items() if d in part}
        if not scores:
            return []
    assert scores is not None
    docs = index["docs"]
    ranked = sorted(scores.items(), key=lambda kv: (-round(kv[1], 4), docs[kv[0]]["id"]))
    return [
        {
            "id": docs[d]["id"],
            "title": docs[d]["title"],
            "tags": docs[d]["tags"],
            "snippet": docs[d]["snippet"],
            "score": round(s, 4),
        }
        for d, s in ranked[: max(limit, 0)]
    ]
