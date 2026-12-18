from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import re
import sqlite3
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel

from app.core.config import settings
from app.core.database import get_db, normalize_phone_e164
from app.core.errors import ApiError
from app.core.security import hash_api_key
from app.integrations.exotel.client import ExotelClient
from app.integrations.payments.gateways import PaymentGatewayClient
from app.integrations.storage.s3_recordings import RecordingStorageService
from app.integrations.whatsapp.client import dispatch_whatsapp_message, verify_meta_hub_signature
from app.modules.appointments.slot_service import IST, has_collision
from app.modules.leads.router import _create_or_dedup_lead
from app.workers.scheduler import record_usage_units

router = APIRouter(tags=["webhooks"])


async def _extract_exotel_payload(request: Request) -> dict[str, Any]:
    data: dict[str, Any] = dict(request.query_params)
    content_type = (request.headers.get("content-type") or "").lower()
    raw = await request.body()
    if raw:
        if "application/json" in content_type:
            parsed = json.loads(raw.decode("utf-8"))
            if isinstance(parsed, dict):
                data.update(parsed)
        elif "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
            form = await request.form()
            for k, v in form.items():
                data[k] = str(v)
        else:
            try:
                parsed = json.loads(raw.decode("utf-8"))
                if isinstance(parsed, dict):
                    data.update(parsed)
            except Exception:
                pass
    return data


def _resolve_exotel_branch(conn: sqlite3.Connection, branch_id: str | None, dialed_number: str | None) -> sqlite3.Row:
    if branch_id:
        branch = conn.execute("SELECT * FROM branches WHERE id = ?", (branch_id,)).fetchone()
        if not branch:
            raise ApiError(404, "BRANCH_NOT_FOUND", "Branch not found.")
        return branch

    digits = re.sub(r"\D+", "", dialed_number or "")[-10:]
    if len(digits) >= 8:
        rows = conn.execute("SELECT * FROM branches").fetchall()
        for row in rows:
            branch_digits = re.sub(r"\D+", "", row["phone"] or "")[-10:]
            if branch_digits and branch_digits == digits:
                return row

    hq = conn.execute("SELECT * FROM branches WHERE id = 'br-alappuzha'").fetchone()
    if hq:
        return hq
    first = conn.execute("SELECT * FROM branches LIMIT 1").fetchone()
    if not first:
        raise ApiError(404, "BRANCH_NOT_FOUND", "No branch configured.")
    return first


def _in_hhmm_window(window_label: str, now_ist: datetime) -> bool:
    m = re.match(r"^(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})$", window_label.strip())
    if not m:
        return True
    start_m = int(m.group(1)) * 60 + int(m.group(2))
    end_m = int(m.group(3)) * 60 + int(m.group(4))
    cur_m = now_ist.hour * 60 + now_ist.minute
    if start_m <= end_m:
        return start_m <= cur_m < end_m
    return cur_m >= start_m or cur_m < end_m


def _resolve_branch_call_mode(conn: sqlite3.Connection, branch: sqlite3.Row, now_ist: datetime | None = None) -> str:
    if branch["ai_paused"]:
        return "Staff only"
    current = now_ist or datetime.now(IST)
    rule = conn.execute("SELECT windows_json FROM branch_routing_rules WHERE branch_id = ?", (branch["id"],)).fetchone()
    if not rule:
        return "AI answers first"
    windows = json.loads(rule["windows_json"] or "[]")
    for w in windows:
        if _in_hhmm_window(str(w.get("window") or ""), current):
            return str(w.get("mode") or "AI answers first")
    return "After hours only"


def _normalize_transcript(raw_transcript: Any) -> tuple[list[dict[str, str]], str]:
    if isinstance(raw_transcript, str):
        lines = [line.strip() for line in raw_transcript.splitlines() if line.strip()]
        return [{"speaker": "Transcript", "text": ln} for ln in lines], raw_transcript

    if isinstance(raw_transcript, list):
        items: list[dict[str, str]] = []
        text_lines: list[str] = []
        for entry in raw_transcript:
            if not isinstance(entry, dict):
                continue
            speaker = str(entry.get("speaker") or entry.get("role") or "Speaker").capitalize()
            msg = str(entry.get("text") or entry.get("message") or "").strip()
            if msg:
                items.append({"speaker": speaker, "text": msg})
                text_lines.append(f"{speaker}: {msg}")
        return items, "\n".join(text_lines)

    return [], ""


