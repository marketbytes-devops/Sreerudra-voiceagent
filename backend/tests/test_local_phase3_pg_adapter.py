from pathlib import Path

import pytest

from app.core.db_adapter import PgCompatConnection, _split_sql_statements, translate_sqlite_sql_to_pg
from app.core.pg_repository import check_postgres_ready


def test_local_phase3_sql_translator_preserves_literals_and_splits_plpgsql():
    q = "SELECT * FROM leads WHERE note = 'What time?' AND phone = ? AND updated_at < datetime('now')"
    pg_q = translate_sqlite_sql_to_pg(q)
    assert "'What time?'" in pg_q
    assert "AND phone = %s" in pg_q
    assert "CURRENT_TIMESTAMP AT TIME ZONE 'UTC'" in pg_q

    script = Path(__file__).resolve().parents[1] / "migrations" / "pg_app_tables.sql"
    sql_text = script.read_text(encoding="utf-8")
    stmts = _split_sql_statements(sql_text)
    assert any("CREATE SCHEMA IF NOT EXISTS app" in s for s in stmts)
    assert any("prevent_audit_mutation()" in s for s in stmts)
    assert sql_text.count("ENABLE ROW LEVEL SECURITY;") >= 38


def test_local_phase3_pg_adapter_live_rls_isolation():
    if not check_postgres_ready():
        pytest.skip("PostgreSQL 16 (localhost:5432) is not running or credentials differ; adapter unit checks passed")

    from app.core.config import settings
    from app.core.database import init_db

    conn = PgCompatConnection(settings.database_url)
    try:
        init_db(conn)
        conn.set_tenant_context("ten-sreerudra")
        rows = conn.execute("SELECT id, tenant_id FROM leads").fetchall()
        assert rows and all(r["tenant_id"] == "ten-sreerudra" for r in rows)
    finally:
        conn.close()
