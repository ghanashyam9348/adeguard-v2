"""Entity extraction from narratives of any length."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

LABELS = ("O", "B-ADE", "I-ADE", "B-DRUG", "I-DRUG")
WORD = re.compile(r"\w+|[^\w\s]")
WINDOW = 256
STRIDE = 64

# Takes input_ids and attention_mask, both (batch, tokens); returns logits.
Predict = Callable[[np.ndarray, np.ndarray], np.ndarray]


@dataclass(frozen=True)
class Entity:
    label: str
    start: int
    end: int
    text: str
    score: float


def softmax(logits: np.ndarray) -> np.ndarray:
    exp = np.exp(logits - logits.max(axis=-1, keepdims=True))
    return np.asarray(exp / exp.sum(axis=-1, keepdims=True))


class EntityExtractor:
    """Labels whole words, read from each word's first token.

    Entities are character spans of the input, so their text is always an exact quote. Long
    texts use overlapping windows, and each word is read where it has the most context.
    """

    def __init__(self, tokenizer: Any, predict: Predict, labels: tuple[str, ...] = LABELS) -> None:
        self._tokenizer = tokenizer  # tokenizers.Tokenizer, whose type stubs are incomplete
        self._tokenizer.enable_truncation(WINDOW, stride=STRIDE)
        self._tokenizer.no_padding()
        self._predict = predict
        self._labels = labels

    def _word_probabilities(self, words: list[str]) -> np.ndarray:
        first = self._tokenizer.encode(words, is_pretokenized=True)
        windows = [first, *first.overflowing]
        length = max(len(w.ids) for w in windows)
        for window in windows:
            window.pad(length)  # BERT's [PAD] is id 0, the default
        ids = np.array([w.ids for w in windows], dtype=np.int64)
        mask = np.array([w.attention_mask for w in windows], dtype=np.int64)
        probabilities = np.concatenate(
            [softmax(self._predict(ids[i : i + 8], mask[i : i + 8])) for i in range(0, len(ids), 8)]
        )

        out = np.zeros((len(words), len(self._labels)))
        out[:, self._labels.index("O")] = 1.0
        context = np.full(len(words), -1)
        for w, window in enumerate(windows):
            used = sum(window.attention_mask)
            previous = None
            for position, word in enumerate(window.word_ids):
                # A window can open mid-word; only a word's true first token carries its label.
                is_first = word is not None and word != previous
                if is_first and not window.tokens[position].startswith("##"):
                    room = min(position, used - 1 - position)
                    if room > context[word]:
                        context[word] = room
                        out[word] = probabilities[w, position]
                previous = word
        return out

    def extract(self, text: str) -> list[Entity]:
        words = list(WORD.finditer(text))
        if not words:
            return []
        probabilities = self._word_probabilities([w.group() for w in words])
        best = probabilities.argmax(axis=1)

        groups: list[tuple[str, list[int]]] = []
        for i, label_id in enumerate(best):
            prefix, _, label = self._labels[label_id].partition("-")
            if not label:
                continue
            follows = bool(groups) and groups[-1][0] == label and groups[-1][1][-1] == i - 1
            if prefix == "I" and follows:
                groups[-1][1].append(i)
            else:
                groups.append((label, [i]))

        entities = []
        for label, indices in groups:
            start, end = words[indices[0]].start(), words[indices[-1]].end()
            score = float(np.mean([probabilities[i, best[i]] for i in indices]))
            entities.append(Entity(label, start, end, text[start:end], score))
        return entities
