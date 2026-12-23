"""Bring the database up to date: `python -m app.migrate`. Safe to run again at any time.

Runs each new file in migrations/ once, in name order, then copies the catalogue in.
"""

from pathlib import Path
from typing import Any

from psycopg import Connection, sql
from psycopg.rows import DictRow

from app.catalogue import Catalogue, get_catalogue
from app.db import connect

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
LOCK_ID = 20261222  # Any fixed number. It stops two deployments migrating at the same time.


def migrate(conn: Connection[DictRow]) -> list[str]:
    """Apply pending migrations and refresh the catalogue, all or nothing."""
    with conn.transaction():
        conn.execute("select pg_advisory_xact_lock(%s)", (LOCK_ID,))
        applied = apply_migrations(conn)
        copy_catalogue(conn, get_catalogue())
    return applied


def apply_migrations(conn: Connection[DictRow]) -> list[str]:
    conn.execute(
        "create table if not exists schema_migrations"
        " (name text primary key, applied_at timestamptz not null default now())"
    )
    done = {row["name"] for row in conn.execute("select name from schema_migrations")}
    pending = [path for path in sorted(MIGRATIONS_DIR.glob("*.sql")) if path.name not in done]
    for path in pending:
        conn.execute(path.read_bytes())
        conn.execute("insert into schema_migrations (name) values (%s)", (path.name,))
    return [path.name for path in pending]


def copy_catalogue(conn: Connection[DictRow], catalogue: Catalogue) -> None:
    upsert(conn, "restaurants", [r.model_dump() for r in catalogue.restaurants.values()])
    upsert(
        conn,
        "dishes",
        [{**d.model_dump(), "allergens": sorted(d.allergens)} for d in catalogue.dishes.values()],
    )


def upsert(conn: Connection[DictRow], table: str, rows: list[dict[str, Any]]) -> None:
    """Insert rows, or update them if the id already exists."""
    columns = list(rows[0])
    query = sql.SQL(
        "insert into {table} ({columns}) values ({values}) on conflict (id) do update set {updates}"
    ).format(
        table=sql.Identifier(table),
        columns=sql.SQL(", ").join(map(sql.Identifier, columns)),
        values=sql.SQL(", ").join(map(sql.Placeholder, columns)),
        updates=sql.SQL(", ").join(
            sql.SQL("{0} = excluded.{0}").format(sql.Identifier(column)) for column in columns
        ),
    )
    with conn.cursor() as cursor:
        cursor.executemany(query, rows)


if __name__ == "__main__":
    with connect() as connection:
        names = migrate(connection)
    print(f"Applied: {', '.join(names) or 'nothing new'}. Catalogue refreshed.")