@router.api_route("/hooks/exotel/route", methods=["GET", "POST"])
async def exotel_route(request: Request, conn: sqlite3.Connection = Depends(get_db)):
    data = await _extract_exotel_payload(request)
    branch_id = data.get("branch_id")
    dialed_number = data.get("dialed_number") or data.get("CallTo") or data.get("To")
    caller_phone = normalize_phone_e164(str(data.get("caller_phone") or data.get("CallFrom") or data.get("From") or "+919847122310"))
    call_sid = str(data.get("CallSid") or data.get("call_sid") or data.get("call_id") or "")

    branch = _resolve_exotel_branch(conn, str(branch_id) if branch_id else None, str(dialed_number) if dialed_number else None)
    mode = _resolve_branch_call_mode(conn, branch)

    if branch["ai_paused"] or mode == "Staff only":
        return {
            "action": "transfer_staff",
            "branch_id": branch["id"],
            "number": branch["front_desk_phone"],
            "ai_paused": bool(branch["ai_paused"]),
            "mode": mode,
        }

    session_id = f"cs-{call_sid}" if call_sid else f"cs-{uuid4().hex[:10]}"
    conn.execute(
        """
        INSERT INTO call_sessions (id, tenant_id, branch_id, caller_phone, provider_conversation_id, status)
        VALUES (?, ?, ?, ?, ?, 'active')
        ON CONFLICT(id) DO UPDATE SET caller_phone = excluded.caller_phone, branch_id = excluded.branch_id
        """,
        (session_id, branch["tenant_id"], branch["id"], caller_phone, call_sid or None),
    )

    host = request.headers.get("host") or "localhost:8000"
    voicebot_ws_url = ExotelClient.build_voicebot_ws_url(
        f"wss://{host}/ws/exotel/voicebot",
        branch_id=branch["id"],
        call_session_id=session_id,
    )

    if mode == "Staff first, AI backup":
        return {
            "action": "ring_staff_then_ai",
            "branch_id": branch["id"],
            "number": branch["front_desk_phone"],
            "ring_seconds": 18,
            "ai_paused": False,
            "mode": mode,
            "call_session_id": session_id,
            "voicebot_ws_url": voicebot_ws_url,
        }

    return {
        "action": "connect_ai_agent",
        "branch_id": branch["id"],
        "ai_paused": False,
        "mode": mode,
        "call_session_id": session_id,
        "caller_phone": caller_phone,
        "voicebot_ws_url": voicebot_ws_url,
    }


