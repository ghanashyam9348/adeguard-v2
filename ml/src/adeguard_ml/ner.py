"""Train and evaluate drug and adverse-effect extraction.

Accuracy is measured on ADE Corpus articles unseen in training. That corpus is medical
literature, so a second check uses VAERS: MedDRA terms that human coders assigned and that
also appear word for word in the narrative should be found as ADE.
"""

import re
from collections import Counter

import numpy as np
import pandas as pd
import torch
from adeguard.db.session import get_engine
from adeguard.ml.ner import LABELS, WINDOW, WORD, Entity, EntityExtractor
from transformers import (
    AutoModelForTokenClassification,
    AutoTokenizer,
    DataCollatorForTokenClassification,
)

from adeguard_ml.ade_corpus import Sentence, Span, load, split
from adeguard_ml.common import (
    ARTIFACTS,
    BIOBERT,
    BIOBERT_REVISION,
    SEED,
    bootstrap,
    fine_tune,
    save_report,
)


class Dictionary:
    """Baseline: mark every phrase that was annotated in the training sentences, longest first."""

    def __init__(self, sentences: list[Sentence]) -> None:
        seen: dict[str, Counter[str]] = {}
        for sentence in sentences:
            for label, start, end in sentence.spans:
                seen.setdefault(sentence.text[start:end].lower(), Counter())[label] += 1
        self._labels = {phrase: counts.most_common(1)[0][0] for phrase, counts in seen.items()}
        phrases = sorted(self._labels, key=lambda p: (-len(p), p))
        self._pattern = re.compile(
            rf"(?<!\w)(?:{'|'.join(map(re.escape, phrases))})(?!\w)", re.IGNORECASE
        )

    def extract(self, text: str) -> list[Entity]:
        return [
            Entity(self._labels[m.group().lower()], m.start(), m.end(), m.group(), 1.0)
            for m in self._pattern.finditer(text)
        ]


Extractor = EntityExtractor | Dictionary


def bio_labels(sentence: Sentence) -> tuple[list[str], list[int]]:
    words, labels = [], []
    previous: Span | None = None
    for word in WORD.finditer(sentence.text):
        span = next((s for s in sentence.spans if word.start() < s[2] and word.end() > s[1]), None)
        words.append(word.group())
        if span is None:
            labels.append(0)
        else:
            labels.append(LABELS.index(("I-" if span == previous else "B-") + span[0]))
        previous = span
    return words, labels


def encode(tokenizer, sentence: Sentence) -> dict[str, list[int]]:
    words, word_labels = bio_labels(sentence)
    encoded = tokenizer(words, is_split_into_words=True, truncation=True, max_length=WINDOW)
    labels, previous = [], None
    for word in encoded.word_ids():
        labels.append(-100 if word is None or word == previous else word_labels[word])
        previous = word
    return {
        "input_ids": encoded["input_ids"],
        "attention_mask": encoded["attention_mask"],
        "labels": labels,
    }


def torch_extractor(model, tokenizer, labels: tuple[str, ...] = LABELS) -> EntityExtractor:
    def predict(ids: np.ndarray, mask: np.ndarray) -> np.ndarray:
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
            logits = model(
                input_ids=torch.from_numpy(ids).cuda(),
                attention_mask=torch.from_numpy(mask).cuda(),
            ).logits
        return logits.float().cpu().numpy()

    return EntityExtractor(tokenizer.backend_tokenizer, predict, labels)


def overlaps(a: Span, b: Span) -> bool:
    return a[0] == b[0] and a[1] < b[2] and b[1] < a[2]


def count_matches(
    extractor: Extractor, sentences: list[Sentence], label: str
) -> dict[str, np.ndarray]:
    """Per sentence: gold, predicted, exact hits, and overlap hits seen from each side."""
    rows = []
    for sentence in sentences:
        gold = [s for s in sentence.spans if s[0] == label]
        found = [
            (e.label, e.start, e.end) for e in extractor.extract(sentence.text) if e.label == label
        ]
        rows.append(
            (
                len(gold),
                len(found),
                len(set(gold) & set(found)),
                sum(any(overlaps(g, f) for f in found) for g in gold),
                sum(any(overlaps(f, g) for g in gold) for f in found),
            )
        )
    return dict(
        zip(
            ("gold", "found", "exact", "gold_overlap", "found_overlap"),
            np.array(rows).T,
            strict=True,
        )
    )


