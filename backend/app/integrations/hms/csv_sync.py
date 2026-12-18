"""Hospital HMS CSV fallback sync helper (morning patient & attendance exchange)."""

import csv
import io
import sqlite3


def ingest_hms_attendance_csv(conn: sqlite3.Connection, tenant_id: str, csv_text: str) -> dict[str, int]:
    reader = csv.DictReader(io.StringIO(csv_text))
    processed = 0
    matched_checked_in = 0
    for row in reader:
        processed += 1
        code = (row.get("confirmation_code") or "").strip().upper()
        status = (row.get("status") or "").strip().lower()
        if not code:
            continue
        if status in {"visited", "checked_in", "attended"}:
            cur = conn.execute(
                "UPDATE appointments SET status = 'checked_in' WHERE tenant_id = ? AND upper(confirmation_code) = ? AND status IN ('confirmed', 'held')",
                (tenant_id, code),
            )
            matched_checked_in += cur.rowcount
    return {"rows_processed": processed, "appointments_checked_in": matched_checked_in}
