"""PostgreSQL 16 repository adapter with per-transaction RLS tenant context."""

from contextlib import contextmanager
from datetime import datetime
from typing import Any, Generator
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from app.core.config import settings
from app.core.errors import ApiError


@contextmanager
def pg_tenant_transaction(
    tenant_id: str,
    *,
    role: str = "app_rw",
    dsn: str | None = None,
) -> Generator[psycopg.Connection[Any], None, None]:
    """Open a PostgreSQL transaction scoped to a single tenant via FORCE ROW LEVEL SECURITY."""
    target_dsn = dsn or settings.database_url
    with psycopg.connect(target_dsn, row_factory=dict_row) as conn:
        with conn.transaction():
            if role not in {"app_rw", "app_ingest"}:
                raise ValueError(f"Unsupported DB role: {role}")
            conn.execute(f"SET LOCAL ROLE {role}")
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            yield conn


@contextmanager
def pg_ingest_transaction(*, dsn: str | None = None) -> Generator[psycopg.Connection[Any], None, None]:
    """Open a pre-tenant PostgreSQL transaction as app_ingest (for webhook deduplication & routing)."""
    target_dsn = dsn or settings.database_url
    with psycopg.connect(target_dsn, row_factory=dict_row) as conn:
        with conn.transaction():
            conn.execute("SET LOCAL ROLE app_ingest")
            yield conn


def check_postgres_ready(dsn: str | None = None) -> bool:
    try:
        with psycopg.connect(dsn or settings.database_url, connect_timeout=3) as conn:
            conn.execute("SELECT 1").fetchone()
        return True
    except Exception:
        return False


def hold_appointment_pg(
    *,
    tenant_id: str,
    branch_id: str,
    doctor_id: str,
    lead_id: str,
    kind: str,
    starts_at: datetime,
    ends_at: datetime,
    hold_expires_at: datetime,
    seat: int = 1,
    booked_via: str = "staff",
    dsn: str | None = None,
) -> dict[str, Any]:
    """Insert a held slot in PostgreSQL; relies on btree_gist no_double_booking constraint."""
    try:
        with pg_tenant_transaction(tenant_id, dsn=dsn) as conn:
            row = conn.execute(
                """
                INSERT INTO appointments
                  (id, tenant_id, branch_id, doctor_id, lead_id, kind, starts_at, ends_at, seat, status, hold_expires_at, booked_via)
                VALUES
                  (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'held', %s, %s)
                RETURNING *
                """,
                (
                    str(uuid4()),
                    tenant_id,
                    branch_id,
                    doctor_id,
                    lead_id,
                    kind,
                    starts_at,
                    ends_at,
                    seat,
                    hold_expires_at,
                    booked_via,
                ),
            ).fetchone()
            return dict(row)
    except psycopg.errors.ExclusionViolation as exc:
        raise ApiError(
            409,
            "SLOT_TAKEN",
            "PostgreSQL exclusion constraint prevented double booking on this slot.",
        ) from exc


def list_leads_pg(tenant_id: str, *, dsn: str | None = None) -> list[dict[str, Any]]:
    with pg_tenant_transaction(tenant_id, dsn=dsn) as conn:
        rows = conn.execute("SELECT * FROM leads ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]


def write_audit_pg(
    *,
    tenant_id: str,
    action: str,
    entity: str,
    entity_id: str | None = None,
    user_id: str | None = None,
    data: dict[str, Any] | None = None,
    dsn: str | None = None,
) -> None:
    import json

    with pg_tenant_transaction(tenant_id, dsn=dsn) as conn:
        conn.execute(
            """
            INSERT INTO audit_log (tenant_id, user_id, action, entity, entity_id, data)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb)
            """,
            (tenant_id, user_id, action, entity, entity_id, json.dumps(data or {})),
        )
