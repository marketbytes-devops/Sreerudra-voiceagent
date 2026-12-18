import json
import sqlite3

from fastapi import APIRouter, Depends, Query

from app.core.database import get_db
from app.core.tenancy import AuthContext, require_roles

router = APIRouter(tags=["audit"])


@router.get("/audit")
def list_audit_log(
    entity: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    ctx: AuthContext = Depends(require_roles("management", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    if entity:
        rows = conn.execute(
            "SELECT * FROM audit_log WHERE tenant_id = ? AND entity = ? ORDER BY at DESC LIMIT ?",
            (ctx.tenant_id, entity, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM audit_log WHERE tenant_id = ? ORDER BY at DESC LIMIT ?",
            (ctx.tenant_id, limit),
        ).fetchall()

    return {
        "items": [
            {
                "id": r["id"],
                "tenant_id": r["tenant_id"],
                "user_id": r["user_id"],
                "actor_name": r["actor_name"],
                "actor_role": r["actor_role"],
                "action": r["action"],
                "entity": r["entity"],
                "entity_id": r["entity_id"],
                "data": json.loads(r["data_json"] or "{}"),
                "ip": r["ip"],
                "at": r["at"],
            }
            for r in rows
        ]
    }
