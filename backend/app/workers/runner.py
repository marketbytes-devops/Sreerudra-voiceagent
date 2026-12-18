"""Standalone Redis worker loop for Sreerudra AI Receptionist."""

import time

from app.core.database import get_connection, init_db
from app.workers.scheduler import (
    pop_job,
    run_appointment_reminders,
    run_cadence_sweep,
    run_daily_management_summary,
    run_feedback_followup,
    run_hold_expiry_reaper,
    run_provider_health_sweep,
    run_sla_escalation_sweep,
    run_treatment_review_reminders,
)


def process_once(job_type: str = "all") -> dict:
    conn = get_connection()
    init_db(conn)
    try:
        result = {}
        if job_type in {"all", "cadence"}:
            result["cadence"] = run_cadence_sweep(conn)
        if job_type in {"all", "reminders"}:
            result["reminders"] = run_appointment_reminders(conn)
            result["treatment_reviews"] = run_treatment_review_reminders(conn)
        if job_type in {"all", "feedback"}:
            result["feedback_followup"] = run_feedback_followup(conn)
        if job_type in {"all", "escalations"}:
            result["sla_escalations"] = run_sla_escalation_sweep(conn)
        if job_type in {"all", "hold_reaper"}:
            result["hold_reaper"] = run_hold_expiry_reaper(conn)
        if job_type in {"all", "health"}:
            result["health"] = run_provider_health_sweep(conn)
        if job_type == "daily_summary":
            result["daily_summary"] = run_daily_management_summary(conn)
        conn.commit()
        return result
    finally:
        conn.close()


def main() -> None:
    print("Sreerudra Redis worker started...")
    while True:
        job = pop_job(timeout=5)
        if job:
            process_once(job.get("type", "all"))
        else:
            time.sleep(5)


if __name__ == "__main__":
    main()
