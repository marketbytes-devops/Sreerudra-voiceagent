from datetime import datetime, timedelta, timezone
import random
import re
import sqlite3
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel

from app.core.database import get_db, normalize_phone_e164
from app.core.errors import ApiError
from app.core.security import hash_api_key
from app.integrations.elevenlabs.prompts import (
    BRANCH_HELPLINES,
    CENTRAL_HELPLINE,
    DEFAULT_FIRST_MESSAGE,
    EMERGENCY_KEYWORDS,
    V1_ELEVENLABS_CONFIG,
    build_conversation_initiation_payload,
    get_ist_time_greeting,
)
from app.modules.appointments.slot_service import (
    compute_slots_for_date,
    generate_ayur_code,
    has_collision,
    parse_date_time_ist,
    resolve_doctor_strict,
)
from app.modules.leads.router import _create_or_dedup_lead

router = APIRouter(tags=["agent_tools"])


def _last10(raw: str | None) -> str:
    digits = re.sub(r"\D+", "", raw or "")
    return digits[-10:] if len(digits) >= 10 else digits


class AgentContext(BaseModel):
    tenant_id: str
    branch_id: str
    caller_phone: str
    session_id: str | None = None


def verify_agent_secret(
    request: Request,
    x_agent_secret: str | None = Header(default=None),
    x_call_session_id: str | None = Header(default=None),
    call_session_id: str | None = None,
    caller_phone_q: str | None = None,
    conn: sqlite3.Connection = Depends(get_db),
) -> AgentContext:
    if not x_agent_secret:
        raise ApiError(401, "AGENT_UNAUTHORIZED", "Missing X-Agent-Secret header.")
    cred = conn.execute(
        "SELECT * FROM agent_credentials WHERE secret_hash = ? AND is_active = 1",
        (hash_api_key(x_agent_secret.strip()),),
    ).fetchone()
    if not cred:
        raise ApiError(401, "AGENT_UNAUTHORIZED", "Invalid agent secret.")

    session_id = x_call_session_id or call_session_id or request.query_params.get("CallSid")
    caller_phone = normalize_phone_e164(caller_phone_q or request.query_params.get("CallFrom") or "+919847122310")
    resolved_branch = cred["branch_id"]
    if session_id:
        sess = conn.execute(
            "SELECT * FROM call_sessions WHERE id = ? AND tenant_id = ?",
            (session_id, cred["tenant_id"]),
        ).fetchone()
        if sess:
            caller_phone = sess["caller_phone"]
            resolved_branch = sess["branch_id"]

    return AgentContext(
        tenant_id=cred["tenant_id"],
        branch_id=resolved_branch,
        caller_phone=caller_phone,
        session_id=session_id,
    )


def _resolve_branch_from_payload(payload: dict, default_branch_id: str) -> str:
    raw = " ".join(
        str(payload.get(k) or "")
        for k in ("branch_id", "branch", "clinic_id", "notes")
    ).lower()
    if any(tok in raw for tok in ("br-tvm", "thiruvananthapuram", "trivandrum", "tvm")):
        return "br-tvm"
    if any(tok in raw for tok in ("br-kochi", "kochi", "ernakulam", "cok")):
        return "br-kochi"
    if any(tok in raw for tok in ("br-alappuzha", "alappuzha", "alleppey", "alp")):
        return "br-alappuzha"
    return default_branch_id


def _resolve_doctor_for_agent(
    conn: sqlite3.Connection,
    tenant_id: str,
    branch_id: str,
    *,
    doctor_id: str | None,
    doctor_name: str | None,
    hint: str = "",
) -> sqlite3.Row:
    if (doctor_id and str(doctor_id).strip()) or (doctor_name and str(doctor_name).strip()):
        return resolve_doctor_strict(conn, tenant_id, doctor_id=doctor_id, doctor_name=doctor_name)

    doctors = conn.execute(
        "SELECT * FROM doctors WHERE tenant_id = ? AND is_active = 1 AND branch_id = ? ORDER BY fee_inr DESC, id ASC",
        (tenant_id, branch_id),
    ).fetchall()
    if not doctors:
        doctors = conn.execute(
            "SELECT * FROM doctors WHERE tenant_id = ? AND is_active = 1 ORDER BY fee_inr DESC, id ASC",
            (tenant_id,),
        ).fetchall()

    clinical = [d for d in doctors if int(d["fee_inr"] or 0) > 0] or list(doctors)
    h = hint.lower()
    keyword_map = (
        (("knee", "joint", "spine", "back", "sciatica", "ortho", "മുട്ട്", "നടു"), "doc-amritha"),
        (("fistula", "fissure", "piles", "kshara", "proctology", "hemorrhoid"), "doc-hashim"),
        (("skin", "psoriasis", "eczema", "vitiligo", "derm", "hair"), "doc-reshma"),
        (("cancer", "oncology", "stroke", "paralysis", "neuro", "panchakarma"), "doc-vishnu"),
        (("general", "yoga", "lifestyle", "obesity", "diabetes", "pcod"), "doc-rabith"),
    )
    for kws, preferred_id in keyword_map:
        if any(k in h for k in kws):
            for doc in clinical:
                if doc["id"] == preferred_id:
                    return doc

    if clinical:
        return clinical[0]
    return resolve_doctor_strict(conn, tenant_id, doctor_id=None, doctor_name=None)


