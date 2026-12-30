"""ADE Corpus V2 (Gurulingappa et al., 2012): human-annotated drugs and adverse effects.

The original file is used because it keeps PubMed IDs, which allow a split by article. The
common Hugging Face copy drops them. Sentences from one article share drugs and effects, so
splitting by sentence would leak.
"""

import hashlib
import re
import urllib.request
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from adeguard_ml.common import ROOT, SEED

URL = (
    "https://raw.githubusercontent.com/trunghlt/AdverseDrugReaction/"
    "2851af96e26050cf551a2e1f716ff861f7b1059b/ADE-Corpus-V2/DRUG-AE.rel"
)
SHA256 = "542cdc483ccc94927762eaf2c9a8ecac49a6c10037dda2895be6a6e20160f75a"

Span = tuple[str, int, int]


@dataclass(frozen=True)
class Sentence:
    article: str
    text: str
    spans: tuple[Span, ...]


def _read() -> str:
    path = ROOT / "data" / "ade_corpus" / "DRUG-AE.rel"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URL, path)
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != SHA256:
        raise ValueError(f"{path} does not match the expected checksum")
    return content.decode("utf-8")


def sentence_start(text: str, mentions: set[tuple[str, str, int, int]]) -> int:
    """Offsets are relative to the document. Find the one sentence start that fits them all."""
    candidates = [
        {begin - match.start() for match in re.finditer(re.escape(mention), text)}
        for _, mention, begin, _ in mentions
    ]
    (start,) = set.intersection(*candidates)
    return start


def drop_overlaps(spans: set[Span]) -> tuple[Span, ...]:
    """BIO tags cannot nest, so keep the longer of two overlapping spans."""
    kept: list[Span] = []
    for span in sorted(spans, key=lambda s: (s[1] - s[2], s)):
        if all(span[2] <= other[1] or span[1] >= other[2] for other in kept):
            kept.append(span)
    return tuple(sorted(kept, key=lambda s: s[1]))


def load() -> list[Sentence]:
    mentions = defaultdict(set)
    article_of: dict[str, str] = {}
    for line in _read().splitlines():
        article, text, ade, ade_start, ade_end, drug, drug_start, drug_end = line.split("|")
        article_of.setdefault(text, article)
        # One sentence appears in two articles; keep the offsets of the first.
        if article_of[text] == article:
            mentions[text].add(("ADE", ade, int(ade_start), int(ade_end)))
            mentions[text].add(("DRUG", drug, int(drug_start), int(drug_end)))
    sentences = []
    for text, found in mentions.items():
        offset = sentence_start(text, found)
        spans = {(label, begin - offset, end - offset) for label, _, begin, end in found}
        sentences.append(Sentence(article_of[text], text, drop_overlaps(spans)))
    return sentences


def split(sentences: list[Sentence]) -> dict[str, list[Sentence]]:
    """80/10/10 by article."""
    articles = sorted({s.article for s in sentences})
    np.random.default_rng(SEED).shuffle(articles)
    cut = len(articles) // 10
    test, val = set(articles[:cut]), set(articles[cut : 2 * cut])
    parts: dict[str, list[Sentence]] = {"train": [], "val": [], "test": []}
    for sentence in sentences:
        name = "test" if sentence.article in test else "val" if sentence.article in val else "train"
        parts[name].append(sentence)
    return parts
