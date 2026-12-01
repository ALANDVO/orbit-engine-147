"""Tests for database initialization and schema management (issue #40617)."""

import asyncio

import pytest

from app import database
from app.database import (
    CREATE_POSTGREST_SCHEMA_SQL,
    POSTGREST_SCHEMA,
    _ensure_postgrest_schema,
    close_db,
    get_pool,
    init_db,
)


class _FakeConnection:
    """Records SQL executed against it without a live Postgres server."""

    def __init__(self):
        self.executed = []

    async def execute(self, sql, *args, **kwargs):
        self.executed.append(sql)


class _FakeAcquire:
    def __init__(self, conn):
        self._conn = conn

    async def __aenter__(self):
        return self._conn

    async def __aexit__(self, *exc):
        return False


class _FakePool:
    def __init__(self, conn):
        self._conn = conn

    def acquire(self):
        return _FakeAcquire(self._conn)

    async def close(self):
        self._conn = None


class TestEnsurePostgrestSchema:
    """The schema-ensure step must actually run on the given connection."""

    def test_creates_schema_on_connection(self):
        conn = _FakeConnection()
        asyncio.run(_ensure_postgrest_schema(conn))
        assert conn.executed == [CREATE_POSTGREST_SCHEMA_SQL]

    def test_sql_is_idempotent_and_targets_placeholder_schema(self):
        # Must be IF NOT EXISTS so re-running init on an existing DB is safe.
        assert CREATE_POSTGREST_SCHEMA_SQL.startswith("CREATE SCHEMA IF NOT EXISTS ")
        assert POSTGREST_SCHEMA in CREATE_POSTGREST_SCHEMA_SQL
        assert POSTGREST_SCHEMA == "pg_pgrst_no_exposed_schemas"


class TestInitDbWiresSchema:
    """init_db must invoke the schema-ensure step through the pool."""

    def test_init_db_runs_schema_ensure(self, monkeypatch):
        conn = _FakeConnection()
        fake_pool = _FakePool(conn)

        async def fake_create_pool(*args, **kwargs):
            return fake_pool

        monkeypatch.setattr(database.asyncpg, "create_pool", fake_create_pool)
        monkeypatch.setattr(database, "_pool", None)

        asyncio.run(init_db())
        try:
            assert get_pool() is fake_pool
            assert conn.executed == [CREATE_POSTGREST_SCHEMA_SQL]
        finally:
            asyncio.run(close_db())

    def test_init_db_is_noop_when_pool_exists(self, monkeypatch):
        sentinel = object()
        monkeypatch.setattr(database, "_pool", sentinel)

        async def fail_create_pool(*args, **kwargs):
            raise AssertionError("create_pool must not be called when pool exists")

        monkeypatch.setattr(database.asyncpg, "create_pool", fail_create_pool)

        # Should return immediately without touching the pool.
        asyncio.run(init_db())
        assert get_pool() is sentinel
