"""Load the served models and analyze one narrative.

Try it: uv run python -m adeguard.ml.analyzer "Developed chest pain two days after the shot."
"""

import hashlib
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from tokenizers import Tokenizer

from adeguard.config import get_settings
from adeguard.ml.embedding import Embedder
from adeguard.ml.ner import Entity, EntityExtractor
from adeguard.ml.onnx import load_classifier
from adeguard.ml.seriousness import Evidence, SeriousnessClassifier


@dataclass(frozen=True)
class Result:
    serious_probability: float
    flagged: bool
    threshold: float
    evidence: list[Evidence]
    entities: list[Entity]


class Analyzer:
    """Raises on construction if any model file is missing. There is no fallback model."""

    def __init__(self, folder: Path, threads: int = 0) -> None:
        def tokenizer(name: str) -> Tokenizer:
            return Tokenizer.from_file(str(folder / name / "tokenizer.json"))

        # Matches model_versions.version, so stored results name the exact file that made them.
        self.versions = {
            task: hashlib.sha256((folder / task / "model.onnx").read_bytes()).hexdigest()[:12]
            for task in ("seriousness", "ner", "embedding")
        }
        config = json.loads((folder / "seriousness" / "config.json").read_text())
        self._threshold = float(config["threshold"])
        self._seriousness = SeriousnessClassifier(
            tokenizer("seriousness"),
            load_classifier(folder / "seriousness" / "model.onnx", threads),
            float(config["temperature"]),
        )
        self._ner = EntityExtractor(
            tokenizer("ner"), load_classifier(folder / "ner" / "model.onnx", threads)
        )
        self._embedder = Embedder(folder / "embedding", threads)

    def analyze(self, narrative: str) -> Result:
        probability = float(self._seriousness.score([narrative])[0])
        return Result(
            serious_probability=probability,
            flagged=probability >= self._threshold,
            threshold=self._threshold,
            evidence=self._seriousness.explain(narrative),
            entities=self._ner.extract(narrative),
        )

    def embed(self, narrative: str) -> np.ndarray:
        """Vector for finding similar reports in report_embeddings."""
        return np.asarray(self._embedder.embed([narrative])[0])


if __name__ == "__main__":
    analyzer = Analyzer(get_settings().artifacts_dir)
    print(json.dumps(asdict(analyzer.analyze(" ".join(sys.argv[1:]))), indent=2))
