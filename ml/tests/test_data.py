from adeguard.ml.ner import LABELS

from adeguard_ml.ade_corpus import Sentence, drop_overlaps, sentence_start, split
from adeguard_ml.ner import Dictionary, bio_labels
from adeguard_ml.seriousness import OUTCOME_WORDS


def test_sentence_start_uses_all_mentions_to_resolve_repeats() -> None:
    text = "Rash after aspirin; rash cleared, then rash."
    # The document places this sentence at 100, and annotates the last "rash".
    mentions = {("ADE", "rash", 139, 143), ("DRUG", "aspirin", 111, 118)}
    assert sentence_start(text, mentions) == 100


def test_longer_span_wins_an_overlap() -> None:
    spans = {("DRUG", 0, 7), ("ADE", 0, 20), ("DRUG", 30, 35)}
    assert drop_overlaps(spans) == (("ADE", 0, 20), ("DRUG", 30, 35))


def test_adjacent_entities_stay_separate() -> None:
    sentence = Sentence("1", "aspirin rash", (("DRUG", 0, 7), ("ADE", 8, 12)))
    words, labels = bio_labels(sentence)
    assert words == ["aspirin", "rash"]
    assert [LABELS[i] for i in labels] == ["B-DRUG", "B-ADE"]


def test_dictionary_prefers_longer_phrases_and_whole_words() -> None:
    train = [
        Sentence("1", "chest pain", (("ADE", 0, 10),)),
        Sentence("1", "pain", (("ADE", 0, 4),)),
        Sentence("1", "aspirin", (("DRUG", 0, 7),)),
    ]
    found = Dictionary(train).extract("Chest pain and painful arm after aspirin")
    assert [(e.label, e.text) for e in found] == [("ADE", "Chest pain"), ("DRUG", "aspirin")]


def test_no_article_spans_two_splits() -> None:
    sentences = [Sentence(str(i % 50), f"text {i}", ()) for i in range(200)]
    articles = [{s.article for s in part} for part in split(sentences).values()]
    assert sum(map(len, articles)) == len(set.union(*articles)) == 50


def test_mask_removes_restated_outcomes_only() -> None:
    text = "Non-serious; admitted to hospital with chest pain. Seriousness criteria: death"
    masked = OUTCOME_WORDS.sub("", text)
    assert "chest pain" in masked
    for word in ("serious", "admitted", "hospital", "criteria", "death"):
        assert word not in masked.lower()
