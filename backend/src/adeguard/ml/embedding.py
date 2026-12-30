"""Sentence embeddings with ONNX Runtime."""

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from adeguard.ml import EMBEDDING_DIMENSIONS as DIMENSIONS

MAX_TOKENS = 256  # the length all-MiniLM-L6-v2 was trained for


class Embedder:
    """Embeds texts as unit vectors. A long text is the average of its consecutive chunks."""

    def __init__(self, folder: Path) -> None:
        self._tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self._tokenizer.enable_truncation(MAX_TOKENS)
        self._tokenizer.no_padding()
        self._session = ort.InferenceSession(
            folder / "model.onnx", providers=["CPUExecutionProvider"]
        )

    def _chunks(self, chunks: list[tuple[list[int], int]], batch_size: int) -> np.ndarray:
        """Mean-pooled vectors for token lists, computed in batches of similar length."""
        out = np.empty((len(chunks), DIMENSIONS), dtype=np.float32)
        order = sorted(range(len(chunks)), key=lambda i: len(chunks[i][0]))
        for start in range(0, len(order), batch_size):
            rows = order[start : start + batch_size]
            width = len(chunks[rows[-1]][0])
            ids = np.zeros((len(rows), width), dtype=np.int64)
            for r, i in enumerate(rows):
                ids[r, : len(chunks[i][0])] = chunks[i][0]
            mask = (ids != 0).astype(np.int64)  # [PAD] is id 0
            hidden = self._session.run(
                None,
                {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)},
            )[0]
            weights = mask[:, :, None]
            out[rows] = (hidden * weights).sum(axis=1) / weights.sum(axis=1)
        return out

    def embed(self, texts: Sequence[str], batch_size: int = 32) -> np.ndarray:
        chunks: list[tuple[list[int], int]] = []
        for row, encoding in enumerate(self._tokenizer.encode_batch(list(texts))):
            chunks.extend((e.ids, row) for e in (encoding, *encoding.overflowing))
        vectors = self._chunks(chunks, batch_size)
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)

        totals = np.zeros((len(texts), DIMENSIONS), dtype=np.float32)
        lengths = np.array([len(ids) for ids, _ in chunks], dtype=np.float32)
        np.add.at(totals, [row for _, row in chunks], vectors * lengths[:, None])
        return np.asarray(totals / np.linalg.norm(totals, axis=1, keepdims=True))
