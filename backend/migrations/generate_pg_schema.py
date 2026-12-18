"""Generate backend/migrations/pg_app_tables.sql from app.core.database.SCHEMA_SQL."""

import re
from pathlib import Path

from app.core.database import SCHEMA_SQL


def build_pg_app_tables_sql() -> str:
    pg_body = re.sub(r"PRAGMA[^\n]*;\n?", "", SCHEMA_SQL)
    pg_body = re.sub(r"CREATE TRIGGER IF NOT EXISTS audit_log_no_update[\s\S]*?END;\s*", "", pg_body)
    pg_body = re.sub(r"CREATE TRIGGER IF NOT EXISTS audit_log_no_delete[\s\S]*?END;\s*", "", pg_body)
    pg_body = re.sub(
        r"datetime\(\s*'now'\s*\)",
        "to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')",
        pg_body,
    )

    tenant_tables: list[str] = []
    for match in re.finditer(r"CREATE TABLE IF NOT EXISTS (\w+)\s*\(([\s\S]*?)\n\);", pg_body):
        tname, cols = match.group(1), match.group(2)
        if re.search(r"\btenant_id\b", cols):
            tenant_tables.append(tname)

    header = (
        "-- PostgreSQL 16 runtime application schema (lives in 'app' schema alongside public schema.sql)\n"
        "CREATE SCHEMA IF NOT EXISTS app;\n"
        "SET search_path TO app, public;\n\n"
    )
    footer = """
CREATE OR REPLACE FUNCTION app.prevent_audit_mutation() RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS audit_log_no_update ON app.audit_log;
CREATE TRIGGER audit_log_no_update
BEFORE UPDATE OR DELETE ON app.audit_log
FOR EACH ROW EXECUTE FUNCTION app.prevent_audit_mutation();
"""
    rls_lines = ["\n-- Tenant Row-Level Security (enforced whenever app.tenant_id session setting is active)"]
    for t in tenant_tables:
        rls_lines.append(f"ALTER TABLE app.{t} ENABLE ROW LEVEL SECURITY;")
        rls_lines.append(f"ALTER TABLE app.{t} FORCE ROW LEVEL SECURITY;")
        rls_lines.append(f"DROP POLICY IF EXISTS tenant_isolation_{t} ON app.{t};")
        rls_lines.append(
            f"CREATE POLICY tenant_isolation_{t} ON app.{t} "
            "USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) "
            "WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));"
        )

    return header + pg_body.strip() + "\n" + footer + "\n".join(rls_lines) + "\n"


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "pg_app_tables.sql"
    sql = build_pg_app_tables_sql()
    out.write_text(sql, encoding="utf-8")
    print(f"Generated {out} ({len(sql)} bytes)")
