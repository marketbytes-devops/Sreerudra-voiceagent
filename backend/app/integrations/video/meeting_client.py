"""Google Meet / Zoom online consultation meeting link builder."""

from uuid import uuid4


def create_consultation_meeting(*, provider: str = "google_meet", appointment_id: str) -> dict[str, str]:
    suffix = (appointment_id or uuid4().hex)[-8:]
    if provider == "zoom":
        return {"provider": "zoom", "join_url": f"https://zoom.us/j/{abs(hash(suffix)) % 9000000000 + 1000000000}"}
    return {"provider": "google_meet", "join_url": f"https://meet.google.com/sr-{suffix}"}
