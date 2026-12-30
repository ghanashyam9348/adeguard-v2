"""The fixture files are invented reports in the VAERS format, not real patient data."""

from pathlib import Path

import psycopg
import pytest

from adeguard.etl.load import load
from adeguard.etl.vaers import VaersTables, parse

DATA_COLUMNS = [
    *("VAERS_ID", "RECVDATE", "STATE", "AGE_YRS", "SEX", "SYMPTOM_TEXT", "DIED", "L_THREAT"),
    *("ER_VISIT", "HOSPITAL", "HOSPDAYS", "X_STAY", "DISABLE", "RECOVD", "VAX_DATE"),
    *("ONSET_DATE", "NUMDAYS", "LAB_DATA", "OTHER_MEDS", "CUR_ILL", "HISTORY"),
    *("BIRTH_DEFECT", "OFC_VISIT", "ER_ED_VISIT", "ALLERGIES", "ORDER"),
]


def data_row(**values: str) -> str:
    return ",".join(values.get(column, "") for column in DATA_COLUMNS)


def write(folder: Path, *reports: str, vaccines: list[str], symptoms: list[str]) -> Path:
    vax_header = (
        "VAERS_ID,VAX_TYPE,VAX_MANU,VAX_LOT,VAX_DOSE_SERIES,VAX_ROUTE,VAX_SITE,VAX_NAME,ORDER"
    )
    symptom_header = "VAERS_ID,SYMPTOM1,SYMPTOM2,SYMPTOM3,SYMPTOM4,SYMPTOM5,ORDER"
    for kind, lines in {
        "DATA": [",".join(DATA_COLUMNS), *reports],
        "VAX": [vax_header, *vaccines],
        "SYMPTOMS": [symptom_header, *symptoms],
    }.items():
        (folder / f"2025VAERS{kind}.csv").write_text("\n".join(lines), encoding="cp1252")
    return folder


FIRST = data_row(
    VAERS_ID="0000001", RECVDATE="01/05/2025", SYMPTOM_TEXT="Sore arm", AGE_YRS="40", ORDER="1"
)
FOLLOW_UP = data_row(
    VAERS_ID="0000001",
    RECVDATE="02/10/2025",
    SYMPTOM_TEXT="Sore arm – later admitted",
    HOSPITAL="Y",
    SEX="U",
    ALLERGIES="None",
    ORDER="2",
)
FIRST_VAX = "0000001,FLU3,ACME,,1,IM,LA,FLU (ACME),1"
FIRST_SYMPTOM = "0000001,Pain in extremity,,,,,1"


@pytest.fixture
def original(tmp_path: Path) -> VaersTables:
    return parse(write(tmp_path, FIRST, vaccines=[FIRST_VAX], symptoms=[FIRST_SYMPTOM]), 2025)


@pytest.fixture
def updated(tmp_path_factory: pytest.TempPathFactory) -> VaersTables:
    folder = write(
        tmp_path_factory.mktemp("updated"),
        FOLLOW_UP,
        FIRST,
        vaccines=[FIRST_VAX, *["0000001,FLU3,ACME,L9,2,IM,LA,FLU (ACME),2"] * 2],
        symptoms=[FIRST_SYMPTOM, "0000001,Pyrexia,Myocarditis,,,,2", "0000001,Pyrexia,,,,,2"],
    )
    return parse(folder, 2025)


def test_latest_revision_wins_and_first_receipt_is_kept(updated: VaersTables) -> None:
    (report,) = updated.reports.to_dict("records")
    assert report["revision"] == 2
    assert report["hospitalized"]
    assert str(report["first_received_date"]) == "2025-01-05"
    assert str(report["received_date"]) == "2025-02-10"


def test_children_come_only_from_the_latest_revision(updated: VaersTables) -> None:
    assert set(updated.symptoms["term"]) == {"Pyrexia", "Myocarditis"}
    assert len(updated.symptoms) == 2
    assert list(updated.vaccines["line_no"]) == [1, 2]
    assert set(updated.vaccines["dose_series"]) == {"2"}


def test_windows_1252_punctuation_survives(updated: VaersTables) -> None:
    assert "–" in updated.reports["narrative"].iloc[0]


def test_stated_none_is_not_treated_as_missing(original: VaersTables, updated: VaersTables) -> None:
    assert updated.reports["allergies"].iloc[0] == "None"
    assert original.reports["allergies"].isna().all()


def counts(conn: psycopg.Connection) -> tuple[int, ...]:
    row = conn.execute(
        "SELECT (SELECT count(*) FROM reports), (SELECT count(*) FROM report_vaccines),"
        " (SELECT count(*) FROM report_symptoms)"
    ).fetchone()
    assert row
    return row


def test_load_is_repeatable(conn: psycopg.Connection, updated: VaersTables) -> None:
    load(conn, updated, "test", {})
    load(conn, updated, "test", {})
    assert counts(conn) == (1, 2, 2)


def test_follow_up_replaces_report_and_children(
    conn: psycopg.Connection, original: VaersTables, updated: VaersTables
) -> None:
    load(conn, original, "test", {})
    assert conn.execute("SELECT is_serious FROM reports").fetchone() == (False,)
    load(conn, updated, "test", {})
    assert conn.execute("SELECT is_serious, sex FROM reports").fetchone() == (True, None)
    assert counts(conn) == (1, 2, 2)


def test_stale_file_does_not_overwrite_newer_data(
    conn: psycopg.Connection, original: VaersTables, updated: VaersTables
) -> None:
    load(conn, updated, "test", {})
    load(conn, original, "test", {})
    assert conn.execute("SELECT revision, hospitalized FROM reports").fetchone() == (2, True)
    assert counts(conn) == (1, 2, 2)
