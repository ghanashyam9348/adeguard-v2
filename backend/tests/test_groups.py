import pytest

from adeguard.groups import place


@pytest.mark.parametrize(
    ("symptoms", "area"),
    [
        ([("Dizziness", 0.38), ("Syncope", 0.28)], "Fainting and dizziness"),
        ([("Injection site rash", 0.44), ("Rash", 0.1)], "Injection site and arm"),
        ([("Herpes zoster", 0.97), ("Pain", 0.2)], "Illness despite vaccination"),
        ([("Influenza like illness", 0.6)], "Fever, aches and feeling unwell"),
        ([("No adverse event", 0.9), ("Product storage error", 0.45)], "Storage and expiry"),
        ([("No adverse event", 0.9)], "Needs a closer look"),
        ([], "Needs a closer look"),
    ],
)
def test_areas(symptoms: list[tuple[str, float]], area: str) -> None:
    assert place(symptoms, 0.02)[1] == area


def test_error_codes_do_not_hide_harm() -> None:
    symptoms = [("Extra dose administered", 0.5), ("Death", 0.39)]
    assert place(symptoms, 0.02)[0] == "handling"
    assert place(symptoms, 0.39)[0] == "mixed"
