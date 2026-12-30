"""Load a year of VAERS files into Postgres.

The load is one transaction and is safe to repeat: rows are staged with COPY, then merged.
Files older than what is stored never overwrite a newer revision.
"""

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd
import psycopg
from psycopg import sql

from adeguard.config import get_settings
from adeguard.etl.vaers import VaersTables, parse, source_files

STAGING = """
CREATE TEMP TABLE stage_reports ON COMMIT DROP AS
    SELECT {report_columns} FROM reports WITH NO DATA;
CREATE TEMP TABLE stage_vaccines (
    vaers_id int, line_no int, vax_type text, manufacturer text, name text,
    lot text, dose_series text, route text, site text
) ON COMMIT DROP;
CREATE TEMP TABLE stage_symptoms (vaers_id int, term text) ON COMMIT DROP;
"""

MERGE_REPORTS = """
INSERT INTO reports AS current ({columns}) SELECT {columns} FROM stage_reports
ON CONFLICT (vaers_id) DO UPDATE SET
    {assignments},
    first_received_date = least(current.first_received_date, excluded.first_received_date)
WHERE excluded.revision >= current.revision
"""

# Children are replaced only for reports whose stored revision is the one just staged.
MERGE_CHILDREN = """
CREATE TEMP TABLE refreshed ON COMMIT DROP AS
    SELECT vaers_id FROM reports JOIN stage_reports USING (vaers_id, revision);
DELETE FROM report_vaccines WHERE vaers_id IN (SELECT vaers_id FROM refreshed);
DELETE FROM report_symptoms WHERE vaers_id IN (SELECT vaers_id FROM refreshed);

INSERT INTO vaccines (vax_type, manufacturer, name)
    SELECT DISTINCT vax_type, manufacturer, name FROM stage_vaccines
    ON CONFLICT DO NOTHING;
INSERT INTO symptoms (term) SELECT DISTINCT term FROM stage_symptoms ON CONFLICT DO NOTHING;

INSERT INTO report_vaccines (vaers_id, line_no, vaccine_id, lot, dose_series, route, site)
    SELECT s.vaers_id, s.line_no, v.id, s.lot, s.dose_series, s.route, s.site
    FROM stage_vaccines s
    JOIN refreshed USING (vaers_id)
    JOIN vaccines v USING (vax_type, manufacturer, name);
INSERT INTO report_symptoms (vaers_id, symptom_id)
    SELECT s.vaers_id, t.id
    FROM stage_symptoms s
    JOIN refreshed USING (vaers_id)
    JOIN symptoms t USING (term);
"""


def _columns(names: list[str]) -> sql.Composed:
    return sql.SQL(", ").join(map(sql.Identifier, names))


def _copy(cur: psycopg.Cursor, table: str, frame: pd.DataFrame) -> None:
    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(table), _columns(list(frame.columns))
    )
    rows = frame.astype(object).where(frame.notna(), None)
    with cur.copy(statement) as copy:
        for row in rows.itertuples(index=False, name=None):
            copy.write_row(row)


def load(
    conn: psycopg.Connection, tables: VaersTables, source: str, checksums: dict[str, str]
) -> dict[str, int]:
    columns = list(tables.reports.columns)
    updatable = [c for c in columns if c not in ("vaers_id", "first_received_date")]
    assignments = sql.SQL(", ").join(
        sql.SQL("{0} = excluded.{0}").format(sql.Identifier(c)) for c in updatable
    )
    counts = {
        "reports": len(tables.reports),
        "report_vaccines": len(tables.vaccines),
        "report_symptoms": len(tables.symptoms),
    }
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(sql.SQL(STAGING).format(report_columns=_columns(columns)))
        _copy(cur, "stage_reports", tables.reports)
        _copy(cur, "stage_vaccines", tables.vaccines)
        _copy(cur, "stage_symptoms", tables.symptoms)
        cur.execute(
            sql.SQL(MERGE_REPORTS).format(columns=_columns(columns), assignments=assignments)
        )
        cur.execute(MERGE_CHILDREN)
        cur.execute(
            "INSERT INTO ingestion_runs (source, checksums, row_counts) VALUES (%s, %s, %s)",
            (source, json.dumps(checksums), json.dumps(counts)),
        )
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_dir", type=Path, help="folder with the <year>VAERS*.csv files")
    parser.add_argument("--year", type=int, default=2025)
    args = parser.parse_args()

    checksums = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in source_files(args.data_dir, args.year).values()
    }
    tables = parse(args.data_dir, args.year)
    dsn = get_settings().psycopg_dsn
    with psycopg.connect(dsn, autocommit=True) as conn:
        counts = load(conn, tables, f"VAERS {args.year}", checksums)
        conn.execute("ANALYZE")
    print(", ".join(f"{name}: {count:,}" for name, count in counts.items()))


if __name__ == "__main__":
    main()
