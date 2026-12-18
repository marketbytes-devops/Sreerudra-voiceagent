import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.core.tenancy import AuthContext, get_current_user

router = APIRouter(tags=["events"])


@router.get("/events")
def stream_events(ctx: AuthContext = Depends(get_current_user)):
    def event_stream():
        payload = json.dumps({"type": "connected", "tenant_id": ctx.tenant_id, "user_id": ctx.user_id})
        yield f"event: connected\ndata: {payload}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
