import numpy as np
import pytest
from tokenizers import Tokenizer, models, normalizers, pre_tokenizers, processors

from adeguard.ml.ner import LABELS, EntityExtractor

VOCAB = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "severe", "head", "##ache", "after", "aspirin", "x"]
# The fake model labels each token by its identity.
TOKEN_LABELS = {"severe": "B-ADE", "head": "I-ADE", "aspirin": "B-DRUG", "##ache": "B-DRUG"}


@pytest.fixture
def extractor() -> EntityExtractor:
    ids = {token: i for i, token in enumerate(VOCAB)}
    tokenizer = Tokenizer(models.WordPiece(ids, unk_token="[UNK]"))
    tokenizer.normalizer = normalizers.Lowercase()
    tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
    tokenizer.post_processor = processors.TemplateProcessing(
        single="[CLS] $A [SEP]",
        pair="[CLS] $A [SEP] $B [SEP]",
        special_tokens=[("[CLS]", 2), ("[SEP]", 3)],
    )
    table = np.zeros((len(VOCAB), len(LABELS)))
    for token, i in ids.items():
        table[i, LABELS.index(TOKEN_LABELS.get(token, "O"))] = 10
    return EntityExtractor(tokenizer, lambda token_ids, mask: table[token_ids])


def test_entities_are_exact_quotes_of_the_text(extractor: EntityExtractor) -> None:
    text = "Severe  headache after aspirin."
    found = [(e.label, e.text) for e in extractor.extract(text)]
    # Continuation tokens do not vote, and spacing and case come from the original text.
    assert found == [("ADE", "Severe  headache"), ("DRUG", "aspirin")]
    assert all(text[e.start : e.end] == e.text for e in extractor.extract(text))


def test_entities_beyond_the_first_window_are_found_once(extractor: EntityExtractor) -> None:
    text = "x " * 1500 + "severe headache " + "x " * 700 + "aspirin"
    found = [(e.text, e.start) for e in extractor.extract(text)]
    assert found == [("severe headache", 3000), ("aspirin", len(text) - 7)]


@pytest.mark.parametrize("offset", range(180, 260, 7))
def test_entity_on_a_window_edge_is_not_split(extractor: EntityExtractor, offset: int) -> None:
    text = "x " * offset + "severe headache" + " x" * 200
    assert [e.text for e in extractor.extract(text)] == ["severe headache"]


def test_blank_text(extractor: EntityExtractor) -> None:
    assert extractor.extract("  \n") == []
