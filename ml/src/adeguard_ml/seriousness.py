"""Predict whether a report has a serious recorded outcome, from its narrative alone.

Split by time, as the model would be used: train on reports first received January-May 2025,
select on June, test on July-August. Repeated narratives keep only their earliest report, so no
text appears twice.
"""

import argparse
import re

import numpy as np
import pandas as pd
import torch
from adeguard.db.session import get_engine
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    precision_recall_curve,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline, make_pipeline
from transformers import AutoModelForSequenceClassification, AutoTokenizer, DataCollatorWithPadding

from adeguard_ml.common import (
    ARTIFACTS,
    BIOBERT,
    BIOBERT_REVISION,
    SEED,
    bootstrap,
    fine_tune,
    save_report,
)

TARGET_RECALL = 0.80
MAX_LENGTH = 512

# Words that restate the outcome checkboxes. Removing them shows how much a model relies on them.
OUTCOME_WORDS = re.compile(
    r"\b(hospital\w*|admi(?:tted|ssion)\w*|inpatient|icu|intensive care|died|dead|deaths?|deceased"
    r"|fatal\w*|passed away|disab\w+|life[\s-]*threat\w*|(?:non[\s-]*)?serious\w*"
    r"|criteria|reported causes?)\b",
    re.IGNORECASE,
)

# Manufacturers paste in case-processing text such as "seriousness criteria: hospitalization".
# It can state the label outright, so results are also reported by source.
COMPANY_TEXT = re.compile(
    r"spontaneous|this (?:non-)?serious|company|regulatory authority|criteria", re.IGNORECASE
)


def load_reports() -> dict[str, pd.DataFrame]:
    frame = pd.read_sql(
        "SELECT vaers_id, narrative, first_received_date, is_serious::int AS label"
        " FROM reports WHERE narrative IS NOT NULL ORDER BY first_received_date, vaers_id",
        get_engine(),
        parse_dates=["first_received_date"],
    )
    # Letters only, so templated reports that differ in dates or lot numbers count as repeats.
    key = frame["narrative"].str.lower().str.replace(r"[^a-z]+", "", regex=True)
    frame = frame[~key.duplicated()]
    received = frame["first_received_date"]
    return {
        "train": frame[received < "2025-06-01"],
        "val": frame[(received >= "2025-06-01") & (received < "2025-07-01")],
        "test": frame[received >= "2025-07-01"],
    }


def mask(texts: pd.Series) -> pd.Series:
    return texts.str.replace(OUTCOME_WORDS, " ", regex=True)


def train_baseline(train: pd.DataFrame, val: pd.DataFrame) -> Pipeline:
    def fit(c: float) -> Pipeline:
        pipeline = make_pipeline(
            TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=100_000, sublinear_tf=True),
            LogisticRegression(C=c, max_iter=2000),
        )
        return pipeline.fit(train["narrative"], train["label"])

    candidates = [fit(c) for c in (0.3, 1, 3, 10, 30)]
    return max(
        candidates,
        key=lambda m: average_precision_score(
            val["label"], m.predict_proba(val["narrative"])[:, 1]
        ),
    )


def transformer_scores(model, tokenizer, texts: pd.Series) -> np.ndarray:
    order = np.argsort(texts.str.len().to_numpy())
    scores = np.empty(len(texts))
    values = texts.to_numpy()
    for start in range(0, len(order), 16):
        rows = order[start : start + 16]
        inputs = tokenizer(
            list(values[rows]),
            truncation=True,
            max_length=MAX_LENGTH,
            padding=True,
            return_tensors="pt",
        ).to("cuda")
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
            scores[rows] = model(**inputs).logits.float().softmax(-1)[:, 1].cpu().numpy()
    return scores