@router.api_route("/hooks/exotel/status", methods=["GET", "POST"])
async def exotel_status(request: Request, conn: sqlite3.Connection = Depends(get_db)):
    data = await _extract_exotel_payload(request)
    branch_id = data.get("branch_id")
    dialed_number = data.get("dialed_number") or data.get("CallTo") or data.get("To")
    branch = _resolve_exotel_branch(conn, str(branch_id) if branch_id else None, str(dialed_number) if dialed_number else None)

    tenant_id = str(data.get("tenant_id") or branch["tenant_id"])
    call_sid = str(data.get("CallSid") or data.get("call_sid") or "")
    call_id = str(data.get("call_id") or (f"call-{call_sid}" if call_sid else f"call-{uuid4().hex[:8]}"))
    caller_phone = normalize_phone_e164(str(data.get("caller_phone") or data.get("CallFrom") or data.get("From") or "+919847122310"))
    raw_status = str(data.get("status") or data.get("DialCallStatus") or data.get("Status") or "completed").strip().lower()
    direction = str(data.get("direction") or data.get("Direction") or "inbound").strip().lower()
    if "outbound" in direction:
        direction = "outbound"
    else:
        direction = "inbound"

    duration_raw = data.get("duration_sec") or data.get("DialCallDuration") or data.get("ConversationDuration") or 0
    try:
        duration_sec = int(float(duration_raw))
    except (TypeError, ValueError):
        duration_sec = 0
    recording_url = data.get("recording_url") or data.get("RecordingUrl")

    is_missed = raw_status in {"missed", "no-answer", "no_answer", "busy", "failed", "canceled", "cancelled"}
    norm_status = "missed" if is_missed else ("answered" if raw_status == "answered" else "completed")

    owner = conn.execute(
        "SELECT id FROM users WHERE tenant_id = ? AND is_active = 1 AND role IN ('front_office', 'branch_manager', 'management') ORDER BY CASE role WHEN 'front_office' THEN 1 WHEN 'branch_manager' THEN 2 ELSE 3 END LIMIT 1",
        (tenant_id,),
    ).fetchone()
    owner_id = owner["id"] if owner else "usr-fo-1"

    lead, _ = _create_or_dedup_lead(
        conn,
        tenant_id=tenant_id,
        branch_id=branch["id"],
        name=str(data.get("caller_name") or f"Caller {caller_phone[-4:]}"),
        phone=caller_phone,
        patient_name=str(data.get("caller_name") or f"Caller {caller_phone[-4:]}"),
        relation="Self",
        source="call",
        source_detail=f"Exotel {dialed_number or branch['name']}",
        concern="Missed call callback required" if is_missed else "Inbound phone enquiry",
        language="ml",
        priority="hot" if is_missed else "warm",
        owner_id=owner_id,
        next_action="Call back missed caller within 15 min" if is_missed else "Review call outcome",
        next_action_due="Within 15 min (SLA)" if is_missed else "Today · +30 min",
        consent_whatsapp=True,
        actor_name="Exotel Telephony",
    )

    existing = conn.execute("SELECT * FROM calls WHERE id = ?", (call_id,)).fetchone()
    outcome = "Missed call — 15m callback queued" if is_missed else ("Exotel call answered" if norm_status == "answered" else "Exotel call completed")
    summary = (
        f"Missed inbound call on {branch['name']}. Auto-created 15-minute callback task."
        if is_missed
        else f"Exotel {direction} call ({duration_sec}s) handled on {branch['name']}."
    )
    if not existing:
        conn.execute(
            """
            INSERT INTO calls (id, tenant_id, branch_id, lead_id, provider_conversation_id, caller_name, phone, direction, handled_by, status, outcome, duration_sec, summary, recording_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                call_id,
                tenant_id,
                branch["id"],
                lead["id"],
                call_sid or None,
                lead["name"],
                caller_phone,
                direction,
                "Front Office" if is_missed else "AI Receptionist",
                norm_status,
                outcome,
                duration_sec,
                summary,
                recording_url,
            ),
        )
    else:
        conn.execute(
            "UPDATE calls SET status = ?, duration_sec = ?, recording_url = COALESCE(?, recording_url), lead_id = COALESCE(lead_id, ?) WHERE id = ?",
            (norm_status, duration_sec, recording_url, lead["id"], call_id),
        )

    task_id = None
    if is_missed:
        task_id = f"tsk-mc-{uuid4().hex[:8]}"
        conn.execute(
            "INSERT INTO tasks (id, tenant_id, lead_id, branch_id, owner_id, title, due_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (task_id, tenant_id, lead["id"], branch["id"], owner_id, f"Missed call recovery — call back {caller_phone} within 15 min", "Within 15 min (SLA)"),
        )
        conn.execute(
            "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor, call_id) VALUES (?, ?, ?, 'call', 'Missed Inbound Call', ?, 'Exotel Telephony', ?)",
            (f"tl-{uuid4().hex[:8]}", tenant_id, lead["id"], summary, call_id),
        )

    stored_recording_key = None
    if recording_url and settings.s3_bucket.strip() and str(recording_url).startswith("http"):
        try:
            storage = RecordingStorageService()
            stored_recording_key = await storage.download_and_store_url(
                tenant_id=tenant_id,
                call_id=call_id,
                recording_url=str(recording_url),
            )
            if stored_recording_key:
                signed = storage.get_signed_playback_url(stored_recording_key)
                if signed:
                    conn.execute("UPDATE calls SET recording_url = ? WHERE id = ?", (signed, call_id))
                    recording_url = signed
        except Exception:
            pass

    return {
        "ok": True,
        "call_id": call_id,
        "lead_id": lead["id"],
        "status": norm_status,
        "missed_callback_task_id": task_id,
        "recording_url": recording_url,
        "stored_recording_key": stored_recording_key,
    }


@router.post("/hooks/elevenlabs/post-call")
async def elevenlabs_post_call(request: Request, conn: sqlite3.Connection = Depends(get_db)):
    body = await request.json()
    custom_params = body.get("custom_parameters") if isinstance(body.get("custom_parameters"), dict) else {}
    analysis = body.get("analysis") if isinstance(body.get("analysis"), dict) else {}

    tenant_id = custom_params.get("tenant_id") or body.get("tenant_id") or "ten-sreerudra"
    branch_id = custom_params.get("branch_id") or body.get("branch_id") or "br-alappuzha"
    provider_conv_id = str(
        body.get("provider_conversation_id")
        or body.get("call_id")
        or body.get("id")
        or custom_params.get("call_sid")
        or f"conv-{uuid4().hex[:10]}"
    )

    dup = conn.execute(
        "SELECT * FROM calls WHERE tenant_id = ? AND provider_conversation_id = ?",
        (tenant_id, provider_conv_id),
    ).fetchone()
    if dup:
        return {"ok": True, "idempotent_replay": True, "call_id": dup["id"], "lead_id": dup["lead_id"]}

    caller_phone = str(body.get("from_number") or body.get("caller_phone") or "+919847122310")
    caller_name = str(body.get("caller_name") or "Phone Caller")
    language = str(body.get("language") or "ml")
    duration_sec = int(body.get("duration_sec") or body.get("duration_secs") or body.get("call_duration_secs") or 0)
    recording_url = body.get("recording_url") or body.get("audio_url")
    summary = str(analysis.get("transcript_summary") or body.get("summary") or "Completed AI voice call.")
    sentiment = str(analysis.get("sentiment") or body.get("sentiment") or "neutral")
    outcome = str(body.get("outcome") or "completed")
    ai_actions = body.get("ai_actions") if isinstance(body.get("ai_actions"), list) else []
    transcript_items, transcript_flat = _normalize_transcript(body.get("transcript"))

    owner = conn.execute("SELECT id FROM users WHERE tenant_id = ? AND is_active = 1 LIMIT 1", (tenant_id,)).fetchone()
    lead, _ = _create_or_dedup_lead(
        conn,
        tenant_id=tenant_id,
        branch_id=branch_id,
        name=caller_name,
        phone=caller_phone,
        patient_name=caller_name,
        relation="Self",
        source="inbound_call",
        source_detail="ElevenLabs AI Call",
        concern=summary,
        language=language if language in {"ml", "en"} else "ml",
        priority="hot",
        owner_id=owner["id"],
        next_action="Review AI call transcript",
        next_action_due="Today · +30 min",
        consent_whatsapp=True,
        actor_name="AI Receptionist",
    )

    call_id = f"call-{uuid4().hex[:8]}"
    conn.execute(
        """
        INSERT INTO calls (id, tenant_id, branch_id, lead_id, provider_conversation_id, caller_name, phone, direction, language, handled_by, status, outcome, duration_sec, summary, sentiment, recording_url, transcript_json, ai_actions_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'inbound', ?, 'AI Receptionist', 'completed', ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            call_id,
            tenant_id,
            branch_id,
            lead["id"],
            provider_conv_id,
            caller_name,
            caller_phone,
            language,
            outcome,
            duration_sec,
            summary,
            sentiment,
            recording_url,
            json.dumps(transcript_items),
            json.dumps(ai_actions),
        ),
    )
    conn.execute(
        "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor, call_id) VALUES (?, ?, ?, 'call', 'AI Voice Call', ?, 'AI Receptionist', ?)",
        (f"tl-{uuid4().hex[:8]}", tenant_id, lead["id"], summary or transcript_flat[:160], call_id),
    )
    record_usage_units(conn, tenant_id, "ai_minutes", max(0.5, round(duration_sec / 60.0, 2)))

    last10 = re.sub(r"\D+", "", caller_phone)[-10:]
    if len(last10) == 10:
        conn.execute(
            "UPDATE appointments SET lead_id = COALESCE(lead_id, ?) WHERE tenant_id = ? AND id IN (SELECT a.id FROM appointments a LEFT JOIN leads l ON l.id = a.lead_id WHERE a.tenant_id = ? AND replace(COALESCE(l.phone, ''), ' ', '') LIKE ? ORDER BY a.created_at DESC LIMIT 1)",
            (lead["id"], tenant_id, tenant_id, f"%{last10}%"),
        )

    return {
        "ok": True,
        "idempotent_replay": False,
        "call_id": call_id,
        "lead_id": lead["id"],
        "sentiment": sentiment,
        "transcript_lines": len(transcript_items),
    }


