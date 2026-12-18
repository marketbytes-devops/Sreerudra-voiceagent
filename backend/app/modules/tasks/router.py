import sqlite3

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.database import get_db
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, require_roles

router = APIRouter(tags=["tasks"])


class CompleteTaskRequest(BaseModel):
    outcome: str
    next_action: str
    next_due: str = "Tomorrow · 10:00 IST"


class SnoozeTaskRequest(BaseModel):
    due_at: str


@router.get("/tasks")
def list_tasks(
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        "SELECT * FROM tasks WHERE tenant_id = ? ORDER BY completed ASC, created_at DESC",
        (ctx.tenant_id,),
    ).fetchall()
    return {"items": [dict(r) | {"completed": bool(r["completed"])} for r in rows]}


@router.post("/tasks/{task_id}/complete")
def complete_task(
    task_id: str,
    body: CompleteTaskRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    if not body.outcome.strip() or not body.next_action.strip():
        raise ApiError(422, "TASK_OUTCOME_REQUIRED", "Completing a task requires outcome and next action.")
    task = conn.execute("SELECT * FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, ctx.tenant_id)).fetchone()
    if not task:
        raise ApiError(404, "TASK_NOT_FOUND", "Task not found.")
    conn.execute("UPDATE tasks SET completed = 1, outcome = ? WHERE id = ?", (body.outcome.strip(), task_id))
    conn.execute(
        "UPDATE leads SET next_action = ?, next_action_due = ? WHERE id = ? AND tenant_id = ?",
        (body.next_action.strip(), body.next_due.strip(), task["lead_id"], ctx.tenant_id),
    )
    updated = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return {"task": dict(updated) | {"completed": bool(updated["completed"])}}


@router.post("/tasks/{task_id}/snooze")
def snooze_task(
    task_id: str,
    body: SnoozeTaskRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    task = conn.execute("SELECT * FROM tasks WHERE id = ? AND tenant_id = ?", (task_id, ctx.tenant_id)).fetchone()
    if not task:
        raise ApiError(404, "TASK_NOT_FOUND", "Task not found.")
    conn.execute("UPDATE tasks SET due_at = ? WHERE id = ?", (body.due_at.strip(), task_id))
    updated = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return {"task": dict(updated) | {"completed": bool(updated["completed"])}}
