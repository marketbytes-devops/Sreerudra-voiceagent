from pathlib import Path
import sqlite3

from app.core.database import SCHEMA_SQL, get_connection, init_db


def test_local_phase5_sqlite_backup_and_restore_row_counts(tmp_path):
    src_path = tmp_path / "source.db"
    bak_path = tmp_path / "backup.db"

    src_conn = get_connection(str(src_path))
    init_db(src_conn)
    src_conn.execute(
        "INSERT INTO audit_log (id, tenant_id, actor_name, actor_role, action, entity, entity_id) VALUES ('aud-bak-1', 'ten-sreerudra', 'System', 'management', 'Backup Check', 'system', 'bak')"
    )
    src_conn.commit()

    # Online SQLite backup -> second DB file -> verify exact row counts across key tables
    bak_conn = sqlite3.connect(str(bak_path))
    try:
        src_conn.backup(bak_conn)
    finally:
        bak_conn.close()

    restored = get_connection(str(bak_path))
    try:
        for tbl in ["tenants", "branches", "users", "leads", "appointments", "calls", "audit_log", "plans", "invoices"]:
            c1 = src_conn.execute(f"SELECT COUNT(*) AS c FROM {tbl}").fetchone()["c"]
            c2 = restored.execute(f"SELECT COUNT(*) AS c FROM {tbl}").fetchone()["c"]
            assert c1 == c2 and c1 >= 1, f"Row count mismatch on {tbl}: {c1} vs {c2}"
    finally:
        src_conn.close()
        restored.close()


def test_local_phase5_deploy_manifests_and_migrations_consistent():
    root = Path(__file__).resolve().parents[2]
    compose = (root / "docker-compose.prod.yml").read_text(encoding="utf-8")
    assert "01_schema.sql" in compose
    assert "02_pg_app_tables.sql" in compose
    assert "app.workers.runner" in compose

    nginx = (root / "deploy" / "nginx" / "sreerudra.conf").read_text(encoding="utf-8")
    assert "location /ws/" in nginx
    assert "Upgrade $http_upgrade" in nginx

    fe_docker = (root / "frontend" / "Dockerfile").read_text(encoding="utf-8")
    assert "mkdir -p /app/public" in fe_docker

    env_example = (root / "deploy" / ".env.prod.example").read_text(encoding="utf-8")
    for required_var in ["ELEVENLABS_AGENT_ID", "RAZORPAY_KEY_ID", "PAYPAL_WEBHOOK_ID", "SMTP_HOST", "S3_BUCKET"]:
        assert required_var in env_example
    assert len(SCHEMA_SQL) > 1000