def train_transformer(train: pd.DataFrame, val: pd.DataFrame):
    tokenizer = AutoTokenizer.from_pretrained(BIOBERT, revision=BIOBERT_REVISION)
    model = AutoModelForSequenceClassification.from_pretrained(
        BIOBERT, revision=BIOBERT_REVISION, num_labels=2
    )
    encoded = tokenizer(list(train["narrative"]), truncation=True, max_length=MAX_LENGTH)
    features = [
        {"input_ids": ids, "attention_mask": attention, "labels": int(label)}
        for ids, attention, label in zip(
            encoded["input_ids"], encoded["attention_mask"], train["label"], strict=True
        )
    ]

    def validate(m) -> float:
        return average_precision_score(
            val["label"], transformer_scores(m, tokenizer, val["narrative"])
        )

    model = fine_tune(
        model,
        features,
        DataCollatorWithPadding(tokenizer),
        validate,
        epochs=3,
        batch_size=8,
        accumulate=2,
    )
    return model, tokenizer


def choose_threshold(y: np.ndarray, scores: np.ndarray) -> float:
    """Highest threshold that still reaches the target recall on validation data."""
    _, recall, thresholds = precision_recall_curve(y, scores)
    return float(thresholds[recall[:-1] >= TARGET_RECALL].max())


def evaluate(y: np.ndarray, scores: np.ndarray, threshold: float) -> dict[str, object]:
    flagged = scores >= threshold
    return {
        "average_precision": bootstrap(lambda i: average_precision_score(y[i], scores[i]), len(y)),
        "roc_auc": bootstrap(lambda i: roc_auc_score(y[i], scores[i]), len(y)),
        "brier": brier_score_loss(y, scores),
        "threshold": threshold,
        "recall": float(flagged[y == 1].mean()),
        "precision": float(y[flagged].mean()),
        "flagged_share": float(flagged.mean()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-only", action="store_true")
    args = parser.parse_args()

    raw = load_reports()
    masked = {k: v.assign(narrative=mask(v["narrative"])) for k, v in raw.items()}
    report: dict[str, object] = {
        "split": {
            name: {"reports": len(part), "serious_rate": part["label"].mean()}
            for name, part in raw.items()
        },
        "target_recall": TARGET_RECALL,
        "seed": SEED,
    }
    test_y = raw["test"]["label"].to_numpy()
    val_y = raw["val"]["label"].to_numpy()
    company = raw["test"]["narrative"].str.contains(COMPANY_TEXT).to_numpy()
    test_scores: dict[str, np.ndarray] = {}

    def record(name: str, score) -> None:
        val_scores = score(raw_or_masked["val"]["narrative"])
        test_scores[name] = score(raw_or_masked["test"]["narrative"])
        report[name] = {
            "val_average_precision": average_precision_score(val_y, val_scores),
            "test": evaluate(test_y, test_scores[name], choose_threshold(val_y, val_scores)),
            "test_average_precision_by_source": {
                source: {
                    "reports": int(rows.sum()),
                    "serious_rate": test_y[rows].mean(),
                    "average_precision": average_precision_score(
                        test_y[rows], test_scores[name][rows]
                    ),
                }
                for source, rows in {"company": company, "other": ~company}.items()
            },
        }

    for suffix, raw_or_masked in (("", raw), ("_outcome_words_masked", masked)):
        baseline = train_baseline(raw_or_masked["train"], raw_or_masked["val"])
        record("tfidf_logreg" + suffix, lambda t, m=baseline: m.predict_proba(t)[:, 1])
        if args.baseline_only:
            continue
        model, tokenizer = train_transformer(raw_or_masked["train"], raw_or_masked["val"])
        record("biobert" + suffix, lambda t, m=model, k=tokenizer: transformer_scores(m, k, t))
        if not suffix:
            folder = ARTIFACTS / "seriousness" / "pytorch"
            model.half().save_pretrained(folder)
            tokenizer.save_pretrained(folder)
        del model
        torch.cuda.empty_cache()

    if not args.baseline_only:
        a, b = test_scores["biobert"], test_scores["tfidf_logreg"]
        report["biobert_minus_baseline_average_precision"] = bootstrap(
            lambda i: (
                average_precision_score(test_y[i], a[i]) - average_precision_score(test_y[i], b[i])
            ),
            len(test_y),
        )
    save_report("seriousness_baseline" if args.baseline_only else "seriousness", report)


if __name__ == "__main__":
    main()
