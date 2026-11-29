from flask import Blueprint, jsonify, render_template, request
 
from db import fetch_all, transaction
from app.auth.decorators import (
    login_required,
    role_required,
    current_facility_id,
)
from app.queues.validators import (
    DEPARTMENTS,
    QUEUE_STATUSES,
    validate_queue_entry,
)
from app.utils import kenya_today, to_json
 
queues_bp = Blueprint("queues", __name__)
 
ACTIVE_STATUSES = ("Waiting", "Called", "In Service")
 
 
# ---------- page ----------
 
@queues_bp.route("/queue")
@login_required
@role_required("receptionist", "clinician")
def queue_page():
    return render_template("queue.html", departments=DEPARTMENTS)
 
 
# ---------- API ----------
 
@queues_bp.route("/api/queue", methods=["GET"])
@login_required
@role_required("receptionist", "clinician")
def list_queue():
    status = request.args.get("status", "Waiting")
    department = request.args.get("department", "all")
 
    if status not in QUEUE_STATUSES + ["active", "all"]:
        return jsonify({"error": "Status is not valid"}), 400
    if department != "all" and department not in DEPARTMENTS:
        return jsonify({"error": "Department is not valid"}), 400
 
    sql = """
        SELECT
            q.queue_entry_id,
            q.queue_number,
            q.department,
            q.status,
            q.appointment_id,
            q.patient_id,
            p.patient_number,
            p.full_name AS patient_name,
            q.issued_at,
            q.called_at,
            q.completed_at
        FROM queue_entries q
        JOIN patients p
          ON p.facility_id = q.facility_id
         AND p.patient_id = q.patient_id
        WHERE q.facility_id = %s
          AND q.queue_date = %s
    """
    params = [current_facility_id(), kenya_today()]
 
    if status == "active":
        sql += " AND q.status IN ('Waiting', 'Called', 'In Service')"
    elif status != "all":
        sql += " AND q.status = %s"
        params.append(status)
 
    if department != "all":
        sql += " AND q.department = %s"
        params.append(department)
 
    sql += " ORDER BY q.issued_at ASC, q.queue_entry_id ASC LIMIT 200"
 
    entries = fetch_all(sql, tuple(params))
    return jsonify([to_json(entry) for entry in entries])
 
 
@queues_bp.route("/api/queue", methods=["POST"])
@login_required
@role_required("receptionist")
def add_to_queue():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send the queue details as JSON"}), 400
 
    clean, errors = validate_queue_entry(data)
    if errors:
        return jsonify({"errors": errors}), 400
 
    facility_id = current_facility_id()
    today = kenya_today()
 
    with transaction() as cur:
        # Lock this facility's row. Two receptionists adding patients at the
        # same moment now take turns, so nobody gets the same queue number.
        cur.execute(
            "SELECT facility_id FROM facilities WHERE facility_id = %s FOR UPDATE",
            (facility_id,),
        )
 
        cur.execute(
                        """
            SELECT patient_number, full_name
            FROM patients
            WHERE patient_id = %s AND facility_id = %s
            """,
            (clean["patient_id"], facility_id),
        )
        patient = cur.fetchone()
        if patient is None:
            return jsonify({"errors": {"patient_id": "Patient not found."}}), 400
 
        if clean["appointment_id"] is not None:
            cur.execute(
                """
                SELECT status
                FROM appointments
                WHERE appointment_id = %s
                  AND facility_id = %s
                  AND patient_id = %s
                """,
                (clean["appointment_id"], facility_id, clean["patient_id"]),
            )
            appointment = cur.fetchone()
            if appointment is None:
                return jsonify({"errors": {"appointment_id": "Appointment not found for this patient."}}), 400
            if appointment["status"] != "Scheduled":
                return jsonify({"errors": {"appointment_id": "Only a Scheduled appointment can be used."}}), 400
 
        cur.execute(
            """
            SELECT 1
            FROM queue_entries
            WHERE facility_id = %s
              AND patient_id = %s
              AND queue_date = %s
              AND status IN ('Waiting', 'Called', 'In Service')
            """,
            (facility_id, clean["patient_id"], today),
        )
        if cur.fetchone() is not None:
            return jsonify({"error": "This patient is already in the queue"}), 409
 
        cur.execute(
            """
            SELECT COALESCE(MAX(queue_number), 0) + 1 AS next_number
            FROM queue_entries
            WHERE facility_id = %s
              AND queue_date = %s
              AND department = %s
            """,
            (facility_id, today, clean["department"]),
        )
        queue_number = cur.fetchone()["next_number"]
 
        cur.execute(
            """
            INSERT INTO queue_entries
                (facility_id, patient_id, appointment_id,
                 queue_number, queue_date, department)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING queue_entry_id, queue_number, queue_date, department,
                      status, appointment_id, patient_id, issued_at
            """,
            (
                facility_id,
                clean["patient_id"],
                                clean["appointment_id"],
                queue_number,
                today,
                clean["department"],
            ),
        )
        entry = cur.fetchone()
 
    entry["patient_number"] = patient["patient_number"]
    entry["patient_name"] = patient["full_name"]
    return jsonify(to_json(entry)), 201