def _upsert_whatsapp_conversation(
    conn: sqlite3.Connection,
    *,
    tenant_id: str,
    branch_id: str,
    lead_id: str | None,
    contact_name: str,
    phone_e164: str,
    opted_out: int = 0,
) -> sqlite3.Row:
    last10 = re.sub(r"\D+", "", phone_e164)[-10:]
    rows = conn.execute("SELECT * FROM conversations WHERE tenant_id = ?", (tenant_id,)).fetchall()
    for r in rows:
        r_digits = re.sub(r"\D+", "", r["phone"] or "")[-10:]
        if (last10 and r_digits == last10) or (phone_e164 and r["phone"] == phone_e164):
            conn.execute(
                "UPDATE conversations SET lead_id = COALESCE(lead_id, ?), last_message_at = datetime('now') WHERE id = ?",
                (lead_id, r["id"]),
            )
            return conn.execute("SELECT * FROM conversations WHERE id = ?", (r["id"],)).fetchone()

    conv_id = f"conv-{uuid4().hex[:8]}"
    conn.execute(
        "INSERT INTO conversations (id, tenant_id, branch_id, lead_id, contact_name, phone, handler, opted_out) VALUES (?, ?, ?, ?, ?, ?, 'ai', ?)",
        (conv_id, tenant_id, branch_id, lead_id, contact_name, phone_e164, opted_out),
    )
    return conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()


def _parse_whatsapp_inbound(body: dict[str, Any]) -> tuple[str, str, str, list[dict[str, Any]]]:
    """Extract (from_phone, sender_name, text, failed_statuses) from Meta Cloud API or flat JSON."""
    entries = body.get("entry")
    if isinstance(entries, list) and entries:
        value = ((entries[0].get("changes") or [{}])[0]).get("value") or {}
        statuses = value.get("statuses") or []
        failed = [s for s in statuses if str(s.get("status") or "").lower() == "failed"]
        messages = value.get("messages") or []
        contacts = value.get("contacts") or []
        if messages:
            msg = messages[0]
            from_phone = str(msg.get("from") or "")
            sender_name = str(((contacts[0].get("profile") or {}).get("name")) if contacts else "WhatsApp Patient")
            text = str((msg.get("text") or {}).get("body") or msg.get("caption") or "")
            return from_phone, sender_name, text, failed
        return "", "WhatsApp Patient", "", failed

    return (
        str(body.get("from_phone") or ""),
        str(body.get("sender_name") or "WhatsApp Patient"),
        str(body.get("text") or ""),
        [],
    )


