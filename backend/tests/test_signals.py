import numpy as np
import pandas as pd
import pytest

from adeguard.signals import categorize, compute, disproportionality


def table(*cells: int) -> pd.Series:
    return disproportionality(*(np.array([[float(x)]]) for x in cells)).iloc[0]


def test_statistics_match_a_worked_example() -> None:
    row = table(43, 4632, 5, 15300)  # myocarditis and COVID-19 vaccines, checked in SQL
    assert row["prr"] == pytest.approx(28.1547, abs=1e-3)
    assert row["ror"] == pytest.approx(28.4067, abs=1e-3)
    assert row["chi_square"] == pytest.approx(113.92, abs=1e-2)
    assert row["prr_low"] < row["prr"] < row["prr_high"]
    assert row["is_signal"]


def test_small_counts_are_not_signals() -> None:
    assert table(3, 1000, 2, 9000)["prr"] > 10
    assert not table(3, 1000, 2, 9000)["is_signal"]


def test_symptom_seen_with_one_vaccine_only() -> None:
    row = table(30, 1000, 0, 9000)
    assert np.isnan(row["prr"]) and row["is_signal"]


def test_age_adjustment_removes_confounding() -> None:
    # Within each age band the vaccine makes no difference, but infants get it far more often
    # and have the symptom far more often.
    a, b = np.array([[90.0], [1.0]]), np.array([[810.0], [99.0]])
    c, d = np.array([[10.0], [90.0]]), np.array([[90.0], [8910.0]])
    row = disproportionality(a, b, c, d).iloc[0]
    assert row["ror"] > 8
    assert row["ror_age_adjusted"] == pytest.approx(1.0)
    assert not row["is_signal"]


def test_compute_counts_reports_not_doses() -> None:
    n = 40
    reports = pd.DataFrame({"vaers_id": range(n), "age_years": [30.0] * n, "is_serious": False})
    reports.loc[0, "is_serious"] = True
    reports.loc[1, "age_years"] = np.nan
    exposures = pd.DataFrame(
        [(i, "A") for i in range(10)] * 2 + [(i, "B") for i in range(10, n)],
        columns=["vaers_id", "vax_type"],
    )
    events = pd.DataFrame(
        [(i, 7, "Rash") for i in (0, 1, 2, 3, 20)], columns=["vaers_id", "symptom_id", "term"]
    )
    (row,) = compute(reports, exposures, events).to_dict("records")
    assert (row["vax_type"], row["reports"], row["serious_reports"]) == ("A", 4, 1)
    assert row["prr"] == pytest.approx((4 / 10) / (1 / 30))
    assert row["expected"] == pytest.approx(10 * 5 / 40)


@pytest.mark.parametrize(
    ("vaccine", "term", "category"),
    [
        ("VARZOS", "Herpes zoster", "target_disease"),
        ("MMR", "Herpes zoster", "clinical"),
        ("MMRV", "Varicella", "target_disease"),
        ("FLU3", "Vaccination failure", "target_disease"),
        ("FLU3", "Expired product administered", "product_use"),
        ("RV5", "Intussusception", "clinical"),
        ("COVID19", "Chest X-ray abnormal", "investigation"),
        ("COVID19", "Blood creatinine increased", "investigation"),
        ("COVID19", "Blood in stool", "clinical"),
        ("COVID19", "Body temperature", "investigation"),
        ("COVID19", "Body temperature increased", "clinical"),
        ("COVID19", "Weight decreased", "clinical"),
        ("COVID19", "Productive cough", "clinical"),
        ("COVID19", "Poor quality sleep", "clinical"),
        ("VARZOS", "Oral herpes", "clinical"),  # herpes simplex, a different virus
    ],
)
def test_categories(vaccine: str, term: str, category: str) -> None:
    assert categorize(vaccine, term) == category
