"""Database connection. SQL is written by hand; there is no ORM."""

import os

import psycopg
from psycopg.rows import DictRow, dict_row


def connect(url: str | None = None) -> psycopg.Connection[DictRow]:
    """Open a connection. Used as `with connect() as conn:` it commits, or rolls back on error."""
    url = url or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env to run locally.")
    return psycopg.connect(url, row_factory=dict_row)