def f1(precision: float, recall: float) -> float:
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def evaluate(extractor: Extractor, sentences: list[Sentence]) -> dict[str, object]:
    # Resample whole articles, because sentences of one article are not independent.
    articles = pd.Series([s.article for s in sentences])
    rows_of = [np.asarray(rows) for rows in articles.groupby(articles).indices.values()]
    report: dict[str, object] = {}
    for label in ("ADE", "DRUG"):
        c = count_matches(extractor, sentences, label)

        def exact_f1(picked: np.ndarray, c=c) -> float:
            rows = np.concatenate([rows_of[i] for i in picked])
            total = c["gold"][rows].sum() + c["found"][rows].sum()
            return 2 * c["exact"][rows].sum() / total if total else 0.0

        found = max(c["found"].sum(), 1)
        report[label] = {
            "exact_f1": bootstrap(exact_f1, len(rows_of)),
            "exact_precision": c["exact"].sum() / found,
            "exact_recall": c["exact"].sum() / c["gold"].sum(),
            "overlap_f1": f1(
                c["found_overlap"].sum() / found, c["gold_overlap"].sum() / c["gold"].sum()
            ),
            "gold_entities": int(c["gold"].sum()),
        }
    return report


def load_coded_narratives(limit: int = 1000) -> pd.DataFrame:
    return pd.read_sql(
        """
        SELECT narrative, array_agg(term) AS terms
        FROM reports JOIN report_symptoms USING (vaers_id)
        JOIN symptoms ON symptoms.id = symptom_id
        WHERE first_received_date >= '2025-07-01'
        GROUP BY vaers_id ORDER BY md5(vaers_id::text) LIMIT %(limit)s
        """,
        get_engine(),
        params={"limit": limit},
    )


def coded_term_recall(extractor: Extractor, reports: pd.DataFrame) -> dict[str, float]:
    mentioned = covered = ade_words = words = 0
    for text, terms in zip(reports["narrative"], reports["terms"], strict=True):
        ades = [e for e in extractor.extract(text) if e.label == "ADE"]
        for term in terms:
            matches = list(re.finditer(rf"\b{re.escape(term)}\b", text, re.IGNORECASE))
            if matches:
                mentioned += 1
                covered += any(
                    e.start < m.end() and m.start() < e.end for m in matches for e in ades
                )
        words += len(WORD.findall(text))
        ade_words += sum(len(WORD.findall(e.text)) for e in ades)
    return {
        "reports": len(reports),
        "coded_terms_quoted_in_text": mentioned,
        "recall": covered / mentioned,
        # Guards against winning on recall by labelling everything.
        "share_of_words_marked_ade": ade_words / words,
    }


def main() -> None:
    parts = split(load())
    narratives = load_coded_narratives()
    report: dict[str, object] = {
        "seed": SEED,
        "split": {
            name: {"articles": len({s.article for s in part}), "sentences": len(part)}
            for name, part in parts.items()
        },
    }

    dictionary = Dictionary(parts["train"])
    report["dictionary"] = {
        "ade_corpus_test": evaluate(dictionary, parts["test"]),
        "vaers_coded_terms": coded_term_recall(dictionary, narratives),
    }

    tokenizer = AutoTokenizer.from_pretrained(BIOBERT, revision=BIOBERT_REVISION)
    model = AutoModelForTokenClassification.from_pretrained(
        BIOBERT,
        revision=BIOBERT_REVISION,
        id2label=dict(enumerate(LABELS)),
        label2id={label: i for i, label in enumerate(LABELS)},
    )
    features = [encode(tokenizer, s) for s in parts["train"]]

    def validate(m) -> float:
        scores = evaluate(torch_extractor(m, tokenizer), parts["val"])
        return float(np.mean([scores[label]["exact_f1"]["value"] for label in ("ADE", "DRUG")]))

    model = fine_tune(
        model,
        features,
        DataCollatorForTokenClassification(
            AutoTokenizer.from_pretrained(BIOBERT, revision=BIOBERT_REVISION)
        ),
        validate,
        epochs=5,
        batch_size=16,
        lr=3e-5,
    )
    extractor = torch_extractor(model, tokenizer)
    report["biobert"] = {
        "ade_corpus_test": evaluate(extractor, parts["test"]),
        "vaers_coded_terms": coded_term_recall(extractor, narratives),
    }
    folder = ARTIFACTS / "ner" / "pytorch"
    model.half().save_pretrained(folder)
    AutoTokenizer.from_pretrained(BIOBERT, revision=BIOBERT_REVISION).save_pretrained(folder)
    save_report("ner", report)


if __name__ == "__main__":
    main()
