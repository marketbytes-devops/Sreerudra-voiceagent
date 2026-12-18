import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import psycopg
import pytest

from app.core.database import get_connection
from app.core.errors import ApiError
from app.core.pg_repository import (
    check_postgres_ready,
    hold_appointment_pg,
    list_leads_pg,
    pg_tenant_transaction,
)
from app.workers.scheduler import (
    CADENCE_DAYS,
    check_redis_ready,
    enqueue_job,
    is_quiet_hours,
    pop_job,
    run_cadence_sweep,
    run_hold_expiry_reaper,
    run_provider_health_sweep,
)


def _login(client, email: str, password: str = "Sreerudra@2026") -> str:
    res = client.post("/api/v1/auth/login", json={"email_or_phone": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa.status_code == 200, mfa.text
        return mfa.json()["access_token"]
    return data["access_token"]


def test_quiet_hours_and_cadence_worker(client, isolated_db):
    # 04:30 UTC == 10:00 IST (Daytime allowed); 16:30 UTC == 22:00 IST (Quiet hours blocked)
    assert is_quiet_hours("India", datetime(2026, 12, 10, 4, 30, tzinfo=timezone.utc)) is False
    assert is_quiet_hours("India", datetime(2026, 12, 10, 16, 30, tzinfo=timezone.utc)) is True
    # 04:00 UTC == 08:00 GST Dubai (Quiet hours < 9 AM)
    assert is_quiet_hours("UAE", datetime(2026, 12, 10, 4, 0, tzinfo=timezone.utc)) is True
    assert is_quiet_hours("UAE", datetime(2026, 12, 10, 6, 0, tzinfo=timezone.utc)) is False

    conn = get_connection(str(isolated_db))
    try:
        # Insert 3 new leads: normal, opted-out, and capped-at-2-calls
        for idx, (lid, opted_out) in enumerate([("lead-cad-1", 0), ("lead-cad-optout", 1), ("lead-cad-cap", 0)]):
            conn.execute(
                """
                INSERT INTO leads (id, tenant_id, branch_id, lead_no, name, phone, country, source, stage, owner_id, next_action, opted_out)
                VALUES (?, 'ten-sreerudra', 'br-alappuzha', ?, ?, ?, 'India', 'website', 'new', 'usr-fo-1', 'Call lead', ?)
                """,
                (lid, 2000 + idx, f"Test {idx}", f"+9198470000{idx}1", opted_out),
            )

        # Quiet hours -> call skipped
        quiet_res = run_cadence_sweep(conn, now_utc=datetime(2026, 12, 10, 16, 30, tzinfo=timezone.utc))
        assert "lead-cad-1" in quiet_res["skipped_quiet_hours"]
        assert "lead-cad-optout" in quiet_res["skipped_opt_out"]

        # Daytime -> dispatches Day 0 call for normal, skips capped & opted out
        day_res = run_cadence_sweep(
            conn,
            now_utc=datetime(2026, 12, 10, 5, 30, tzinfo=timezone.utc),
            calls_today_by_lead={"lead-cad-cap": 2},
        )
        assert any(d["lead_id"] == "lead-cad-1" and d["day"] == 0 for d in day_res["dispatched"])
        assert "lead-cad-cap" in day_res["skipped_daily_cap"]
        assert "lead-cad-optout" in day_res["skipped_opt_out"]

        # Simulate remaining cadence touches -> Day 30 completion marks lead Lost UNREACHABLE
        for i in range(1, len(CADENCE_DAYS)):
            conn.execute(
                "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title) VALUES (?, 'ten-sreerudra', 'lead-cad-1', 'call', 'Attempt')",
                (f"tl-sim-{i}",),
            )
        end_res = run_cadence_sweep(conn, now_utc=datetime(2026, 12, 10, 5, 30, tzinfo=timezone.utc))
        assert "lead-cad-1" in end_res["closed_unreachable"]
        row = conn.execute("SELECT stage, close_reason FROM leads WHERE id = 'lead-cad-1'").fetchone()
        assert row["stage"] == "lost" and row["close_reason"] == "UNREACHABLE"
    finally:
        conn.close()


def test_worker_endpoint_and_hold_reaper(client, isolated_db):
    mgmt = _login(client, "mgmt@sreerudra.in")
    mh = {"Authorization": f"Bearer {mgmt}"}

    # Seed expired hold
    past_iso = (datetime.now(timezone.utc) - timedelta(minutes=40)).isoformat()
    conn = get_connection(str(isolated_db))
    conn.execute(
        "INSERT INTO appointments (id, tenant_id, branch_id, doctor_id, lead_id, patient_name, date, time_label, mode, status, held_until) VALUES ('apt-exp-w', 'ten-sreerudra', 'br-alappuzha', 'doc-amritha', 'lead-1001', 'Expired Hold', '2026-12-22', '10:00', 'online', 'held', ?)",
        (past_iso,),
    )
    conn.commit()
    conn.close()

    sweep = client.post("/api/v1/workers/run-sweep", headers=mh, json={"enqueue_redis": False})
    assert sweep.status_code == 200
    assert "apt-exp-w" in sweep.json()["hold_reaper"]["released_ids"]
    assert sweep.json()["health"]["checked"] == 4

    status = client.get("/api/v1/workers/status", headers=mh)
    assert status.status_code == 200
    assert any(h["provider"] == "Redis Worker Queue" for h in status.json()["health_checks"])


def test_postgres_rls_and_concurrent_booking_race():
    if not check_postgres_ready():
        pytest.skip("PostgreSQL 16 (localhost:5432) is not running yet — start Docker Desktop and run setup_phase4_postgres.ps1")

    tenant_a = "a0000000-0000-0000-0000-000000000000"
    tenant_b = "b0000000-0000-0000-0000-000000000000"

    # Cross-tenant RLS check
    leads_a = list_leads_pg(tenant_a)
    leads_b = list_leads_pg(tenant_b)
    assert all(r["tenant_id"] == tenant_a for r in leads_a)
    assert all(r["tenant_id"] == tenant_b for r in leads_b)

    # Concurrent double-booking race via btree_gist exclusion constraint
    starts = datetime(2027, 2, 10, 10, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    ends = starts + timedelta(minutes=20)
    expires = datetime.now(timezone.utc) + timedelta(minutes=30)

    async def attempt():
        return await asyncio.to_thread(
            hold_appointment_pg,
            tenant_id=tenant_a,
            branch_id="a1000000-0000-0000-0000-000000000000",
            doctor_id="a5000000-0000-0000-0000-000000000000",
            lead_id="a4000000-0000-0000-0000-000000000000",
            kind="op",
            starts_at=starts,
            ends_at=ends,
            hold_expires_at=expires,
        )

    async def race():
        return await asyncio.gather(attempt(), attempt(), return_exceptions=True)

    results = asyncio.run(race())
    successes = [r for r in results if isinstance(r, dict)]
    conflicts = [r for r in results if isinstance(r, ApiError) and r.status_code == 409]
    assert len(successes) == 1
    assert len(conflicts) == 1


def test_redis_queue_roundtrip():
    if not check_redis_ready():
        pytest.skip("Redis 7 (localhost:6379) is not running yet — start Docker Desktop and run docker compose up -d redis")

    jid = enqueue_job("health", {"tenant_id": "ten-sreerudra"})
    popped = pop_job(timeout=2)
    assert popped is not None
    assert popped["id"] == jid
