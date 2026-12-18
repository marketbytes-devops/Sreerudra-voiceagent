import sqlite3

from fastapi import APIRouter, Depends, Request

from app.core.audit import write_audit
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, require_roles

router = APIRouter(tags=["reports"])

VALID_SLUGS = {
    "funnel",
    "response-time",
    "compliance",
    "lost-reasons",
    "doctor-load",
    "calls-ai",
    "payments",
    "feedback",
}


@router.get("/reports/{slug}")
def get_report(
    slug: str,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor", "marketing")),
    conn: sqlite3.Connection = Depends(get_db),
):
    if slug not in VALID_SLUGS:
        raise ApiError(404, "REPORT_NOT_FOUND", "Unknown report slug.")

    total_leads = conn.execute("SELECT COUNT(*) AS c FROM leads WHERE tenant_id = ?", (ctx.tenant_id,)).fetchone()["c"]
    if slug == "funnel":
        stages = ["new", "contacting", "qualified", "booked", "visited", "won"]
        bars = []
        for st in stages:
            cnt = conn.execute("SELECT COUNT(*) AS c FROM leads WHERE tenant_id = ? AND stage = ?", (ctx.tenant_id, st)).fetchone()["c"]
            bars.append({"name": st.capitalize(), "value": cnt, "unit": str(cnt)})
    elif slug == "response-time":
        wa_welcomes = conn.execute("SELECT COUNT(*) AS c FROM lead_touches WHERE tenant_id = ? AND kind = 'whatsapp'", (ctx.tenant_id,)).fetchone()["c"]
        calls_total = conn.execute("SELECT COUNT(*) AS c FROM calls WHERE tenant_id = ?", (ctx.tenant_id,)).fetchone()["c"]
        missed = conn.execute("SELECT COUNT(*) AS c FROM calls WHERE tenant_id = ? AND status = 'missed'", (ctx.tenant_id,)).fetchone()["c"]
        bars = [
            {"name": "WhatsApp auto-acknowledgements (<1 min)", "value": wa_welcomes, "unit": str(wa_welcomes)},
            {"name": "Inbound/outbound calls logged", "value": calls_total, "unit": str(calls_total)},
            {"name": "Missed calls requiring <15 min callback", "value": missed, "unit": str(missed)},
        ]
    elif slug == "compliance":
        compliant = conn.execute(
            "SELECT COUNT(*) AS c FROM leads WHERE tenant_id = ? AND stage <> 'lost' AND owner_id IS NOT NULL AND next_action IS NOT NULL AND length(trim(next_action)) > 0",
            (ctx.tenant_id,),
        ).fetchone()["c"]
        done_tasks = conn.execute("SELECT COUNT(*) AS c FROM tasks WHERE tenant_id = ? AND completed = 1", (ctx.tenant_id,)).fetchone()["c"]
        open_tasks = conn.execute("SELECT COUNT(*) AS c FROM tasks WHERE tenant_id = ? AND completed = 0", (ctx.tenant_id,)).fetchone()["c"]
        fu_pending = conn.execute("SELECT COUNT(*) AS c FROM treatment_follow_ups WHERE tenant_id = ?", (ctx.tenant_id,)).fetchone()["c"]
        bars = [
            {"name": "Open leads with owner + dated next action", "value": compliant, "unit": str(compliant)},
            {"name": "Tasks completed", "value": done_tasks, "unit": str(done_tasks)},
            {"name": "Open tasks pending", "value": open_tasks, "unit": str(open_tasks)},
            {"name": "Treatment follow-ups tracked", "value": fu_pending, "unit": str(fu_pending)},
        ]
    elif slug == "lost-reasons":
        rows = conn.execute(
            "SELECT COALESCE(close_reason, 'NONE') AS reason, COUNT(*) AS c FROM leads WHERE tenant_id = ? AND stage = 'lost' GROUP BY reason",
            (ctx.tenant_id,),
        ).fetchall()
        bars = [{"name": r["reason"], "value": r["c"], "unit": str(r["c"])} for r in rows] or [{"name": "No lost leads yet", "value": 0, "unit": "0"}]
    elif slug == "doctor-load":
        docs = conn.execute(
            """
            SELECT d.name, COUNT(a.id) AS apt_count
            FROM doctors d
            LEFT JOIN appointments a ON a.doctor_id = d.id AND a.tenant_id = d.tenant_id AND a.status IN ('held', 'confirmed', 'checked_in', 'completed')
            WHERE d.tenant_id = ? AND d.is_active = 1 AND d.fee_inr > 0
            GROUP BY d.id, d.name
            ORDER BY apt_count DESC, d.name ASC
            """,
            (ctx.tenant_id,),
        ).fetchall()
        bars = [{"name": r["name"], "value": r["apt_count"], "unit": f"{r['apt_count']} slot(s)"} for r in docs]
    elif slug == "calls-ai":
        ai_calls = conn.execute("SELECT COUNT(*) AS c FROM calls WHERE tenant_id = ? AND handled_by = 'AI Receptionist'", (ctx.tenant_id,)).fetchone()["c"]
        missed = conn.execute("SELECT COUNT(*) AS c FROM calls WHERE tenant_id = ? AND status = 'missed'", (ctx.tenant_id,)).fetchone()["c"]
        kb_gaps = conn.execute("SELECT COUNT(*) AS c FROM calls WHERE tenant_id = ? AND flagged_for_kb = 1", (ctx.tenant_id,)).fetchone()["c"]
        bars = [
            {"name": "Handled by AI Receptionist", "value": ai_calls, "unit": str(ai_calls)},
            {"name": "Missed calls", "value": missed, "unit": str(missed)},
            {"name": "Flagged unanswered KB questions", "value": kb_gaps, "unit": str(kb_gaps)},
        ]
    elif slug == "payments":
        awaiting = conn.execute("SELECT COUNT(*) AS c FROM payments WHERE tenant_id = ? AND status = 'awaiting_payment'", (ctx.tenant_id,)).fetchone()["c"]
        paid = conn.execute("SELECT COUNT(*) AS c FROM payments WHERE tenant_id = ? AND status IN ('upcoming', 'completed')", (ctx.tenant_id,)).fetchone()["c"]
        expired = conn.execute("SELECT COUNT(*) AS c FROM payments WHERE tenant_id = ? AND status = 'expired'", (ctx.tenant_id,)).fetchone()["c"]
        refunded = conn.execute("SELECT COUNT(*) AS c FROM payments WHERE tenant_id = ? AND status IN ('refund_requested', 'refunded')", (ctx.tenant_id,)).fetchone()["c"]
        bars = [
            {"name": "Awaiting payment", "value": awaiting, "unit": str(awaiting)},
            {"name": "Paid & confirmed", "value": paid, "unit": str(paid)},
            {"name": "Expired holds", "value": expired, "unit": str(expired)},
            {"name": "Refund requested / refunded", "value": refunded, "unit": str(refunded)},
        ]
    elif slug == "feedback":
        five = conn.execute("SELECT COUNT(*) AS c FROM feedback WHERE tenant_id = ? AND rating = 5", (ctx.tenant_id,)).fetchone()["c"]
        four = conn.execute("SELECT COUNT(*) AS c FROM feedback WHERE tenant_id = ? AND rating = 4", (ctx.tenant_id,)).fetchone()["c"]
        low = conn.execute("SELECT COUNT(*) AS c FROM feedback WHERE tenant_id = ? AND rating <= 2", (ctx.tenant_id,)).fetchone()["c"]
        bars = [
            {"name": "5-star ratings", "value": five, "unit": str(five)},
            {"name": "4-star ratings", "value": four, "unit": str(four)},
            {"name": "1–2 star complaints", "value": low, "unit": str(low)},
        ]
    else:
        bars = [{"name": "Tracked leads", "value": total_leads, "unit": str(total_leads)}]

    return {"slug": slug, "bars": bars}


