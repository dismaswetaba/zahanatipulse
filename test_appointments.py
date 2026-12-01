from datetime import datetime, timedelta, timezone
import random
 
from app import create_app
from db import get_connection
 
app = create_app()
DEMO_PASSWORD = "Demo@1234"
EAT = timezone(timedelta(hours=3))
failures = 0
created_ids = []

 
def login(client, email):
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": DEMO_PASSWORD},
    )
    assert response.status_code == 200, f"Login failed for {email}"
    return client
 
 
def check(label, actual, expected):
    global failures
    ok = actual == expected
    if not ok:
        failures += 1
    print(
        f"{'PASS' if ok else 'FAIL'}  {label}  "
        f"(got {actual}, expected {expected})"
    )
 
def future(days, hour=10, minute=0):
    """A random time in the future, so one run never clashes with another."""
    moment = datetime.now(EAT) + timedelta(days=days)
    moment = moment.replace(
        hour=hour,
        minute=random.randint(0, 59),
        second=random.randint(0, 59),
        microsecond=0,
    )
    return moment.strftime("%Y-%m-%dT%H:%M:%S")

 
 
def cleanup():
    if not created_ids:
        return
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                for appointment_id in created_ids:
                    cur.execute(
                        "DELETE FROM appointments WHERE appointment_id = %s",
                        (appointment_id,),
                    )
    finally:
        conn.close()
 
 
