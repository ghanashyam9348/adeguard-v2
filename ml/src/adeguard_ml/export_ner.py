"""Export the trained NER model to 8-bit ONNX for CPU serving, and re-score it."""

import shutil
import time

import torch
from adeguard.ml.ner import EntityExtractor
from adeguard.ml.onnx import load_classifier
from tokenizers import Tokenizer
from transformers import AutoModelForTokenClassification

from adeguard_ml.ade_corpus import load, split
from adeguard_ml.common import ARTIFACTS, save_report
from adeguard_ml.ner import coded_term_recall, evaluate, load_coded_narratives
from adeguard_ml.onnx_export import export

SOURCE = ARTIFACTS / "ner" / "pytorch"
TARGET = ARTIFACTS / "ner"


def main() -> None:
    target = TARGET / "model.onnx"
    model = AutoModelForTokenClassification.from_pretrained(SOURCE, dtype=torch.float32)
    export(model, target)
    shutil.copy(SOURCE / "tokenizer.json", TARGET / "tokenizer.json")

    tokenizer = Tokenizer.from_file(str(TARGET / "tokenizer.json"))
    extractor = EntityExtractor(tokenizer, load_classifier(target))
    narratives = load_coded_narratives()
    started = time.perf_counter()
    coded = coded_term_recall(extractor, narratives)
    elapsed = time.perf_counter() - started
    save_report(
        "ner_int8",
        {
            "size_mb": target.stat().st_size / 1e6,
            "cpu_ms_per_report": 1000 * elapsed / len(narratives),
            "ade_corpus_test": evaluate(extractor, split(load())["test"]),
            "vaers_coded_terms": coded,
        },
    )


if __name__ == "__main__":
    main()