@router.get("/hooks/whatsapp")
def whatsapp_verify_challenge(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    if hub_mode == "subscribe" and hub_challenge:
        return Response(content=hub_challenge, media_type="text/plain")
    raise ApiError(403, "INVALID_VERIFY_TOKEN", "Invalid WhatsApp webhook verification challenge.")


@router.post("/hooks/whatsapp")
async def whatsapp_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
    conn: sqlite3.Connection = Depends(get_db),
):
    raw_body = await request.body()
    if settings.meta_app_secret and not verify_meta_hub_signature(raw_body, x_hub_signature_256, settings.meta_app_secret):
        raise ApiError(401, "INVALID_SIGNATURE", "Invalid Meta X-Hub-Signature-256 header.")

    body = json.loads(raw_body.decode("utf-8"))
    tenant_id = body.get("tenant_id", "ten-sreerudra")
    branch_id = body.get("branch_id", "br-alappuzha")

    entries = body.get("entry") or []
    if isinstance(entries, list) and entries:
        change = ((entries[0].get("changes") or [{}])[0]) or {}
        if change.get("field") == "account_updates":
            val = change.get("value") or {}
            event_name = str(val.get("event") or "ACCOUNT_UPDATE")
            status_val = "warning" if "BAN" in event_name.upper() or "RESTRICT" in event_name.upper() else "connected"
            conn.execute(
                "UPDATE integrations SET status = ?, updated_at = datetime('now') WHERE tenant_id = ? AND provider = 'whatsapp'",
                (status_val, tenant_id),
            )
            conn.execute(
                "INSERT INTO audit_log (id, tenant_id, user_id, actor_name, actor_role, action, entity, entity_id, data_json) VALUES (?, ?, NULL, 'Meta Webhook', 'management', 'WhatsApp Account Update', 'integration', 'whatsapp', ?)",
                (f"aud-{uuid4().hex[:8]}", tenant_id, json.dumps(val)),
            )
            return {"ok": True, "account_update": event_name, "integration_status": status_val}

    from_phone, sender_name, text, failed_statuses = _parse_whatsapp_inbound(body)

    if failed_statuses and not from_phone:
        recipient = normalize_phone_e164(str(failed_statuses[0].get("recipient_id") or ""))
        err_msg = str(((failed_statuses[0].get("errors") or [{}])[0]).get("title") or "WhatsApp delivery failed")
        owner = conn.execute("SELECT id FROM users WHERE tenant_id = ? AND is_active = 1 LIMIT 1", (tenant_id,)).fetchone()
        lead = conn.execute(
            "SELECT id, branch_id FROM leads WHERE tenant_id = ? AND contact_id IN (SELECT id FROM contacts WHERE tenant_id = ? AND phone_e164 = ?) LIMIT 1",
            (tenant_id, tenant_id, recipient),
        ).fetchone()
        if lead:
            task_id = f"tsk-wa-{uuid4().hex[:8]}"
            conn.execute(
                "INSERT INTO tasks (id, tenant_id, lead_id, branch_id, owner_id, title, due_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (task_id, tenant_id, lead["id"], lead["branch_id"], owner["id"] if owner else "usr-fo-1", f"Failed WhatsApp delivery: {err_msg}", "Now"),
            )
            return {"ok": True, "delivery_failure_task_id": task_id}
        return {"ok": True, "delivery_failures_logged": len(failed_statuses)}

    phone_e164 = normalize_phone_e164(from_phone)
    last10 = re.sub(r"\D+", "", phone_e164)[-10:]
    if text.strip().upper() in {"STOP", "UNSUBSCRIBE", "OPT OUT"}:
        conn.execute("UPDATE contacts SET opted_out = 1 WHERE tenant_id = ? AND phone_e164 = ?", (tenant_id, phone_e164))
        conn.execute("UPDATE leads SET opted_out = 1 WHERE tenant_id = ? AND contact_id IN (SELECT id FROM contacts WHERE tenant_id = ? AND phone_e164 = ?)", (tenant_id, tenant_id, phone_e164))
        for r in conn.execute("SELECT id, phone FROM conversations WHERE tenant_id = ?", (tenant_id,)).fetchall():
            if last10 and re.sub(r"\D+", "", r["phone"] or "")[-10:] == last10:
                conn.execute("UPDATE conversations SET opted_out = 1 WHERE id = ?", (r["id"],))
        return {"ok": True, "opted_out": True}

    owner = conn.execute(
        "SELECT id FROM users WHERE tenant_id = ? AND is_active = 1 AND role IN ('front_office', 'branch_manager', 'management') ORDER BY CASE role WHEN 'front_office' THEN 1 WHEN 'branch_manager' THEN 2 ELSE 3 END LIMIT 1",
        (tenant_id,),
    ).fetchone()
    lead, _ = _create_or_dedup_lead(
        conn,
        tenant_id=tenant_id,
        branch_id=branch_id,
        name=sender_name,
        phone=from_phone,
        patient_name=sender_name,
        relation="Self",
        source="whatsapp",
        source_detail="Inbound WhatsApp message",
        concern=text,
        language="ml",
        priority="warm",
        owner_id=owner["id"] if owner else "usr-fo-1",
        next_action="Reply on WhatsApp",
        next_action_due="Today · +5 min",
        consent_whatsapp=True,
        actor_name="WhatsApp Cloud API",
    )

    conv = _upsert_whatsapp_conversation(
        conn,
        tenant_id=tenant_id,
        branch_id=lead["branch_id"],
        lead_id=lead["id"],
        contact_name=lead["name"],
        phone_e164=phone_e164,
    )
    if text.strip():
        conn.execute(
            "INSERT INTO messages (id, tenant_id, conversation_id, sender, body) VALUES (?, ?, ?, 'patient', ?)",
            (f"msg-{uuid4().hex[:8]}", tenant_id, conv["id"], text.strip()),
        )
        if conv["handler"] == "ai" and not conv["opted_out"]:
            ai_ack = f"നമസ്കാരം {lead['name']}, ശ്രീരുദ്ര ആയുർവേദ ആശുപത്രിയിലേക്ക് സ്വാഗതം. ഞങ്ങളുടെ കോർഡിനേറ്റർ ഉടൻ തന്നെ സഹായിക്കുന്നതാണ്."
            conn.execute(
                "INSERT INTO messages (id, tenant_id, conversation_id, sender, body) VALUES (?, ?, ?, 'ai', ?)",
                (f"msg-{uuid4().hex[:8]}", tenant_id, conv["id"], ai_ack),
            )
            await dispatch_whatsapp_message(conn, tenant_id=tenant_id, to_phone_e164=phone_e164, body_text=ai_ack)
    return {"ok": True, "lead_id": lead["id"], "conversation_id": conv["id"]}


