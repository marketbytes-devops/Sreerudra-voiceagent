"""Shared IST weekday 30-minute slot math and strict doctor matching."""

from datetime import datetime, time, timedelta, timezone
import random
import re
import sqlite3
from typing import Any

from app.core.errors import ApiError

IST = timezone(timedelta(hours=5, minutes=30))

_DATETIME_FORMATS = (
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%d %H:%M",
)
_DATE_ONLY_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y")


def parse_date_time_ist(raw: str) -> tuple[str, str | None]:
    text = (raw or "").strip()
    if not text:
        raise ApiError(422, "INVALID_DATE", "Date is required.")

    # Handle trailing Z
    normalized = f"{text[:-1]}+00:00" if text.endswith("Z") else text
    for fmt in _DATETIME_FORMATS:
        try:
            dt = datetime.strptime(normalized, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            else:
                dt = dt.astimezone(IST)
            return dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M")
        except ValueError:
            continue

    for fmt in _DATE_ONLY_FORMATS:
        try:
            dt = datetime.strptime(text, fmt)
            return dt.strftime("%Y-%m-%d"), None
        except ValueError:
            continue

    raise ApiError(422, "INVALID_DATE", f"Unrecognized date/time format: {raw}")


def _to_minutes(hhmm: str) -> int:
    parts = hhmm.strip().split(":")
    return int(parts[0]) * 60 + int(parts[1])


def _from_minutes(total: int) -> str:
    return f"{total // 60:02d}:{total % 60:02d}"


def resolve_doctor_strict(
    conn: sqlite3.Connection,
    tenant_id: str,
    doctor_id: str | None = None,
    doctor_name: str | None = None,
) -> sqlite3.Row:
    if doctor_id:
        doc = conn.execute(
            "SELECT * FROM doctors WHERE id = ? AND tenant_id = ? AND is_active = 1",
            (doctor_id.strip(), tenant_id),
        ).fetchone()
        if doc:
            return doc

    if doctor_name:
        cleaned = re.sub(r"^(dr\.?\s+)", "", doctor_name.strip(), flags=re.IGNORECASE).strip()
        if cleaned:
            matches = conn.execute(
                "SELECT * FROM doctors WHERE tenant_id = ? AND is_active = 1 AND lower(name) LIKE lower(?)",
                (tenant_id, f"%{cleaned}%"),
            ).fetchall()
            if len(matches) >= 1:
                return matches[0]

    available = [
        {"id": r["id"], "name": r["name"], "specialty": r["specialty"], "branch_id": r["branch_id"]}
        for r in conn.execute(
            "SELECT id, name, specialty, branch_id FROM doctors WHERE tenant_id = ? AND is_active = 1 ORDER BY name",
            (tenant_id,),
        ).fetchall()
    ]
    raise ApiError(
        404,
        "DOCTOR_NOT_FOUND",
        "Requested doctor was not found. Please select one of the available hospital doctors.",
        details={"available_doctors": available},
    )


def has_collision(
    conn: sqlite3.Connection,
    tenant_id: str,
    doctor_id: str,
    date_str: str,
    time_label: str,
    exclude_appointment_id: str | None = None,
) -> bool:
    req_min = _to_minutes(time_label)
    rows = conn.execute(
        """
        SELECT id, time_label FROM appointments
        WHERE tenant_id = ? AND doctor_id = ? AND date = ? AND status IN ('held', 'confirmed', 'checked_in')
        """,
        (tenant_id, doctor_id, date_str),
    ).fetchall()
    for row in rows:
        if exclude_appointment_id and row["id"] == exclude_appointment_id:
            continue
        existing_min = _to_minutes(row["time_label"])
        if abs(existing_min - req_min) < 15:
            return True
    return False


def compute_slots_for_date(
    conn: sqlite3.Connection,
    *,
    tenant_id: str,
    doctor_id: str,
    branch_id: str,
    date_str: str,
    now_ist: datetime | None = None,
) -> dict[str, Any]:
    target_date, _ = parse_date_time_ist(date_str)
    day_obj = datetime.strptime(target_date, "%Y-%m-%d").date()
    weekday = day_obj.weekday()  # 0=Mon .. 6=Sun

    branch = conn.execute(
        "SELECT * FROM branches WHERE id = ? AND tenant_id = ?",
        (branch_id, tenant_id),
    ).fetchone()
    if not branch:
        raise ApiError(404, "BRANCH_NOT_FOUND", "Branch not found.")

    schedules = conn.execute(
        """
        SELECT * FROM doctor_schedules
        WHERE tenant_id = ? AND doctor_id = ? AND day_of_week = ? AND is_active = 1
        ORDER BY start_time ASC
        """,
        (tenant_id, doctor_id, weekday),
    ).fetchall()

    leave = conn.execute(
        "SELECT 1 FROM doctor_leaves WHERE tenant_id = ? AND doctor_id = ? AND date = ? AND status = 'approved'",
        (tenant_id, doctor_id, target_date),
    ).fetchone()

    active_appts = conn.execute(
        """
        SELECT time_label, status FROM appointments
        WHERE tenant_id = ? AND doctor_id = ? AND date = ? AND status IN ('held', 'confirmed', 'checked_in')
        """,
        (tenant_id, doctor_id, target_date),
    ).fetchall()
    taken_map = {r["time_label"]: r["status"] for r in active_appts}

    ref_now = now_ist.astimezone(IST) if now_ist else datetime.now(IST)
    slots: list[dict[str, str]] = []
    for sched in schedules:
        cur = _to_minutes(sched["start_time"])
        end = _to_minutes(sched["end_time"])
        step = int(sched["slot_minutes"] or 30)
        while cur + step <= end:
            hhmm = _from_minutes(cur)
            slot_dt = datetime.combine(day_obj, time(cur // 60, cur % 60), tzinfo=IST)
            if leave:
                status = "blocked"
            elif slot_dt <= ref_now:
                status = "past"
            elif hhmm in taken_map or any(abs(_to_minutes(t) - cur) < 15 for t in taken_map):
                status = taken_map.get(hhmm, "held")
            else:
                status = "free"
            slots.append({"time_label": hhmm, "iso_ist": slot_dt.isoformat(), "status": status})
            cur += step

    free_slots = [s["time_label"] for s in slots if s["status"] == "free"]
    bookable = branch["status"] == "open" and not leave and len(schedules) > 0
    return {
        "branch_id": branch_id,
        "branch_status": branch["status"],
        "opens_on": branch["opens_on"],
        "date": target_date,
        "weekday": weekday,
        "bookable": bookable,
        "on_leave": bool(leave),
        "slots": slots,
        "free_slots": free_slots,
    }


def generate_ayur_code(conn: sqlite3.Connection, tenant_id: str) -> str:
    for _ in range(10):
        candidate = f"AYUR-{random.randint(1000, 9999)}"
        exists = conn.execute(
            "SELECT 1 FROM appointments WHERE tenant_id = ? AND confirmation_code = ?",
            (tenant_id, candidate),
        ).fetchone()
        if not exists:
            return candidate
    return f"AYUR-{random.randint(10000, 99999)}"
