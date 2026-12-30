"""Safety signals: vaccine-symptom pairs reported together more often than expected.

Each pair gets a 2x2 table over reports:

                    symptom    no symptom
    vaccine            a           b
    other vaccines     c           d

- PRR = (a / (a + b)) / (c / (c + d)), with a chi-square test (Evans et al., 2001).
- ROR = ad / bc, also pooled over age bands (Mantel-Haenszel). Infants and older adults receive
  different vaccines, so a crude ratio can reflect age instead of the vaccine.
- IC = log2 of observed over expected, shrunk towards 0 so that small counts cannot look
  extreme. IC025 is the lower end of its 95% interval (Noren et al., 2013).

A signal means "worth a look". It is not evidence that a vaccine causes the symptom: VAERS has no
count of doses given, and reporting is voluntary.
"""

import re

import numpy as np
import pandas as pd
import psycopg

from adeguard.config import get_settings

MIN_REPORTS = 3
AGE_BANDS = (0, 2, 12, 18, 50, 65, 200)

# Coding terms about handling or administering the product, not about the patient's health.
PRODUCT_USE = re.compile(
    r"\bproducts?\b|dose|underdose|expired|vaccination error|no adverse event|off label|storage"
    r"|course of vaccination|interchange|syringe|device|needle|unevaluable|occupational exposure"
    r"|medication error|circumstance|wrong|inappropriate schedule|exposure (?:during|via)"
    r"|contraindicat",
    re.IGNORECASE,
)
INVESTIGATION = re.compile(
    r"\b(?:tests?|investigation|x-ray|scan|tomogram|imaging|biopsy|culture|normal|electrocardiogram"
    r"|echocardiogram|ultrasound|laboratory|count"
    r"|blood (?!blister|brain|disorder|in|loss)\w+|serology|angiogram|examination"
    r"|analysis|anion gap|(?:body temperature|weight)$)\b",
    re.IGNORECASE,
)
# The disease a vaccine prevents. Such pairs mostly describe vaccination failure.
TARGET_DISEASE = {
    "COVID19": r"covid|sars-cov-2|coronavirus",
    "FLU": r"influenza",
    "VARZOS": r"zoster|shingles|varicella|postherpetic",
    "VARCEL": r"varicella|zoster",
    "MMR": r"measles|mumps|rubella",
    "MMRV": r"measles|mumps|rubella|varicella",
    "RV": r"rotavirus",
    "RSV": r"respiratory syncytial",
    "RVX": r"respiratory syncytial",
    "HEP": r"hepatitis",
    "PNC": r"pneumococcal",
    "PPV": r"pneumococcal",
    "HPV": r"papilloma",
    "MEN": r"mening",
    "TYP": r"typhoid",
    "RAB": r"rabies",
    "DTAP": r"pertussis|tetanus|diphtheria",
    "TDAP": r"pertussis|tetanus|diphtheria",
}
FAILURE = re.compile(r"vaccination failure|drug ineffective|breakthrough", re.IGNORECASE)

COLUMNS = (
    "vax_type",
    "symptom_id",
    "category",
    "reports",
    "serious_reports",
    "expected",
    "prr",
    "prr_low",
    "prr_high",
    "ror",
    "ror_age_adjusted",
    "chi_square",
    "ic",
    "ic025",
    "is_signal",
)


def categorize(vax_type: str, term: str) -> str:
    # Longest prefix wins, so MMRV is not read as MMR.
    prefixes = [p for p in TARGET_DISEASE if vax_type.startswith(p)]
    if FAILURE.search(term) or (
        prefixes and re.search(TARGET_DISEASE[max(prefixes, key=len)], term, re.IGNORECASE)
    ):
        return "target_disease"
    if PRODUCT_USE.search(term):
        return "product_use"
    if INVESTIGATION.search(term):
        return "investigation"
    return "clinical"


def disproportionality(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray) -> pd.DataFrame:
    """Statistics for 2x2 tables given as (age band, pair) counts."""
    n = a + b + c + d
    with np.errstate(divide="ignore", invalid="ignore"):
        adjusted = np.nansum(a * d / n, axis=0) / np.nansum(b * c / n, axis=0)
        a, b, c, d = (x.sum(axis=0) for x in (a, b, c, d))
        n = a + b + c + d
        prr = (a / (a + b)) / (c / (c + d))
        spread = 1.96 * np.sqrt(1 / a - 1 / (a + b) + 1 / c - 1 / (c + d))
        prr_low, prr_high = prr * np.exp(-spread), prr * np.exp(spread)
        ror = a * d / (b * c)
        # Yates' correction
        excess = np.maximum(np.abs(a * d - b * c) - n / 2, 0)
        chi_square = n * excess**2 / ((a + b) * (c + d) * (a + c) * (b + d))
    expected = (a + b) * (a + c) / n
    ic = np.log2((a + 0.5) / (expected + 0.5))
    out = pd.DataFrame(
        {
            "reports": a.astype(int),
            "expected": expected,
            "prr": prr,
            "prr_low": prr_low,
            "prr_high": prr_high,
            "ror": ror,
            "ror_age_adjusted": adjusted,
            "chi_square": chi_square,
            "ic": ic,
            "ic025": ic - 3.3 * (a + 0.5) ** -0.5 - 2 * (a + 0.5) ** -1.5,
        }
    ).replace([np.inf, -np.inf], np.nan)
    # A missing ratio means the symptom was never reported with another vaccine.
    out["is_signal"] = (
        (out["reports"] >= MIN_REPORTS)
        & (out["ic025"] > 0)
        & (out["chi_square"] >= 4)
        & (out["prr"].isna() | (out["prr"] >= 2))
        & (out["ror_age_adjusted"].isna() | (out["ror_age_adjusted"] >= 2))
    )
    return out


