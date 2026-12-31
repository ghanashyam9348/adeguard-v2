"""Set up an empty cloud database: create the tables, then copy the prepared data into it.

Reports, embeddings, groups, signals and the model registry are copied. Accounts and the texts
people submitted never leave this machine.
"""

import logging

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy import Table

from adeguard.config import REPO, as_dsn, get_settings
from adeguard.db.models import Base

log = logging.getLogger(__name__)

PRIVATE = {
    "users",
    "refresh_tokens",
    "analyses",
    "batches",
    "batch_items",
    "audit_logs",
    "rate_limits",
}


def copy_table(source: psycopg.Connection, target: psycopg.Connection, table: Table) -> int:
    columns = sql.SQL(", ").join(sql.Identifier(c.name) for c in table.columns if not c.computed)
    name = sql.Identifier(table.name)
    read = sql.SQL("COPY {} ({}) TO STDOUT").format(name, columns)
    write = sql.SQL("COPY {} ({}) FROM STDIN").format(name, columns)
    with target.cursor() as into:
        with source.cursor().copy(read) as rows, into.copy(write) as sink:
            for block in rows:
                sink.write(block)
        copied = into.rowcount
        for column in table.columns:
            if column.identity:
                # Continue numbering after the copied rows.
                into.execute(
                    sql.SQL(
                        "SELECT setval(pg_get_serial_sequence({}, {}), max({})) FROM {}"
                    ).format(table.name, column.name, sql.Identifier(column.name), name)
                )
    return copied


def copy_data(source_url: str, target_url: str) -> dict[str, int]:
    """Copy everything in one transaction, so a failure leaves the target empty."""
    with (
        psycopg.connect(as_dsn(source_url)) as source,
        psycopg.connect(as_dsn(target_url)) as target,
    ):
        if target.execute("SELECT EXISTS (SELECT FROM reports)").fetchone() == (True,):
            raise SystemExit("The cloud database already has reports. Nothing was changed.")
        return {
            table.name: copy_table(source, target, table)
            for table in Base.metadata.sorted_tables
            if table.name not in PRIVATE
        }


def main() -> None:
    settings = get_settings()
    if not settings.cloud_database_url:
        raise SystemExit("Add CLOUD_DATABASE_URL to .env first.")
    config = Config(REPO / "backend" / "alembic.ini")
    config.attributes["database_url"] = settings.cloud_database_url
    command.upgrade(config, "head")
    for table, rows in copy_data(settings.database_url, settings.cloud_database_url).items():
        print(f"{table}: {rows:,}")


if __name__ == "__main__":
    main()
