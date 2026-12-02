from datetime import datetime
 
from db import fetch_all, fetch_one
from app.queues.validators import QUEUE_STATUSES
from app.utils import EAT, kenya_today
 
# Which roles may see which groups of numbers.
PATIENT_FLOW_ROLES = ("admin", "receptionist", "clinician")
STOCK_ROLES = ("admin", "pharmacist")
 
 
def collect_stats(facility_id, role):
    """Count things for ONE facility. Only returns what this role may see."""
    stats = {}
 
    if role in PATIENT_FLOW_ROLES:
        row = fetch_one(
            "SELECT COUNT(*) AS n FROM patients WHERE facility_id = %s",
            (facility_id,),
        )
        stats["total_patients"] = row["n"]
 
        by_status = {status: 0 for status in QUEUE_STATUSES}
        rows = fetch_all(
            """
            SELECT status, COUNT(*) AS n
            FROM queue_entries
            WHERE facility_id = %s AND queue_date = %s
            GROUP BY status
            """,
            (facility_id, kenya_today()),
        )
        for item in rows:
            by_status[item["status"]] = item["n"]
 
        stats["queue_by_status"] = by_status
        stats["waiting_now"] = by_status["Waiting"]
        stats["completed_today"] = by_status["Completed"]
 
        row = fetch_one(
            """
            SELECT COUNT(*) AS n
            FROM appointments
            WHERE facility_id = %s
              AND status = 'Scheduled'
              AND appointment_datetime >= %s
            """,
            (facility_id, datetime.now(EAT)),
        )
        stats["upcoming_appointments"] = row["n"]
 
    if role in STOCK_ROLES:
        row = fetch_one(
            """
            SELECT
                COUNT(*) FILTER (WHERE quantity < reorder_level) AS low_count,
                COUNT(*) FILTER (WHERE quantity = 0) AS out_count
            FROM inventory
            WHERE facility_id = %s
            """,
            (facility_id,),
        )
        stats["low_stock_count"] = row["low_count"]
        stats["out_of_stock_count"] = row["out_count"]
 
    return stats

