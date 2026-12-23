"""Database fixtures. Tests create their own database and never read DATABASE_URL."""

import os
import threading
import time
import uuid

import psycopg
import pytest
import uvicorn
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from app.db import connect
from app.main import app
from app.migrate import migrate

SERVER_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://twiggy:twiggy@localhost:5432/twiggy")


@pytest.fixture(scope="session")
def database_url():
    """A migrated, throwaway database that is dropped when the tests finish."""
    name = f"twiggy_test_{uuid.uuid4().hex[:12]}"
    try:
        server = psycopg.connect(SERVER_URL, autocommit=True, connect_timeout=5)
    except psycopg.OperationalError as error:
        pytest.fail(f"Tests need Postgres. Run `docker compose up -d` first.\n{error}")

    with server:
        server.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
        try:
            url = make_conninfo(SERVER_URL, dbname=name)
            with connect(url) as conn:
                migrate(conn)
            yield url
        finally:
            server.execute(sql.SQL("drop database {} with (force)").format(sql.Identifier(name)))


@pytest.fixture
def conn(database_url):
    """A connection whose changes are undone after each test."""
    connection = connect(database_url)
    yield connection
    connection.rollback()
    connection.close()


@pytest.fixture
def client(database_url, monkeypatch):
    """A client for the real app. The app commits, so its users are deleted afterwards."""
    monkeypatch.setenv("DATABASE_URL", database_url)
    yield TestClient(app)
    with connect(database_url) as conn:
        conn.execute("delete from users")


@pytest.fixture(scope="session")
def server(database_url):
    """The real app on a real port, because MCP clients need HTTP. Yields its base URL."""
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning")
    running = uvicorn.Server(config)
    thread = threading.Thread(target=running.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not running.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            pytest.fail("The app did not start")
        time.sleep(0.02)
    yield f"http://127.0.0.1:{running.servers[0].sockets[0].getsockname()[1]}"
    running.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def anyio_backend():
    return "asyncio"
