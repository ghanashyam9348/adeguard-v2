"""Score a narrative for seriousness and show which sentences drove the score."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from adeguard.ml.ner import Predict, softmax

MAX_TOKENS = 512
MAX_SEGMENTS = 24
SENTENCE = re.compile(r"\S.*?(?:[.!?;](?=\s)|\n|$)", re.DOTALL)


@dataclass(frozen=True)
class Evidence:
    """How much the score falls when this passage is removed. Negative means it rises."""

    start: int
    end: int
    text: str
    effect: float


def segments(text: str) -> list[tuple[int, int]]:
    """Sentence spans, merged into at most MAX_SEGMENTS to bound the cost of explaining."""
    spans = [(m.start(), m.end()) for m in SENTENCE.finditer(text)]
    size = -(-len(spans) // MAX_SEGMENTS) or 1
    groups = [spans[i : i + size] for i in range(0, len(spans), size)]
    return [(group[0][0], group[-1][1]) for group in groups]


class SeriousnessClassifier:
    def __init__(self, tokenizer: Any, predict: Predict, temperature: float = 1.0) -> None:
        self._tokenizer = tokenizer
        self._tokenizer.enable_truncation(MAX_TOKENS)
        self._tokenizer.no_padding()
        self._predict = predict
        self._temperature = temperature

    def score(self, texts: Sequence[str], batch_size: int = 1) -> np.ndarray:
        """Probability of a serious outcome for each text.

        On a CPU, larger batches are no faster and need much more memory. They also shift 8-bit
        scores slightly, because the rounding range is shared by the batch.
        """
        tokens = [e.ids for e in self._tokenizer.encode_batch(list(texts))]
        order = sorted(range(len(tokens)), key=lambda i: len(tokens[i]))
        out = np.empty(len(tokens))
        for begin in range(0, len(order), batch_size):
            rows = order[begin : begin + batch_size]
            ids = np.zeros((len(rows), len(tokens[rows[-1]])), dtype=np.int64)
            for r, i in enumerate(rows):
                ids[r, : len(tokens[i])] = tokens[i]
            logits = self._predict(ids, (ids != 0).astype(np.int64))
            out[rows] = softmax(logits / self._temperature)[:, 1]
        return out

    def explain(self, text: str) -> list[Evidence]:
        """Remove each passage in turn and measure the change. Exact for the model as deployed."""
        spans = segments(text)
        if len(spans) < 2:
            return []  # removing the only passage leaves nothing to score
        scores = self.score([text, *(text[:start] + " " + text[end:] for start, end in spans)])
        return [
            Evidence(start, end, text[start:end], float(scores[0] - score))
            for (start, end), score in zip(spans, scores[1:], strict=True)
        ]