SUPPORTED_TOOLS = {
    "lookup_caller",
    "get_branch_info",
    "list_doctors",
    "get_available_slots",
    "check_availability",
    "hold_slot",
    "book_appointment",
    "confirm_booking",
    "find_appointment",
    "reschedule_appointment",
    "cancel_appointment",
    "create_or_update_lead",
    "send_payment_link",
    "send_whatsapp_info",
    "schedule_callback",
    "record_disposition",
    "record_feedback",
    "record_opt_out",
    "transfer_to_number",
    "escalate_to_staff",
}


@router.get("/agent/initiation-payload")
def get_initiation_payload():
    return build_conversation_initiation_payload() | {
        "first_message_template": DEFAULT_FIRST_MESSAGE,
        "elevenlabs_config": V1_ELEVENLABS_CONFIG,
    }


@router.post("/agent/tools/{tool_name}")
async def run_agent_tool(
    tool_name: str,
    request: Request,
    agent: AgentContext = Depends(verify_agent_secret),
    conn: sqlite3.Connection = Depends(get_db),
):
    if tool_name not in SUPPORTED_TOOLS:
        raise ApiError(404, "UNKNOWN_TOOL", f"Tool '{tool_name}' is not registered.")

    payload = await request.json() if await request.body() else {}
    raw_phone = payload.get("patient_phone") or payload.get("phone") or agent.caller_phone
    phone = normalize_phone_e164(raw_phone)

    if tool_name == "lookup_caller":
        lead = conn.execute(
            "SELECT l.* FROM leads l JOIN contacts c ON c.id = l.contact_id WHERE l.tenant_id = ? AND c.phone_e164 = ? ORDER BY l.created_at DESC LIMIT 1",
            (agent.tenant_id, phone),
        ).fetchone()
        return {"found": bool(lead), "lead": dict(lead) if lead else None, "greeting": get_ist_time_greeting()}

    if tool_name == "get_branch_info":
        branch = conn.execute(
            "SELECT id, name, status, opens_on, hours_label, address, front_desk_phone, emergency_phone FROM branches WHERE id = ? AND tenant_id = ?",
            (agent.branch_id, agent.tenant_id),
        ).fetchone()
        kb = [
            dict(r)
            for r in conn.execute(
                "SELECT title, category, content FROM kb_entries WHERE tenant_id = ? AND status = 'published'",
                (agent.tenant_id,),
            ).fetchall()
        ]
        return {"branch": dict(branch) if branch else None, "knowledge": kb}

    if tool_name == "list_doctors":
        docs = [
            dict(r)
            for r in conn.execute(
                "SELECT id, name, qualifications, specialty, fee_inr, fee_usd, branch_id FROM doctors WHERE tenant_id = ? AND branch_id = ? AND is_active = 1 ORDER BY name",
                (agent.tenant_id, agent.branch_id),
            ).fetchall()
        ]
        return {"doctors": docs}

    if tool_name in {"get_available_slots", "check_availability"}:
        target_branch = _resolve_branch_from_payload(payload, agent.branch_id)
        doc = _resolve_doctor_for_agent(
            conn,
            agent.tenant_id,
            target_branch,
            doctor_id=payload.get("doctor_id"),
            doctor_name=payload.get("doctor_name"),
            hint=f"{payload.get('treatment_type') or ''} {payload.get('notes') or ''}",
        )
        raw_dt = payload.get("date_time") or payload.get("date") or datetime.now().strftime("%Y-%m-%d")
        target_date, req_time = parse_date_time_ist(raw_dt)
        avail = compute_slots_for_date(
            conn,
            tenant_id=agent.tenant_id,
            doctor_id=doc["id"],
            branch_id=target_branch,
            date_str=target_date,
        )
        free_slots = avail["free_slots"]
        available = avail["bookable"] and (req_time in free_slots if req_time else len(free_slots) > 0)
        return {
            "available": available,
            "bookable": avail["bookable"],
            "slots": free_slots,
            "available_slots": [s["iso_ist"] for s in avail["slots"] if s["status"] == "free"],
            "doctor_id": doc["id"],
            "doctor_name": doc["name"],
            "consultation_fee": float(doc["fee_inr"]),
            "message": f"{doc['name']} has {len(free_slots)} open slot(s) on {target_date}." if free_slots else f"No open slots for {doc['name']} on {target_date}.",
        }

    if tool_name in {"hold_slot", "book_appointment"}:
        target_branch = _resolve_branch_from_payload(payload, agent.branch_id)
        branch = conn.execute("SELECT status, opens_on FROM branches WHERE id = ?", (target_branch,)).fetchone()
        if not branch or branch["status"] != "open":
            raise ApiError(409, "BRANCH_NOT_OPEN", f"Bookings are not open yet (opens {branch['opens_on'] if branch else 'later'}).")

        doc = _resolve_doctor_for_agent(
            conn,
            agent.tenant_id,
            target_branch,
            doctor_id=payload.get("doctor_id"),
            doctor_name=payload.get("doctor_name"),
            hint=f"{payload.get('treatment_type') or ''} {payload.get('notes') or ''}",
        )
        raw_dt = payload.get("appointment_time") or payload.get("date") or "2026-12-18"
        target_date, parsed_time = parse_date_time_ist(raw_dt)
        slot_time = payload.get("time_label") or parsed_time or "10:00"

        avail = compute_slots_for_date(
            conn,
            tenant_id=agent.tenant_id,
            doctor_id=doc["id"],
            branch_id=target_branch,
            date_str=target_date,
        )
        if not avail["bookable"] or slot_time not in avail["free_slots"] or has_collision(conn, agent.tenant_id, doc["id"], target_date, slot_time):
            raise ApiError(409, "SLOT_TAKEN", "Requested slot is unavailable or overlaps another booking.", details={"alternative_slots": avail["free_slots"][:4]})

        apt_id = f"apt-{uuid4().hex[:8]}"
        code = generate_ayur_code(conn, agent.tenant_id)
        is_direct = tool_name == "book_appointment"
        status = "confirmed" if is_direct else "held"
        held_until = None if is_direct else (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
        patient_age = payload.get("patient_age")
        notes = f"Confirmation: {code}" + (f" | Age: {patient_age} yrs" if patient_age else "") + (f" | {payload.get('notes')}" if payload.get("notes") else "")

        resolved_lead_id = payload.get("lead_id")
        if not resolved_lead_id:
            owner = conn.execute(
                "SELECT id FROM users WHERE tenant_id = ? AND is_active = 1 AND role IN ('front_office', 'branch_manager', 'management') ORDER BY CASE role WHEN 'front_office' THEN 1 WHEN 'branch_manager' THEN 2 ELSE 3 END LIMIT 1",
                (agent.tenant_id,),
            ).fetchone()
            created_lead, _ = _create_or_dedup_lead(
                conn,
                tenant_id=agent.tenant_id,
                branch_id=target_branch,
                name=payload.get("patient_name", "Caller"),
                phone=phone,
                patient_name=payload.get("patient_name", "Caller"),
                relation="Self",
                source="call",
                source_detail="Asha AI Voice Booking",
                concern=str(payload.get("treatment_type") or payload.get("notes") or "Ayurveda consultation"),
                language="ml",
                priority="hot",
                owner_id=owner["id"] if owner else "usr-fo-1",
                next_action=f"OP check-in ({code} · {target_date} {slot_time})",
                next_action_due=f"{target_date} · {slot_time}",
                consent_whatsapp=True,
                actor_name="AI Receptionist",
            )
            resolved_lead_id = created_lead["id"]
            if is_direct:
                conn.execute("UPDATE leads SET stage = 'booked' WHERE id = ?", (resolved_lead_id,))

        try:
            conn.execute(
                """
                INSERT INTO appointments (id, tenant_id, branch_id, doctor_id, lead_id, patient_name, patient_age, date, time_label, mode, status, confirmation_code, held_until, fee_amount, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    apt_id,
                    agent.tenant_id,
                    target_branch,
                    doc["id"],
                    resolved_lead_id,
                    payload.get("patient_name", "Caller"),
                    patient_age,
                    target_date,
                    slot_time,
                    payload.get("mode", "in_person"),
                    status,
                    code,
                    held_until,
                    doc["fee_inr"],
                    notes,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ApiError(409, "SLOT_TAKEN", "Requested slot is no longer available.") from exc

        return {
            "status": status,
            "appointment_id": apt_id,
            "confirmation_id": code,
            "doctor_name": doc["name"],
            "date": target_date,
            "time_label": slot_time,
            "held_until": held_until,
            "fee_inr": doc["fee_inr"],
            "message": f"Appointment {status} with {doc['name']} on {target_date} at {slot_time} IST. Confirmation ID {code}.",
        }

    if tool_name == "confirm_booking":
        apt_id = payload.get("appointment_id")
        apt = conn.execute("SELECT * FROM appointments WHERE id = ? AND tenant_id = ?", (apt_id, agent.tenant_id)).fetchone()
        if not apt:
            raise ApiError(404, "APPOINTMENT_NOT_FOUND", "Held appointment not found.")
        code = apt["confirmation_code"] or generate_ayur_code(conn, agent.tenant_id)
        conn.execute("UPDATE appointments SET status = 'confirmed', confirmation_code = ? WHERE id = ?", (code, apt_id))
        if apt["lead_id"]:
            conn.execute("UPDATE leads SET stage = 'booked', next_action = 'Visit reminder queued' WHERE id = ?", (apt["lead_id"],))
        return {"appointment_id": apt_id, "confirmation_id": code, "status": "confirmed"}

    if tool_name == "find_appointment":
        conf_code = (payload.get("confirmation_code") or "").strip().upper()
        last10 = _last10(payload.get("patient_phone") or payload.get("phone") or agent.caller_phone)
        name_q = (payload.get("patient_name") or "").strip()
        if conf_code:
            rows = conn.execute(
                "SELECT a.*, d.name AS doctor_name FROM appointments a JOIN doctors d ON d.id = a.doctor_id WHERE a.tenant_id = ? AND upper(a.confirmation_code) = ? ORDER BY a.created_at DESC LIMIT 3",
                (agent.tenant_id, conf_code),
            ).fetchall()
        elif name_q:
            rows = conn.execute(
                "SELECT a.*, d.name AS doctor_name FROM appointments a JOIN doctors d ON d.id = a.doctor_id WHERE a.tenant_id = ? AND a.patient_name LIKE ? ORDER BY a.created_at DESC LIMIT 3",
                (agent.tenant_id, f"%{name_q}%"),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT a.*, d.name AS doctor_name FROM appointments a
                JOIN doctors d ON d.id = a.doctor_id
                LEFT JOIN leads l ON l.id = a.lead_id
                WHERE a.tenant_id = ? AND replace(COALESCE(l.phone, ''), ' ', '') LIKE ?
                ORDER BY a.created_at DESC LIMIT 3
                """,
                (agent.tenant_id, f"%{last10}%"),
            ).fetchall()
        return {"found": len(rows) > 0, "appointments": [dict(r) for r in rows]}

    if tool_name == "reschedule_appointment":
        apt_id = payload.get("appointment_id")
        apt = conn.execute("SELECT * FROM appointments WHERE id = ? AND tenant_id = ?", (apt_id, agent.tenant_id)).fetchone()
        if not apt:
            return {"status": "not_found", "message": "Appointment not found."}
        doc = resolve_doctor_strict(conn, agent.tenant_id, doctor_id=payload.get("doctor_id") or apt["doctor_id"], doctor_name=payload.get("doctor_name"))
        target_date, parsed_time = parse_date_time_ist(payload.get("new_appointment_time") or payload.get("date") or apt["date"])
        new_time = payload.get("time_label") or parsed_time or "10:00"
        if has_collision(conn, agent.tenant_id, doc["id"], target_date, new_time, exclude_appointment_id=apt_id):
            return {"status": "conflict", "message": "Requested time overlaps another booking."}
        conn.execute("UPDATE appointments SET doctor_id = ?, date = ?, time_label = ? WHERE id = ?", (doc["id"], target_date, new_time, apt_id))
        return {"status": "success", "appointment_id": apt_id, "doctor_name": doc["name"], "date": target_date, "time_label": new_time}

    if tool_name == "cancel_appointment":
        apt_id = payload.get("appointment_id")
        apt = conn.execute("SELECT * FROM appointments WHERE id = ? AND tenant_id = ?", (apt_id, agent.tenant_id)).fetchone()
        if not apt:
            return {"status": "not_found", "message": "Appointment not found."}
        conn.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (apt_id,))
        return {"status": "success", "appointment_id": apt_id}

    if tool_name == "create_or_update_lead":
        owner = conn.execute("SELECT id FROM users WHERE tenant_id = ? AND is_active = 1 LIMIT 1", (agent.tenant_id,)).fetchone()
        lead, dedup = _create_or_dedup_lead(
            conn,
            tenant_id=agent.tenant_id,
            branch_id=agent.branch_id,
            name=payload.get("name", "Phone Caller"),
            phone=phone,
            patient_name=payload.get("patient_name"),
            relation=payload.get("relation", "Self"),
            source="inbound_call",
            source_detail="AI Receptionist Call",
            concern=payload.get("concern", "General Ayurveda enquiry"),
            language=payload.get("language", "ml"),
            priority="hot",
            owner_id=owner["id"],
            next_action="Verify AI call follow-up",
            next_action_due="Today · +30 min",
            consent_whatsapp=True,
            actor_name="AI Receptionist",
        )
        return {"lead_id": lead["id"], "deduplicated": dedup}

    if tool_name == "send_payment_link":
        doc = resolve_doctor_strict(conn, agent.tenant_id, doctor_id=payload.get("doctor_id", "doc-rabith"), doctor_name=payload.get("doctor_name"))
        return {"payment_link": f"https://rzp.io/i/sr-{uuid4().hex[:8]}", "amount_inr": doc["fee_inr"]}

    if tool_name == "send_whatsapp_info":
        return {"sent": True, "template": payload.get("template", "sreerudra_welcome_ml"), "to": phone}

    if tool_name == "schedule_callback":
        return {"scheduled": True, "due": payload.get("due_at", "Today +15 min"), "branch_id": agent.branch_id}

    if tool_name == "record_disposition":
        return {"recorded": True, "disposition": payload.get("disposition", "completed")}

    if tool_name == "record_feedback":
        fb_id = f"fb-{uuid4().hex[:8]}"
        rating = int(payload.get("rating", 5))
        conn.execute(
            "INSERT INTO feedback (id, tenant_id, branch_id, patient_name, rating, comment, complaint_step, promos_paused) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (fb_id, agent.tenant_id, agent.branch_id, payload.get("patient_name", "Caller"), rating, payload.get("comment", ""), "open" if rating <= 2 else "resolved", int(rating <= 2)),
        )
        return {"feedback_id": fb_id, "rating": rating}

    if tool_name == "record_opt_out":
        conn.execute("UPDATE contacts SET opted_out = 1 WHERE tenant_id = ? AND phone_e164 = ?", (agent.tenant_id, phone))
        conn.execute("UPDATE leads SET opted_out = 1 WHERE tenant_id = ? AND contact_id IN (SELECT id FROM contacts WHERE tenant_id = ? AND phone_e164 = ?)", (agent.tenant_id, agent.tenant_id, phone))
        return {"opted_out": True}

    if tool_name in {"transfer_to_number", "escalate_to_staff"}:
        reason = str(payload.get("reason", ""))
        urgency = payload.get("urgency", "normal")
        if any(kw in reason.lower() for kw in EMERGENCY_KEYWORDS):
            urgency = "emergency"
        ticket_code = f"ESC-{random.randint(1000, 9999)}"
        conn.execute(
            "INSERT INTO escalation_tickets (id, tenant_id, branch_id, ticket_code, patient_name, patient_phone, reason, urgency) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (f"esc-{uuid4().hex[:8]}", agent.tenant_id, agent.branch_id, ticket_code, payload.get("patient_name", "Caller"), phone, reason, urgency if urgency in {"normal", "emergency"} else "normal"),
        )
        branch = conn.execute("SELECT front_desk_phone FROM branches WHERE id = ?", (agent.branch_id,)).fetchone()
        return {
            "status": "escalated",
            "ticket_id": ticket_code,
            "urgency": urgency,
            "helpline_number": BRANCH_HELPLINES,
            "transfer_to": branch["front_desk_phone"] if branch else CENTRAL_HELPLINE,
            "emergency_instruction": "Please call 108 or 112 immediately for life-threatening medical emergencies." if urgency == "emergency" else None,
        }

    return {"ok": True}
