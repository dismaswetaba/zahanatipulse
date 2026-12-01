MOVEMENT_TYPES = ["received", "issued"]
 
# One movement cannot be bigger than this. It catches typing mistakes
# such as 5000000 instead of 500.
MAX_QUANTITY = 100000
 
 
def whole_number(value):
    """Return value as a whole number of 1 or more, or None if it is not one.
 
    Only real whole numbers are accepted: 5 or "5". Not 5.5, not True, not "abc".
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        number = value
    elif isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
    else:
        return None
    return number if number >= 1 else None
 
 
def validate_movement(data):
    """Check the details sent by the browser.
 
    Returns (clean_values, errors). If errors is not empty, do not save.
    """
    errors = {}
 
    inventory_id = whole_number(data.get("inventory_id"))
    if inventory_id is None:
        errors["inventory_id"] = "Choose a medicine."
 
    movement_type = data.get("movement_type")
    if movement_type not in MOVEMENT_TYPES:
        errors["movement_type"] = "Choose received or issued."
        movement_type = None
 
    quantity = whole_number(data.get("quantity"))
    if quantity is None:
        errors["quantity"] = "Quantity must be a whole number of 1 or more."
    elif quantity > MAX_QUANTITY:
        errors["quantity"] = f"Quantity cannot be more than {MAX_QUANTITY} at once."
        quantity = None
 
    clean = {
        "inventory_id": inventory_id,
        "movement_type": movement_type,
        "quantity": quantity,
    }
    return clean, errors
