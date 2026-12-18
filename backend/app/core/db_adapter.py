"""Compatibility adapter allowing FastAPI repositories to run on both SQLite and PostgreSQL 16."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any, Iterable, Sequence

import psycopg
from psycopg.rows import dict_row

DATETIME_NOW_RE = re.compile(r"datetime\(\s*'now'\s*\)", re.IGNORECASE)
PRAGMA_RE = re.compile(r"^\s*PRAGMA\b", re.IGNORECASE)


def translate_sqlite_sql_to_pg(sql: str) -> str:
    """Translate SQLite SQL queries/placeholders into PostgreSQL 16 equivalents without mutating string literals."""
    normalized = DATETIME_NOW_RE.sub(
        "to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')",
        sql,
    )
    out: list[str] = []
    in_single = False
    in_double = False
    i = 0
    n = len(normalized)
    while i < n:
        ch = normalized[i]
        if ch == "'" and not in_double:
            out.append(ch)
            if in_single and i + 1 < n and normalized[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
        elif ch == "?" and not in_single and not in_double:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _split_sql_statements(script: str) -> list[str]:
    """Split a SQL script on ';' while respecting single quotes and PostgreSQL $$ blocks."""
    statements: list[str] = []
    buf: list[str] = []
    in_single = False
    in_dollar = False
    i = 0
    n = len(script)
    while i < n:
        if not in_single and script[i : i + 2] == "$$":
            in_dollar = not in_dollar
            buf.append("$$")
            i += 2
            continue
        ch = script[i]
        if ch == "'" and not in_dollar:
            buf.append(ch)
            if in_single and i + 1 < n and script[i + 1] == "'":
                buf.append("'")
                i += 2
                continue
            in_single = not in_single
        elif ch == ";" and not in_single and not in_dollar:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


class _NoOpCursor:
    rowcount = 0
    lastrowid = None

    def fetchone(self) -> None:
        return None

    def fetchall(self) -> list[Any]:
        return []


class PgCompatCursor:
    """Thin wrapper over psycopg.Cursor exposing sqlite3-compatible cursor ergonomics."""

    def __init__(self, cursor: psycopg.Cursor[dict[str, Any]]) -> None:
        self._cursor = cursor
        self.lastrowid = None

    @property
    def rowcount(self) -> int:
        return self._cursor.rowcount

    def fetchone(self) -> dict[str, Any] | None:
        return self._cursor.fetchone()

    def fetchall(self) -> list[dict[str, Any]]:
        return self._cursor.fetchall()

    def __iter__(self):
        return iter(self._cursor)


class PgCompatConnection:
    """PostgreSQL 16 connection wrapper exposing sqlite3.Connection-compatible methods + RLS tenant helper."""

    def __init__(self, dsn: str, *, schema: str = "app") -> None:
        self.is_postgres = True
        self.row_factory: Any = None
        self._schema = schema
        self._conn: psycopg.Connection[dict[str, Any]] = psycopg.connect(dsn, row_factory=dict_row)
        self._conn.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        self._conn.execute(f"SET search_path TO {schema}, public")
        self._conn.execute("SELECT set_config('app.tenant_id', '', false)")
        self._conn.commit()

    def set_tenant_context(self, tenant_id: str | None) -> None:
        """Bind PostgreSQL session RLS variable app.tenant_id for the current request/transaction."""
        value = tenant_id or ""
        self._conn.execute("SELECT set_config('app.tenant_id', %s, false)", (value,))

    def execute(self, sql: str, params: Sequence[Any] | Iterable[Any] = ()) -> PgCompatCursor | _NoOpCursor:
        if PRAGMA_RE.match(sql):
            return _NoOpCursor()
        pg_sql = translate_sqlite_sql_to_pg(sql)
        param_tuple = tuple(params) if params is not None else ()
        try:
            cur = self._conn.execute(pg_sql, param_tuple or None)
            return PgCompatCursor(cur)
        except psycopg.IntegrityError as exc:
            raise sqlite3.IntegrityError(str(exc)) from exc

    def executemany(self, sql: str, seq_of_params: Sequence[Sequence[Any]]) -> None:
        if PRAGMA_RE.match(sql):
            return
        pg_sql = translate_sqlite_sql_to_pg(sql)
        try:
            with self._conn.cursor() as cur:
                cur.executemany(pg_sql, seq_of_params)
        except psycopg.IntegrityError as exc:
            raise sqlite3.IntegrityError(str(exc)) from exc

    def executescript(self, script: str) -> None:
        for stmt in _split_sql_statements(script):
            if PRAGMA_RE.match(stmt):
                continue
            pg_stmt = translate_sqlite_sql_to_pg(stmt)
            try:
                self._conn.execute(pg_stmt)
            except psycopg.IntegrityError as exc:
                raise sqlite3.IntegrityError(str(exc)) from exc

    def run_sql_file(self, sql_path: Path) -> None:
        self.executescript(sql_path.read_text(encoding="utf-8"))

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        try:
            if not self._conn.closed:
                try:
                    self._conn.execute("SELECT set_config('app.tenant_id', '', false)")
                    self._conn.commit()
                except Exception:
                    pass
                self._conn.close()
        except Exception:
            pass

    def __enter__(self) -> "PgCompatConnection":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is not None:
            self.rollback()
        else:
            self.commit()
        self.close()
