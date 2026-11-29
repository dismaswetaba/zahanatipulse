from datetime import datetime, timedelta, timezone
 
# Kenya has no daylight saving, so a fixed +03:00 offset is always correct.
EAT = timezone(timedelta(hours=3))
 
SERVICES = [
    "General Consultation",
    "Follow-up",
    "Antenatal Clinic",
    "Laboratory",
    "Immunization",
    "Pharmacy Review",
]
 
STATUSES = ["Scheduled", "Completed", "Cancelled"]
 
 
def validate_appointment(data):
    """Check the details sent by the browser.
 
    Returns (clean_values, errors). If errors is not empty, do not save.
    """
    errors = {}
 
    patient_id = data.get("patient_id")
    try:
        if isinstance(patient_id, bool):
            raise ValueError
        patient_id = int(patient_id)
        if patient_id < 1:
            raise ValueError
    except (TypeError, ValueError):
        errors["patient_id"] = "Choose a patient."
        patient_id = None
 
    when = data.get("appointment_datetime")
    if not isinstance(when, str) or not when.strip():
        errors["appointment_datetime"] = "Date and time are required."
        when = None
    else:
        try:
            when = datetime.fromisoformat(when.strip())
            if when.tzinfo is None:
                when = when.replace(tzinfo=EAT)
            now = datetime.now(EAT)
            if when <= now:
                errors["appointment_datetime"] = "Choose a time in the future."
            elif when > now + timedelta(days=365):
                errors["appointment_datetime"] = "Choose a date within the next year."
        except ValueError:
            errors["appointment_datetime"] = "Use a valid date and time."
            when = None
 
    service = data.get("service")
    if service not in SERVICES:
        errors["service"] = "Choose a service from the list."
        service = None
 
    clean = {
        "patient_id": patient_id,
        "appointment_datetime": when,
        "service": service,
    }
    return clean, errors

            