@router.post("/hooks/meta/leadgen")
async def meta_leadgen(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
    conn: sqlite3.Connection = Depends(get_db),
):
    raw_body = await request.body()
    if settings.meta_app_secret and not verify_meta_hub_signature(raw_body, x_hub_signature_256, settings.meta_app_secret):
        raise ApiError(401, "INVALID_SIGNATURE", "Invalid Meta X-Hub-Signature-256 header.")

    body = json.loads(raw_body.decode("utf-8"))
    tenant_id = body.get("tenant_id", "ten-sreerudra")

    entries = body.get("entry")
    if isinstance(entries, list) and entries:
        value = ((entries[0].get("changes") or [{}])[0]).get("value") or {}
        form_id = str(value.get("form_id") or "")
        form_name = str(value.get("form_name") or f"Meta Form {form_id}")
        field_map = {
            str(f.get("name") or "").lower(): str((f.get("values") or [""])[0])
            for f in (value.get("field_data") or [])
            if isinstance(f, dict)
        }
        full_name = field_map.get("full_name") or field_map.get("name") or "Meta Lead"
        phone = field_map.get("phone_number") or field_map.get("phone") or ""
        concern = field_map.get("concern") or field_map.get("treatment") or "Ayurveda enquiry"
    else:
        form_id = body.get("form_id", "")
        form_name = body.get("form_name", "Meta Lead Form")
        full_name = body.get("full_name", "Meta Lead")
        phone = body.get("phone", "")
        concern = body.get("concern", "Ayurveda enquiry")

    source = conn.execute(
        "SELECT * FROM lead_sources WHERE tenant_id = ? AND kind = 'meta_lead_form' AND external_key = ?",
        (tenant_id, form_id),
    ).fetchone()

    if not source:
        src_id = f"ls-{uuid4().hex[:8]}"
        conn.execute(
            "INSERT INTO lead_sources (id, tenant_id, kind, external_key, display_name, branch_id, default_language, owner_queue, leads_this_month) VALUES (?, ?, 'meta_lead_form', ?, ?, NULL, 'ml', 'Head Office Queue', 1)",
            (src_id, tenant_id, form_id, form_name),
        )
        target_branch_id = "br-alappuzha"
        routed_to_hq = True
    else:
        conn.execute("UPDATE lead_sources SET leads_this_month = leads_this_month + 1 WHERE id = ?", (source["id"],))
        target_branch_id = source["branch_id"] or "br-alappuzha"
        routed_to_hq = source["branch_id"] is None

    owner = conn.execute("SELECT id FROM users WHERE tenant_id = ? AND is_active = 1 LIMIT 1", (tenant_id,)).fetchone()
    lead, _ = _create_or_dedup_lead(
        conn,
        tenant_id=tenant_id,
        branch_id=target_branch_id,
        name=full_name,
        phone=phone,
        patient_name=full_name,
        relation="Self",
        source="meta",
        source_detail=f"Meta Form: {form_name} ({form_id})",
        concern=concern,
        language="ml",
        priority="hot",
        owner_id=owner["id"],
        next_action="Call within 5 min (<1m WhatsApp sent)",
        next_action_due="Now · SLA 5 min",
        consent_whatsapp=True,
        actor_name="Meta Lead Ads",
    )

    phone_e164 = normalize_phone_e164(phone)
    conv = _upsert_whatsapp_conversation(
        conn,
        tenant_id=tenant_id,
        branch_id=target_branch_id,
        lead_id=lead["id"],
        contact_name=lead["name"],
        phone_e164=phone_e164,
    )
    tpl = conn.execute(
        "SELECT body_ml FROM message_templates WHERE tenant_id = ? AND name = 'sreerudra_welcome_ml' AND meta_status = 'approved'",
        (tenant_id,),
    ).fetchone()
    welcome_body = (tpl["body_ml"] if tpl else "നമസ്കാരം {{1}}, ശ്രീരുദ്ര ആയുർവേദ ആശുപത്രിയിലേക്ക് സ്വാഗതം.").replace("{{1}}", lead["name"])
    whatsapp_dispatch = None
    if not conv["opted_out"]:
        conn.execute(
            "INSERT INTO messages (id, tenant_id, conversation_id, sender, body) VALUES (?, ?, ?, 'ai', ?)",
            (f"msg-{uuid4().hex[:8]}", tenant_id, conv["id"], welcome_body),
        )
        conn.execute(
            "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor) VALUES (?, ?, ?, 'whatsapp', 'Auto-Welcome (<1 min SLA)', ?, 'AI Receptionist')",
            (f"tl-{uuid4().hex[:8]}", tenant_id, lead["id"], f"Sent sreerudra_welcome_ml: {welcome_body}"),
        )
        whatsapp_dispatch = await dispatch_whatsapp_message(
            conn,
            tenant_id=tenant_id,
            to_phone_e164=phone_e164,
            template_name="sreerudra_welcome_ml" if tpl else None,
            body_params=[lead["name"]] if tpl else None,
            body_text=welcome_body,
        )

    return {
        "ok": True,
        "lead_id": lead["id"],
        "conversation_id": conv["id"],
        "branch_id": target_branch_id,
        "routed_to_head_office": routed_to_hq,
        "whatsapp_welcome_sent": not conv["opted_out"],
        "whatsapp_dispatch": whatsapp_dispatch,
    }


