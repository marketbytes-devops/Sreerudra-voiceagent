from datetime import datetime, timezone
import json
import sqlite3
from typing import Any
from uuid import uuid4


def write_audit(
    conn: sqlite3.Connection,
    *,
    tenant_id: str,
    user_id: str | None,
    actor_name: str,
    actor_role: str,
    action: str,
    entity: str,
    entity_id: str,
    data: dict[str, Any] | None = None,
    ip: str | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    audit_id = f"aud-{int(now.timestamp() * 1000)}-{uuid4().hex[:6]}"
    conn.execute(
        """
        INSERT INTO audit_log (id, tenant_id, user_id, actor_name, actor_role, action, entity, entity_id, data_json, ip, at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            audit_id,
            tenant_id,
            user_id,
            actor_name,
            actor_role,
            action,
            entity,
            entity_id,
            json.dumps(data or {}),
            ip,
            now.isoformat(),
        ),
    )
    return audit_id
