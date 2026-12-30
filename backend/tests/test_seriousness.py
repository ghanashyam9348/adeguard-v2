import numpy as np
import pytest

from adeguard.ml.seriousness import MAX_SEGMENTS, SeriousnessClassifier, segments


class WordTokenizer:
    """One token per word: 2 for 'hospital', 3 for 'mild', 1 otherwise."""

    class Encoding:
        def __init__(self, ids: list[int]) -> None:
            self.ids = ids

    def enable_truncation(self, _: int) -> None: ...
    def no_padding(self) -> None: ...

    def encode_batch(self, texts: list[str]) -> list["WordTokenizer.Encoding"]:
        ids = {"hospital": 2, "mild": 3}
        return [self.Encoding([ids.get(w.strip(".").lower(), 1) for w in t.split()]) for t in texts]


@pytest.fixture
def classifier() -> SeriousnessClassifier:
    def predict(ids: np.ndarray, mask: np.ndarray) -> np.ndarray:
        assert ((ids != 0) == (mask == 1)).all()
        serious = 3.0 * (ids == 2).sum(axis=1) - 1.0 * (ids == 3).sum(axis=1)
        return np.stack([np.zeros(len(ids)), serious], axis=1)

    return SeriousnessClassifier(WordTokenizer(), predict)


def test_scores_keep_input_order(classifier: SeriousnessClassifier) -> None:
    texts = ["Sore arm and more words here", "Hospital", "Mild"] * 7
    scores = classifier.score(texts, batch_size=4)
    assert (scores[1::3] > scores[0::3]).all() and (scores[0::3] > scores[2::3]).all()


def test_evidence_has_the_right_sign_and_quotes_the_text(classifier: SeriousnessClassifier) -> None:
    text = "Sore arm. Went to hospital. Mild rash."
    neutral, against, favour = (classifier.explain(text)[i] for i in (0, 2, 1))
    assert neutral.effect == pytest.approx(0)
    assert favour.effect > 0 > against.effect
    assert favour.text == "Went to hospital." == text[favour.start : favour.end]


def test_segments_cover_everything_and_are_bounded() -> None:
    text = "A thing happened. " * 200
    spans = segments(text)
    assert len(spans) <= MAX_SEGMENTS
    assert "".join(text[a:b] for a, b in spans).count("A thing") == 200


def test_single_sentence_has_no_evidence(classifier: SeriousnessClassifier) -> None:
    assert classifier.explain("Went to hospital") == []
    assert classifier.explain("") == []