@router.post("/hooks/web-form")
async def web_form_webhook(
    request: Request,
    x_web_api_key: str | None = Header(default=None),
    x_web_form_signature: str | None = Header(default=None),
    conn: sqlite3.Connection = Depends(get_db),
):
    raw_body = await request.body()
    if not x_web_api_key or not x_web_form_signature:
        raise ApiError(401, "INVALID_SIGNATURE", "Missing X-Web-Api-Key or X-Web-Form-Signature header.")

    key_row = conn.execute(
        "SELECT * FROM web_api_keys WHERE key_hash = ? AND is_active = 1",
        (hash_api_key(x_web_api_key.strip()),),
    ).fetchone()
    if not key_row:
        raise ApiError(401, "INVALID_API_KEY", "Invalid website form API key.")

    expected_sig = hmac.new(x_web_api_key.strip().encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig, x_web_form_signature.strip()):
        raise ApiError(401, "INVALID_SIGNATURE", "Invalid webhook HMAC signature.")

    data = json.loads(raw_body.decode("utf-8"))
    branch_id = key_row["branch_id"] or "br-alappuzha"
    owner = conn.execute("SELECT id FROM users WHERE tenant_id = ? AND is_active = 1 LIMIT 1", (key_row["tenant_id"],)).fetchone()
    lead, _ = _create_or_dedup_lead(
        conn,
        tenant_id=key_row["tenant_id"],
        branch_id=branch_id,
        name=data.get("name", "Website Visitor"),
        phone=data.get("phone", ""),
        patient_name=data.get("name", "Website Visitor"),
        relation="Self",
        source="website",
        source_detail="Hospital Website Form",
        concern=data.get("concern", "Website callback request"),
        language=data.get("language", "ml"),
        priority="hot",
        owner_id=owner["id"],
        next_action="Call website enquiry",
        next_action_due="Now · SLA 5 min",
        consent_whatsapp=bool(data.get("consent_whatsapp", True)),
        actor_name="Website Form",
    )
    return {"ok": True, "lead_id": lead["id"]}


def _settle_gateway_payment(
    conn: sqlite3.Connection,
    *,
    provider: str,
    event_id: str,
    raw_body: bytes,
    order_id: str,
    provider_payment_id: str,
    event_type: str,
) -> dict:
    payload_hash = hashlib.sha256(raw_body).hexdigest()
    existing_evt = conn.execute(
        "SELECT 1 FROM webhook_events WHERE provider = ? AND event_id = ?",
        (provider, event_id),
    ).fetchone()
    if existing_evt:
        return {"ok": True, "idempotent_replay": True, "event_id": event_id}

    pay = conn.execute("SELECT * FROM payments WHERE provider_order_id = ?", (order_id,)).fetchone()
    tenant_id = pay["tenant_id"] if pay else "ten-sreerudra"
    conn.execute(
        "INSERT INTO webhook_events (id, tenant_id, provider, event_id, payload_hash) VALUES (?, ?, ?, ?, ?)",
        (f"we-{uuid4().hex[:8]}", tenant_id, provider, event_id, payload_hash),
    )

    if not pay:
        return {"ok": True, "idempotent_replay": False, "matched": False}

    if event_type in {"payment.failed", "PAYMENT.CAPTURE.DENIED"}:
        conn.execute("UPDATE payments SET status = 'failed', provider_payment_id = ? WHERE id = ?", (provider_payment_id, pay["id"]))
        return {"ok": True, "idempotent_replay": False, "status": "failed"}

    if event_type in {"refund.processed", "PAYMENT.CAPTURE.REFUNDED"}:
        conn.execute("UPDATE payments SET status = 'refunded' WHERE id = ?", (pay["id"],))
        if pay["appointment_id"]:
            conn.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (pay["appointment_id"],))
        return {"ok": True, "idempotent_replay": False, "status": "refunded"}

    if pay["appointment_id"]:
        apt = conn.execute("SELECT * FROM appointments WHERE id = ?", (pay["appointment_id"],)).fetchone()
        if apt:
            slot_conflict = apt["status"] != "held" or has_collision(
                conn, tenant_id, apt["doctor_id"], apt["date"], apt["time_label"], exclude_appointment_id=apt["id"]
            )
            if slot_conflict:
                conn.execute(
                    "UPDATE payments SET status = 'refund_requested', provider_payment_id = ?, refund_reason = 'Late payment after hold expired; slot taken' WHERE id = ?",
                    (provider_payment_id, pay["id"]),
                )
                if pay["lead_id"]:
                    owner = conn.execute("SELECT owner_id FROM leads WHERE id = ?", (pay["lead_id"],)).fetchone()
                    owner_id = (owner and owner["owner_id"]) or "usr-mgmt"
                    conn.execute(
                        "INSERT INTO tasks (id, tenant_id, lead_id, branch_id, owner_id, title, due_at) VALUES (?, ?, ?, ?, ?, ?, 'Urgent · Within 1 hour')",
                        (f"tsk-late-{uuid4().hex[:6]}", tenant_id, pay["lead_id"], pay["branch_id"], owner_id, f"Late payment after hold expired for {pay['patient_name']} — reschedule or approve refund"),
                    )
                return {"ok": True, "idempotent_replay": False, "status": "refund_requested", "late_payment_conflict": True}

            meet_link = pay["meeting_link"] or f"https://meet.google.com/sr-{pay['id'][-6:]}"
            conn.execute("UPDATE appointments SET status = 'confirmed', meeting_link = ? WHERE id = ?", (meet_link, apt["id"]))
            conn.execute(
                "UPDATE payments SET status = 'upcoming', provider_payment_id = ?, meeting_link = ?, expires_at = 'Paid' WHERE id = ?",
                (provider_payment_id, meet_link, pay["id"]),
            )
            conn.execute("UPDATE patient_links SET meeting_link = ? WHERE payment_id = ?", (meet_link, pay["id"]))
            if pay["lead_id"]:
                conn.execute("UPDATE leads SET stage = 'booked', next_action = 'Send video consultation link & intake prompt' WHERE id = ?", (pay["lead_id"],))
            return {"ok": True, "idempotent_replay": False, "status": "upcoming", "meeting_link": meet_link}

    meet_link = pay["meeting_link"] or f"https://meet.google.com/sr-{pay['id'][-6:]}"
    conn.execute(
        "UPDATE payments SET status = 'upcoming', provider_payment_id = ?, meeting_link = ?, expires_at = 'Paid' WHERE id = ?",
        (provider_payment_id, meet_link, pay["id"]),
    )
    conn.execute("UPDATE patient_links SET meeting_link = ? WHERE payment_id = ?", (meet_link, pay["id"]))
    return {"ok": True, "idempotent_replay": False, "status": "upcoming", "meeting_link": meet_link}


