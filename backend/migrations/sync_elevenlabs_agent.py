"""Push Asha (ആശ) Malayalam/English system prompt, V1 TTS settings, and webhook tools to ElevenLabs ConvAI."""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.core.database import get_connection, init_db
from app.integrations.elevenlabs.live_provider import ElevenLabsVoiceProvider


async def main() -> None:
    parser = argparse.ArgumentParser(description="Create or update the Sreerudra Asha ElevenLabs ConvAI agent.")
    parser.add_argument("--public-url", default="", help="Optional HTTPS tunnel URL (e.g. https://xxx.trycloudflare.com) to register /agent/tools/* webhooks")
    parser.add_argument("--agent-secret", default="dev-agent-secret-alappuzha", help="Agent secret header X-Agent-Secret for tool webhooks")
    parser.add_argument("--agent-id", default="", help="Existing ElevenLabs Agent ID to update (defaults to ELEVENLABS_AGENT_ID in .env)")
    parser.add_argument("--voice-id", default="", help="ElevenLabs Voice ID override (defaults to ELEVENLABS_VOICE_ID in .env)")
    args = parser.parse_args()

    if not settings.elevenlabs_api_key.strip():
        raise SystemExit("ERROR: Set ELEVENLABS_API_KEY in backend/.env first.")

    init_db()
    conn = get_connection()
    try:
        tenant = conn.execute("SELECT name FROM tenants WHERE id = 'ten-sreerudra'").fetchone()
        clinic_name = tenant["name"] if tenant else "Sreerudra Ayurveda Hospital"
        kb_rows = conn.execute(
            "SELECT title, category, branch_scope, content FROM kb_entries WHERE tenant_id = 'ten-sreerudra' AND status = 'published'"
        ).fetchall()
        doc_rows = conn.execute(
            "SELECT d.name, d.specialty, d.fee_inr, b.name AS branch_name FROM doctors d JOIN branches b ON b.id = d.branch_id WHERE d.tenant_id = 'ten-sreerudra' AND d.is_active = 1 AND d.fee_inr > 0 ORDER BY b.name, d.name"
        ).fetchall()
        doctor_dir = "\n".join(
            f"- {d['name']} ({d['branch_name']} · Fee ₹{d['fee_inr']}): {d['specialty']}"
            for d in doc_rows
        )
        kb_text = "\n\n".join(
            f"[{r['category']} · {r['branch_scope']}] {r['title']}: {r['content']}"
            for r in kb_rows
        )
        if doctor_dir:
            kb_text = f"Active Doctor Directory:\n{doctor_dir}\n\n{kb_text}"
    finally:
        conn.close()

    provider = ElevenLabsVoiceProvider(settings.elevenlabs_api_key.strip())
    result = await provider.create_or_update_agent(
        clinic_name=clinic_name,
        knowledge_base=kb_text,
        clinic_id="br-alappuzha",
        agent_id=(args.agent_id or settings.elevenlabs_agent_id or "").strip() or None,
        voice_id=(args.voice_id or settings.elevenlabs_voice_id or "").strip() or None,
        public_base_url=args.public_url.strip() or None,
        agent_secret=args.agent_secret.strip() or None,
    )
    print(f"Success ({result['action']}): agent_id={result['agent_id']}")
    if result.get("tool_ids"):
        print(f"Registered {len(result['tool_ids'])} backend webhook tools: {result['tool_ids']}")
    print(f"Put ELEVENLABS_AGENT_ID={result['agent_id']} into backend/.env")


if __name__ == "__main__":
    asyncio.run(main())