def compute(reports: pd.DataFrame, exposures: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """One row per vaccine type and symptom seen together at least MIN_REPORTS times.

    reports: vaers_id, age_years, is_serious. exposures: vaers_id, vax_type.
    events: vaers_id, symptom_id, term. A report counts once however many doses it lists.
    """
    band = pd.cut(reports["age_years"].astype(float), AGE_BANDS, right=False, labels=False)
    # Unknown age is a band of its own, so those reports still count.
    strata = band.fillna(len(AGE_BANDS) - 1).astype(int).to_numpy()
    row_of = pd.Series(np.arange(len(reports)), index=reports["vaers_id"])

    exposures = exposures.drop_duplicates(["vaers_id", "vax_type"])
    events = events.drop_duplicates(["vaers_id", "symptom_id"])
    vaccine, vaccines = pd.factorize(exposures["vax_type"], sort=True)
    symptom, symptoms = pd.factorize(events["symptom_id"], sort=True)
    n_strata = len(AGE_BANDS)

    def totals(codes: np.ndarray, ids: pd.Series, size: int) -> np.ndarray:
        out = np.zeros((n_strata, size))
        np.add.at(out, (strata[row_of[ids].to_numpy()], codes), 1)
        return out

    with_vaccine = totals(vaccine, exposures["vaers_id"], len(vaccines))
    with_symptom = totals(symptom, events["vaers_id"], len(symptoms))
    in_stratum = np.bincount(strata, minlength=n_strata)[:, None].astype(float)

    pairs = exposures.assign(v=vaccine)[["vaers_id", "v"]].merge(
        events.assign(s=symptom)[["vaers_id", "s"]], on="vaers_id"
    )
    rows = row_of[pairs["vaers_id"]].to_numpy()
    both = np.zeros((n_strata, len(vaccines), len(symptoms)))
    np.add.at(both, (strata[rows], pairs["v"], pairs["s"]), 1)
    serious = np.zeros((len(vaccines), len(symptoms)), dtype=int)
    flags = reports["is_serious"].to_numpy()[rows].astype(int)
    np.add.at(serious, (pairs["v"], pairs["s"]), flags)

    v, s = np.nonzero(both.sum(axis=0) >= MIN_REPORTS)
    a = both[:, v, s]
    b = with_vaccine[:, v] - a
    c = with_symptom[:, s] - a
    out = disproportionality(a, b, c, in_stratum - a - b - c)
    out["vax_type"] = np.asarray(vaccines)[v]
    out["symptom_id"] = np.asarray(symptoms)[s]
    out["serious_reports"] = serious[v, s]
    term_of = events.drop_duplicates("symptom_id").set_index("symptom_id")["term"]
    out["category"] = [
        categorize(x, term_of[y]) for x, y in zip(out["vax_type"], out["symptom_id"], strict=True)
    ]
    return out[list(COLUMNS)]


def refresh(conn: psycopg.Connection) -> int:
    """Recompute the signals table from the current reports, in one transaction."""

    def query(sql: str, columns: list[str]) -> pd.DataFrame:
        return pd.DataFrame(conn.execute(sql).fetchall(), columns=columns)

    with conn.transaction():
        reports = query(
            "SELECT vaers_id, age_years, is_serious FROM reports",
            ["vaers_id", "age_years", "is_serious"],
        )
        exposures = query(
            "SELECT DISTINCT vaers_id, vax_type FROM report_vaccines"
            " JOIN vaccines ON vaccines.id = vaccine_id WHERE vax_type <> 'UNK'",
            ["vaers_id", "vax_type"],
        )
        events = query(
            "SELECT vaers_id, symptom_id, term FROM report_symptoms"
            " JOIN symptoms ON symptoms.id = symptom_id",
            ["vaers_id", "symptom_id", "term"],
        )
        signals = compute(reports, exposures, events)
        conn.execute("TRUNCATE signals")
        rows = signals.astype(object).where(signals.notna(), None)
        with (
            conn.cursor() as cur,
            cur.copy(f"COPY signals ({', '.join(COLUMNS)}) FROM STDIN") as copy,
        ):
            for row in rows.itertuples(index=False, name=None):
                copy.write_row(row)
    return len(signals)


def main() -> None:
    with psycopg.connect(get_settings().psycopg_dsn, autocommit=True) as conn:
        print(f"signals: {refresh(conn):,} pairs")


if __name__ == "__main__":
    main()