@router.post("/hooks/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str | None = Header(default=None),
    x_razorpay_event_id: str | None = Header(default=None),
    conn: sqlite3.Connection = Depends(get_db),
):
    raw_body = await request.body()
    if not x_razorpay_signature:
        raise ApiError(401, "INVALID_SIGNATURE", "Missing X-Razorpay-Signature header.")

    expected = hmac.new(settings.razorpay_webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, x_razorpay_signature.strip()):
        raise ApiError(401, "INVALID_SIGNATURE", "Invalid Razorpay webhook signature.")

    data = json.loads(raw_body.decode("utf-8"))
    event_id = x_razorpay_event_id or str(data.get("event_id") or f"rzp_{hashlib.sha256(raw_body).hexdigest()[:12]}")
    event_type = str(data.get("event") or "payment.captured")
    entity = data.get("payload", {}).get("payment", {}).get("entity", {})
    order_id = str(entity.get("order_id") or data.get("order_id") or "")
    payment_id = str(entity.get("id") or data.get("payment_id") or f"pay_rzp_{uuid4().hex[:8]}")

    return _settle_gateway_payment(
        conn,
        provider="razorpay",
        event_id=event_id,
        raw_body=raw_body,
        order_id=order_id,
        provider_payment_id=payment_id,
        event_type=event_type,
    )


@router.post("/hooks/paypal")
async def paypal_webhook(
    request: Request,
    x_paypal_signature: str | None = Header(default=None),
    conn: sqlite3.Connection = Depends(get_db),
):
    raw_body = await request.body()
    data = json.loads(raw_body.decode("utf-8"))
    headers_lower = {k.lower(): v for k, v in request.headers.items()}

    if "paypal-transmission-sig" in headers_lower and settings.paypal_webhook_id.strip():
        verified = await PaymentGatewayClient().verify_paypal_webhook(headers_lower, data)
        if not verified:
            raise ApiError(401, "INVALID_SIGNATURE", "PayPal /v1/notifications/verify-webhook-signature check failed.")
    else:
        if not x_paypal_signature:
            raise ApiError(401, "INVALID_SIGNATURE", "Missing X-PayPal-Signature header.")
        expected = hmac.new(settings.paypal_webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, x_paypal_signature.strip()):
            raise ApiError(401, "INVALID_SIGNATURE", "Invalid PayPal webhook signature.")

    event_id = str(data.get("id") or f"pp_{hashlib.sha256(raw_body).hexdigest()[:12]}")
    event_type = str(data.get("event_type") or "PAYMENT.CAPTURE.COMPLETED")
    resource = data.get("resource", {})
    order_id = str(resource.get("supplementary_data", {}).get("related_ids", {}).get("order_id") or data.get("order_id") or "")
    capture_id = str(resource.get("id") or f"cap_{uuid4().hex[:8]}")

    return _settle_gateway_payment(
        conn,
        provider="paypal",
        event_id=event_id,
        raw_body=raw_body,
        order_id=order_id,
        provider_payment_id=capture_id,
        event_type=event_type,
    )
