"""Parse raw VAERS CSV files into tables that match the database schema."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

# VAERS exports use Windows-1252. Latin-1 also decodes, but turns dashes and quotes into
# invisible control characters.
ENCODING = "cp1252"

DATES = {
    "RECVDATE": "received_date",
    "VAX_DATE": "vaccinated_date",
    "ONSET_DATE": "onset_date",
}
INTEGERS = {"NUMDAYS": "onset_days", "HOSPDAYS": "hospital_days"}
TEXTS = {
    "STATE": "state",
    "SYMPTOM_TEXT": "narrative",
    "LAB_DATA": "lab_data",
    "OTHER_MEDS": "other_medications",
    "CUR_ILL": "current_illness",
    "HISTORY": "medical_history",
    "ALLERGIES": "allergies",
}


@dataclass(frozen=True)
class VaersTables:
    reports: pd.DataFrame
    vaccines: pd.DataFrame
    symptoms: pd.DataFrame


def _read(path: Path) -> pd.DataFrame:
    # Only blanks are missing. By default pandas also drops the literal text "None" and "N/A",
    # which reporters use to state that a patient has, for example, no allergies.
    frame = pd.read_csv(path, encoding=ENCODING, dtype=str, keep_default_na=False, na_values=[""])
    frame["vaers_id"] = frame.pop("VAERS_ID").astype(int)
    frame["revision"] = frame.pop("ORDER").astype(int)
    return frame


def _clean_text(column: pd.Series) -> pd.Series:
    stripped = column.str.strip()
    return stripped.where(stripped != "")


def _flag(column: pd.Series) -> pd.Series:
    """VAERS writes Y when an outcome was reported and leaves the field blank otherwise."""
    return column.eq("Y").fillna(False).astype(bool)


def parse_reports(raw: pd.DataFrame) -> pd.DataFrame:
    """Keep the latest revision of each report, but remember when it was first received."""
    out = raw[["vaers_id", "revision"]].copy()
    for source, target in DATES.items():
        out[target] = pd.to_datetime(raw[source], format="%m/%d/%Y").dt.date
    for source, target in INTEGERS.items():
        out[target] = pd.to_numeric(raw[source]).astype("Int64")
    for source, target in TEXTS.items():
        out[target] = _clean_text(raw[source])
    out["age_years"] = pd.to_numeric(raw["AGE_YRS"])
    out["sex"] = raw["SEX"].where(raw["SEX"].isin(["F", "M"]))
    out["recovered"] = raw["RECOVD"].where(raw["RECOVD"].isin(["Y", "N"]))
    out["died"] = _flag(raw["DIED"])
    out["life_threatening"] = _flag(raw["L_THREAT"])
    out["hospitalized"] = _flag(raw["HOSPITAL"])
    out["prolonged_hospitalization"] = _flag(raw["X_STAY"])
    out["disabled"] = _flag(raw["DISABLE"])
    out["birth_defect"] = _flag(raw["BIRTH_DEFECT"])
    # The form split ER_VISIT into two fields in 2017; old-form reports still use the original.
    out["er_visit"] = _flag(raw["ER_VISIT"]) | _flag(raw["ER_ED_VISIT"])
    out["office_visit"] = _flag(raw["OFC_VISIT"])
    out["first_received_date"] = out.groupby("vaers_id")["received_date"].transform("min")
    return out.sort_values("revision").drop_duplicates("vaers_id", keep="last")


def _latest_only(child: pd.DataFrame, reports: pd.DataFrame) -> pd.DataFrame:
    """Drop vaccine or symptom rows that belong to a superseded revision."""
    return child.merge(reports[["vaers_id", "revision"]], on=["vaers_id", "revision"])


def parse_vaccines(raw: pd.DataFrame, reports: pd.DataFrame) -> pd.DataFrame:
    rows = _latest_only(raw, reports)
    return pd.DataFrame(
        {
            "vaers_id": rows["vaers_id"],
            "line_no": rows.groupby("vaers_id").cumcount() + 1,
            "vax_type": rows["VAX_TYPE"].str.strip(),
            "manufacturer": rows["VAX_MANU"].str.strip(),
            "name": rows["VAX_NAME"].str.strip(),
            "lot": _clean_text(rows["VAX_LOT"]),
            "dose_series": _clean_text(rows["VAX_DOSE_SERIES"]),
            "route": _clean_text(rows["VAX_ROUTE"]),
            "site": _clean_text(rows["VAX_SITE"]),
        }
    )


def parse_symptoms(raw: pd.DataFrame, reports: pd.DataFrame) -> pd.DataFrame:
    """Unpivot SYMPTOM1..SYMPTOM5 into one row per report and term."""
    rows = _latest_only(raw, reports)
    terms = rows.melt("vaers_id", [f"SYMPTOM{i}" for i in range(1, 6)], value_name="term")
    terms["term"] = _clean_text(terms["term"])
    return terms.dropna(subset=["term"])[["vaers_id", "term"]].drop_duplicates()


def source_files(data_dir: Path, year: int) -> dict[str, Path]:
    return {kind: data_dir / f"{year}VAERS{kind}.csv" for kind in ("DATA", "VAX", "SYMPTOMS")}


def parse(data_dir: Path, year: int) -> VaersTables:
    files = source_files(data_dir, year)
    reports = parse_reports(_read(files["DATA"]))
    return VaersTables(
        reports=reports,
        vaccines=parse_vaccines(_read(files["VAX"]), reports),
        symptoms=parse_symptoms(_read(files["SYMPTOMS"]), reports),
    )
