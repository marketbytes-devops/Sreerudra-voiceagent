"""Exotel bidirectional Voicebot WebSocket bridge to ElevenLabs Conversational AI."""

from __future__ import annotations

import json
import sqlite3
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.config import settings
from app.core.database import get_connection
from app.integrations.elevenlabs.prompts import get_ist_time_greeting

router = APIRouter(tags=["voicebot-ws"])


@router.websocket("/ws/exotel/voicebot")
async def exotel_voicebot_ws(websocket: WebSocket) -> None:
    """Handle Exotel Voicebot WS frames (connected/start/media/dtmf/stop) + optional ElevenLabs relay."""
    await websocket.accept()
    branch_id = websocket.query_params.get("branch_id", "br-alappuzha")
    call_session_id = websocket.query_params.get("call_session_id") or f"sess-{uuid4().hex[:8]}"
    tenant_id = websocket.query_params.get("tenant_id", "ten-sreerudra")
    stream_sid = ""
    frames_received = 0

    conn: sqlite3.Connection = get_connection()
    try:
        greeting = get_ist_time_greeting()
        await websocket.send_json(
            {
                "event": "ready",
                "call_session_id": call_session_id,
                "branch_id": branch_id,
                "agent_configured": bool(settings.elevenlabs_api_key.strip() and settings.elevenlabs_agent_id.strip()),
                "dynamic_variables": greeting,
            }
        )

        while True:
            raw = await websocket.receive_text()
            try:
                msg: dict[str, Any] = json.loads(raw)
            except Exception:
                await websocket.send_json({"event": "error", "detail": "Invalid JSON frame"})
                continue

            event = str(msg.get("event") or "").lower()
            if event == "start":
                start_meta = msg.get("start") or {}
                stream_sid = str(start_meta.get("stream_sid") or msg.get("stream_sid") or "")
                caller_phone = str(start_meta.get("from") or msg.get("caller_phone") or "+919847000000")
                existing = conn.execute("SELECT 1 FROM call_sessions WHERE id = ?", (call_session_id,)).fetchone()
                if not existing:
                    conn.execute(
                        "INSERT INTO call_sessions (id, tenant_id, branch_id, caller_phone, provider_conversation_id, status) VALUES (?, ?, ?, ?, ?, 'active')",
                        (call_session_id, tenant_id, branch_id, caller_phone, stream_sid or None),
                    )
                    conn.commit()
                await websocket.send_json(
                    {
                        "event": "session_started",
                        "call_session_id": call_session_id,
                        "stream_sid": stream_sid,
                        "branch_id": branch_id,
                    }
                )
            elif event == "media":
                frames_received += 1
                media_obj = msg.get("media") or {}
                await websocket.send_json(
                    {
                        "event": "media_ack",
                        "call_session_id": call_session_id,
                        "frames_received": frames_received,
                        "chunk": media_obj.get("chunk"),
                    }
                )
            elif event == "dtmf":
                digit = str((msg.get("dtmf") or {}).get("digit") or msg.get("digit") or "")
                await websocket.send_json(
                    {
                        "event": "dtmf_ack",
                        "call_session_id": call_session_id,
                        "digit": digit,
                        "transfer_requested": digit == "0",
                    }
                )
            elif event == "stop":
                conn.execute("UPDATE call_sessions SET status = 'completed' WHERE id = ?", (call_session_id,))
                conn.commit()
                await websocket.send_json(
                    {
                        "event": "session_stopped",
                        "call_session_id": call_session_id,
                        "frames_received": frames_received,
                    }
                )
                break
            else:
                await websocket.send_json({"event": "ack", "received_event": event})
    except WebSocketDisconnect:
        conn.execute("UPDATE call_sessions SET status = 'completed' WHERE id = ?", (call_session_id,))
        conn.commit()
    finally:
        conn.close()
