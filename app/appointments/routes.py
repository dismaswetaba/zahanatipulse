from flask import Blueprint, jsonify, render_template, request, session
 
from db import fetch_all, transaction
from app.auth.decorators import (
    login_required,
    role_required,
    current_facility_id,
    current_user_id,
)
from app.appointments.validators import (
    SERVICES,
    STATUSES,
    validate_appointment,
)
from app.utils import to_json
 
appointments_bp = Blueprint("appointments", __name__)
 
# Who may move a Scheduled appointment to which status.
STATUS_CHANGES = {
    "Cancelled": "receptionist",
    "Completed": "clinician",
}
 
 
# ---------- page ----------
 
@appointments_bp.route("/appointments")
@login_required
@role_required("receptionist", "clinician")
def appointments_page():
    return render_template("appointments.html", services=SERVICES)
 
 
# ---------- API ----------
 
@appointments_bp.route("/api/appointments", methods=["GET"])
@login_required
@role_required("receptionist", "clinician")
def list_appointments():
    status = request.args.get("status", "Scheduled")
    if status != "all" and status not in STATUSES:
        return jsonify({"error": "Status must be Scheduled, Completed, Cancelled or all"}), 400
 
    sql = """
        SELECT
            a.appointment_id,
            a.patient_id,
            p.patient_number,
            p.full_name AS patient_name,
            a.appointment_datetime,
            a.service,
            a.status
        FROM appointments a
        JOIN patients p
          ON p.facility_id = a.facility_id
         AND p.patient_id = a.patient_id
        WHERE a.facility_id = %s
    """
    params = [current_facility_id()]
 
    if status != "all":
        sql += " AND a.status = %s"
        params.append(status)
 
    direction = "ASC" if status == "Scheduled" else "DESC"
    sql += f" ORDER BY a.appointment_datetime {direction} LIMIT 100"
 
    appointments = fetch_all(sql, tuple(params))
    return jsonify([to_json(a) for a in appointments])
 
 
@appointments_bp.route("/api/appointments", methods=["POST"])
@login_required
@role_required("receptionist")
def create_appointment():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send the appointment details as JSON"}), 400
 
    clean, errors = validate_appointment(data)
    if errors:
        return jsonify({"errors": errors}), 400
 
    facility_id = current_facility_id()
 
    with transaction() as cur:
        # The patient must belong to THIS facility. The same message is used
        # whether the patient does not exist or belongs to another facility.
        # The lock stops two simultaneous bookings for one patient.
        cur.execute(
            """
            SELECT patient_number, full_name
            FROM patients
            WHERE patient_id = %s AND facility_id = %s
            FOR UPDATE
            """,
            (clean["patient_id"], facility_id),
        )
        patient = cur.fetchone()
        if patient is None:
            return jsonify({"errors": {"patient_id": "Patient not found."}}), 400
 
        cur.execute(
                        """
            SELECT 1
            FROM appointments
            WHERE facility_id = %s
              AND patient_id = %s
              AND appointment_datetime = %s
              AND status = 'Scheduled'
            """,
            (facility_id, clean["patient_id"], clean["appointment_datetime"]),
        )
        if cur.fetchone() is not None:
            return jsonify({"error": "This patient already has an appointment at that time"}), 409
 
        cur.execute(
            """
            INSERT INTO appointments
                (facility_id, patient_id, appointment_datetime,
                 service, created_by)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING appointment_id, patient_id, appointment_datetime,
                      service, status
            """,
            (
                facility_id,
                clean["patient_id"],
                clean["appointment_datetime"],
                clean["service"],
                current_user_id(),
            ),
        )
        appointment = cur.fetchone()
 
    appointment["patient_number"] = patient["patient_number"]
    appointment["patient_name"] = patient["full_name"]
    return jsonify(to_json(appointment)), 201
 
 
@appointments_bp.route("/api/appointments/<int:appointment_id>", methods=["PUT"])
@login_required
@role_required("receptionist", "clinician")
def change_appointment_status(appointment_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send the new status as JSON"}), 400
 
    new_status = data.get("status")
    if new_status not in STATUS_CHANGES:
        return jsonify({"error": "Status must be Cancelled or Completed"}), 400
 
    if session["role"] != STATUS_CHANGES[new_status]:
        return jsonify({"error": "You do not have permission to do this"}), 403
 
    with transaction() as cur:
        cur.execute(
            """
            SELECT status
            FROM appointments
            WHERE appointment_id = %s AND facility_id = %s
            FOR UPDATE
            """,
            (appointment_id, current_facility_id()),
        )
        current = cur.fetchone()
        if current is None:
            return jsonify({"error": "Appointment not found"}), 404
 
        if current["status"] != "Scheduled":
            return jsonify({"error": f"This appointment is already {current['status']}"}), 409
 
        cur.execute(
            """
            UPDATE appointments
            SET status = %s
            WHERE appointment_id = %s AND facility_id = %s
            RETURNING appointment_id, patient_id, appointment_datetime,
                      service, status
            """,
            (new_status, appointment_id, current_facility_id()),
        )
        appointment = cur.fetchone()
 
    return jsonify(to_json(appointment))