try:
    meru_reception = login(app.test_client(), "reception.meru@zahanatipulse.test")
    meru_clinician = login(app.test_client(), "clinician.meru@zahanatipulse.test")
    meru_pharmacist = login(app.test_client(), "pharmacy.meru@zahanatipulse.test")
    meru_admin = login(app.test_client(), "admin.meru@zahanatipulse.test")
    kisumu_reception = login(app.test_client(), "reception.kisumu@zahanatipulse.test")
    anonymous = app.test_client()
 
    # --- Access control ---
    check("Anonymous -> list", anonymous.get("/api/appointments").status_code, 401)
    check("Pharmacist -> list", meru_pharmacist.get("/api/appointments").status_code, 403)
    check("Admin -> list", meru_admin.get("/api/appointments").status_code, 403)
    check(
        "Clinician cannot book",
        meru_clinician.post("/api/appointments", json={"patient_id": 1, "appointment_datetime": future(10), "service": "Laboratory"}).status_code,
        403,
    )
 
    # --- Booking ---
    when_one = future(10, 9, 30)
    response = meru_reception.post(
        "/api/appointments",
        json={
            "patient_id": "1",
            "appointment_datetime": when_one,
            "service": "General Consultation",
            "facility_id": 2,
            },
    )
    check("Receptionist books an appointment", response.status_code, 201)
    first = response.get_json()
    created_ids.append(first["appointment_id"])
    check("New appointment is Scheduled", first["status"], "Scheduled")
    check("Response includes the patient name", first["patient_name"], "Mary Wanjiru")
 
    response = meru_reception.post(
        "/api/appointments",
        json={"patient_id": 2, "appointment_datetime": future(11, 14, 0), "service": "Laboratory"},
    )
    second = response.get_json()
    created_ids.append(second["appointment_id"])
    check("Second booking works", response.status_code, 201)
 
    # --- Rules ---
    check(
        "Same patient, same time is refused",
        meru_reception.post("/api/appointments", json={"patient_id": 1, "appointment_datetime": when_one, "service": "Follow-up"}).status_code,
        409,
    )
    check(
        "A time in the past is refused",
        meru_reception.post("/api/appointments", json={"patient_id": 1, "appointment_datetime": "2020-01-01T10:00", "service": "Follow-up"}).status_code,
        400,
    )
    check(
        "A date more than a year away is refused",
        meru_reception.post("/api/appointments", json={"patient_id": 1, "appointment_datetime": future(400), "service": "Follow-up"}).status_code,
        400,
    )
    check(
        "Unknown service is refused",
        meru_reception.post("/api/appointments", json={"patient_id": 1, "appointment_datetime": future(12), "service": "Haircut"}).status_code,
        400,
    )
    check(
        "Bad date text is refused",
        meru_reception.post("/api/appointments", json={"patient_id": 1, "appointment_datetime": "tomorrow", "service": "Follow-up"}).status_code,
        400,
    )
    check(
        "Missing patient is refused",
        meru_reception.post("/api/appointments", json={"appointment_datetime": future(12), "service": "Follow-up"}).status_code,
        400,
    )
    check(
        "Kisumu patient cannot be booked by Meru",
        meru_reception.post("/api/appointments", json={"patient_id": 7, "appointment_datetime": future(12), "service": "Follow-up"}).status_code,
        400,
    )
    check(
        "Patient that does not exist is refused",
        meru_reception.post("/api/appointments", json={"patient_id": 99999, "appointment_datetime": future(12), "service": "Follow-up"}).status_code,
        400,
    )
    check(
        "Non-JSON body is refused",
            meru_reception.post("/api/appointments", data="hello", content_type="text/plain").status_code,
        400,
    )
 
    # --- Listing and isolation ---
    meru_ids = [a["appointment_id"] for a in meru_reception.get("/api/appointments").get_json()]
    check("Meru list contains the new appointment", first["appointment_id"] in meru_ids, True)
    kisumu_ids = [a["appointment_id"] for a in kisumu_reception.get("/api/appointments?status=all").get_json()]
    check("Kisumu list does not contain it", first["appointment_id"] in kisumu_ids, False)
    check("Bad status filter is refused", meru_reception.get("/api/appointments?status=banana").status_code, 400)
    check("Clinician can view the list", meru_clinician.get("/api/appointments").status_code, 200)
    scheduled = meru_reception.get("/api/appointments").get_json()
    check("Default list shows only Scheduled", all(a["status"] == "Scheduled" for a in scheduled), True)
    dates = [a["appointment_datetime"] for a in scheduled]
    check("Scheduled list is soonest first", dates == sorted(dates), True)
 
    # --- Changing the status ---
    first_id, second_id = first["appointment_id"], second["appointment_id"]
    check("Kisumu cannot cancel a Meru appointment", kisumu_reception.put(f"/api/appointments/{first_id}", json={"status": "Cancelled"}).status_code, 404)
    check("Clinician cannot cancel", meru_clinician.put(f"/api/appointments/{first_id}", json={"status": "Cancelled"}).status_code, 403)
    check("Receptionist cannot mark completed", meru_reception.put(f"/api/appointments/{first_id}", json={"status": "Completed"}).status_code, 403)
    check("Pharmacist cannot change status", meru_pharmacist.put(f"/api/appointments/{first_id}", json={"status": "Cancelled"}).status_code, 403)
    check("Status cannot go back to Scheduled", meru_reception.put(f"/api/appointments/{first_id}", json={"status": "Scheduled"}).status_code, 400)
    check("Unknown status is refused", meru_reception.put(f"/api/appointments/{first_id}", json={"status": "Banana"}).status_code, 400)
 
    response = meru_clinician.put(f"/api/appointments/{first_id}", json={"status": "Completed"})
    check("Clinician marks it completed", response.status_code, 200)
    check("Status is now Completed", response.get_json()["status"], "Completed")
    check("A completed appointment cannot change again", meru_clinician.put(f"/api/appointments/{first_id}", json={"status": "Completed"}).status_code, 409)
    check("A completed appointment cannot be cancelled", meru_reception.put(f"/api/appointments/{first_id}", json={"status": "Cancelled"}).status_code, 409)
 
    response = meru_reception.put(f"/api/appointments/{second_id}", json={"status": "Cancelled"})
    check("Receptionist cancels the second one", response.status_code, 200)
    check("Cancelled appointment cannot be cancelled again", meru_reception.put(f"/api/appointments/{second_id}", json={"status": "Cancelled"}).status_code, 409)
    check("Missing appointment gives 404", meru_reception.put("/api/appointments/999999", json={"status": "Cancelled"}).status_code, 404)
 
    done = [a["appointment_id"] for a in meru_reception.get("/api/appointments?status=Completed").get_json()]
    check("Completed filter finds it", first_id in done, True)
    cancelled = [a["appointment_id"] for a in meru_reception.get("/api/appointments?status=Cancelled").get_json()]
    check("Cancelled filter finds the other", second_id in cancelled, True)

    # --- Pages ---
    check("Receptionist opens the page", meru_reception.get("/appointments").status_code, 200)
    check("Receptionist sees the booking form", b"Book an appointment" in meru_reception.get("/appointments").data, True)
    check("Clinician opens the page", meru_clinician.get("/appointments").status_code, 200)
    check("Clinician does not see the booking form", b"Book an appointment" in meru_clinician.get("/appointments").data, False)
    check("Pharmacist is blocked from the page", meru_pharmacist.get("/appointments").status_code, 403)
    check("Anonymous is sent to login", anonymous.get("/appointments").status_code, 302)
finally:
    cleanup()
 
print()
print("ALL TESTS PASSED" if failures == 0 else f"{failures} TEST(S) FAILED")
