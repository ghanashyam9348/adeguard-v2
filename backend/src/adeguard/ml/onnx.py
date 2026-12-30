from pathlib import Path

import numpy as np
import onnxruntime as ort

from adeguard.ml.ner import Predict


def load_classifier(path: Path) -> Predict:
    """Wrap an exported BERT classifier as a function from token ids and mask to logits."""
    session = ort.InferenceSession(path, providers=["CPUExecutionProvider"])

    def predict(ids: np.ndarray, mask: np.ndarray) -> np.ndarray:
        logits = session.run(["logits"], {"input_ids": ids, "attention_mask": mask})[0]
        return np.asarray(logits, dtype=np.float32)

    return predict