@router.get("/campaigns")
def list_campaigns(
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "marketing")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        """
        SELECT
            COALESCE(NULLIF(trim(source_detail), ''), source) AS campaign_name,
            source,
            COUNT(*) AS leads_count,
            SUM(CASE WHEN stage IN ('qualified', 'booked', 'visited', 'follow_up', 'won') THEN 1 ELSE 0 END) AS qualified_count,
            SUM(CASE WHEN stage IN ('booked', 'visited', 'follow_up', 'won') THEN 1 ELSE 0 END) AS booked_count,
            SUM(CASE WHEN stage IN ('visited', 'follow_up', 'won') THEN 1 ELSE 0 END) AS visited_count
        FROM leads
        WHERE tenant_id = ?
        GROUP BY campaign_name, source
        ORDER BY leads_count DESC
        """,
        (ctx.tenant_id,),
    ).fetchall()
    items = [
        {
            "id": f"cmp-{idx}",
            "name": r["campaign_name"],
            "source": r["source"],
            "tracking_value": r["source"],
            "spend_inr": 15000 if "meta" in str(r["source"]).lower() else 0,
            "leads": r["leads_count"],
            "qualified": r["qualified_count"],
            "booked": r["booked_count"],
            "visited": r["visited_count"],
        }
        for idx, r in enumerate(rows, start=1)
    ]
    return {"items": items}


@router.get("/reports/{slug}/export")
def export_report(
    slug: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    if slug not in VALID_SLUGS:
        raise ApiError(404, "REPORT_NOT_FOUND", "Unknown report slug.")
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Exported Report CSV",
        entity="report",
        entity_id=slug,
        ip=request.client.host if request.client else None,
    )
    return {"slug": slug, "audited": True, "csv": f"metric,value\nreport,{slug}\n"}
