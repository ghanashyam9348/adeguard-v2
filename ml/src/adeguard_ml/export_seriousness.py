"""Export the seriousness model to 8-bit ONNX, calibrate it, and re-score what will be served."""

import json
import shutil

import numpy as np
import torch
from adeguard.ml.onnx import load_classifier
from adeguard.ml.seriousness import SeriousnessClassifier
from scipy.optimize import minimize_scalar
from sklearn.metrics import log_loss
from tokenizers import Tokenizer
from transformers import AutoModelForSequenceClassification

from adeguard_ml.common import ARTIFACTS, SEED, save_report
from adeguard_ml.onnx_export import export
from adeguard_ml.seriousness import choose_threshold, evaluate, load_reports

SOURCE = ARTIFACTS / "seriousness" / "pytorch"
TARGET = ARTIFACTS / "seriousness"


def fit_temperature(y: np.ndarray, scores: np.ndarray) -> float:
    """One number that corrects over- or under-confidence without changing the ranking."""
    clipped = np.clip(scores, 1e-6, 1 - 1e-6)
    logit = np.log(clipped / (1 - clipped))
    fit = minimize_scalar(
        lambda t: log_loss(y, 1 / (1 + np.exp(-logit / t))), bounds=(0.2, 10), method="bounded"
    )
    return float(fit.x)


def check_explanations(
    classifier: SeriousnessClassifier, texts: list[str], scores: np.ndarray, threshold: float
) -> dict[str, float]:
    """Removing the three passages ranked highest together should beat removing three at random."""
    rng = np.random.default_rng(SEED)
    flagged = [t for t, s in zip(texts, scores, strict=True) if s >= threshold]
    drops: dict[str, list[float]] = {"top": [], "random": []}
    for i in rng.permutation(len(flagged)):
        evidence = classifier.explain(flagged[i])
        if len(evidence) < 6:
            continue
        ranked = sorted(evidence, key=lambda e: -e.effect)
        picks = {
            "top": ranked[:3],
            "random": [evidence[j] for j in rng.permutation(len(evidence))[:3]],
        }
        variants = []
        for chosen in picks.values():
            text = flagged[i]
            for e in sorted(chosen, key=lambda e: -e.start):
                text = text[: e.start] + " " + text[e.end :]
            variants.append(text)
        full, top, random = classifier.score([flagged[i], *variants])
        drops["top"].append(full - top)
        drops["random"].append(full - random)
        if len(drops["top"]) == 100:
            break
    return {
        "reports": len(drops["top"]),
        "mean_score_drop_top_3": float(np.mean(drops["top"])),
        "mean_score_drop_random_3": float(np.mean(drops["random"])),
    }


def main() -> None:
    target = TARGET / "model.onnx"
    model = AutoModelForSequenceClassification.from_pretrained(SOURCE, dtype=torch.float32)
    export(model, target)
    shutil.copy(SOURCE / "tokenizer.json", TARGET / "tokenizer.json")

    parts = load_reports()
    tokenizer = Tokenizer.from_file(str(TARGET / "tokenizer.json"))
    predict = load_classifier(target)
    val_y, test_y = (parts[p]["label"].to_numpy() for p in ("val", "test"))
    val, test = (parts[p]["narrative"].tolist() for p in ("val", "test"))

    raw = SeriousnessClassifier(tokenizer, predict)
    raw_val, raw_test = raw.score(val), raw.score(test)
    temperature = fit_temperature(val_y, raw_val)

    def rescale(p: np.ndarray) -> np.ndarray:
        odds = np.clip(p, 1e-12, 1 - 1e-12)
        return 1 / (1 + ((1 - odds) / odds) ** (1 / temperature))

    threshold = choose_threshold(val_y, rescale(raw_val))
    scores = rescale(raw_test)
    classifier = SeriousnessClassifier(tokenizer, predict, temperature)
    (TARGET / "config.json").write_text(
        json.dumps({"temperature": temperature, "threshold": threshold}, indent=2)
    )
    save_report(
        "seriousness_int8",
        {
            "size_mb": target.stat().st_size / 1e6,
            "temperature": temperature,
            "brier_before_calibration": float(np.mean((raw_test - test_y) ** 2)),
            "test": evaluate(test_y, scores, threshold),
            "explanations": check_explanations(classifier, test, scores, threshold),
        },
    )


if __name__ == "__main__":
    main()
