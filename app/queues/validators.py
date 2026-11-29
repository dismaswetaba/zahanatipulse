DEPARTMENTS = [
    "General",
    "Antenatal",
    "Laboratory",
    "Immunization",
]
 
QUEUE_STATUSES = ["Waiting", "Called", "In Service", "Completed", "Cancelled"]
 
 
def positive_int(value):
    """Return value as a whole number of 1 or more, or None if it is not one."""
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 1 else None
 
 
def validate_queue_entry(data):
    """Check the details sent by the browser.
 
    Returns (clean_values, errors). If errors is not empty, do not save.
    """
    errors = {}
 
    patient_id = positive_int(data.get("patient_id"))
    if patient_id is None:
        errors["patient_id"] = "Choose a patient."
 
    department = data.get("department")
    if department not in DEPARTMENTS:
        errors["department"] = "Choose a department from the list."
        department = None
 
    appointment_id = data.get("appointment_id")
    if appointment_id in (None, ""):
        appointment_id = None
    else:
        appointment_id = positive_int(appointment_id)
        if appointment_id is None:
            errors["appointment_id"] = "The appointment is not valid."
 
    clean = {
        "patient_id": patient_id,
        "department": department,
        "appointment_id": appointment_id,
    }
    return clean, errors
