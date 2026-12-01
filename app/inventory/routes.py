from flask import Blueprint, jsonify, render_template, request, session
 
from db import fetch_all, transaction
from app.auth.decorators import (
    login_required,
    role_required,
    current_facility_id,
    current_user_id,
)
from app.inventory.validators import validate_movement, whole_number
from app.utils import to_json
 
inventory_bp = Blueprint("inventory", __name__)
 
 
def add_stock_flags(item):
    """Work out whether an item is low or out of stock."""
    item["low_stock"] = item["quantity"] < item["reorder_level"]
    item["out_of_stock"] = item["quantity"] == 0
    return item
 
 
# ---------- page ----------
 
@inventory_bp.route("/inventory")
@login_required
@role_required("pharmacist")
def inventory_page():
    return render_template("inventory.html")
 
 
# ---------- API ----------
 
@inventory_bp.route("/api/inventory", methods=["GET"])
@login_required
@role_required("pharmacist")
def list_inventory():
    search = request.args.get("search", "").strip()
    low_only = request.args.get("low") == "1"
 
    sql = """
        SELECT
            i.inventory_id,
            i.medicine_id,
            m.name,
            m.strength,
            m.form,
            i.quantity,
            i.reorder_level,
            i.updated_at
        FROM inventory i
        JOIN medicines m ON m.medicine_id = i.medicine_id
        WHERE i.facility_id = %s
        """
    params = [current_facility_id()]
 
    if search:
        sql += " AND m.name ILIKE %s"
        params.append(f"%{search}%")
 
    if low_only:
        sql += " AND i.quantity < i.reorder_level"
 
    sql += " ORDER BY (i.quantity < i.reorder_level) DESC, m.name ASC LIMIT 200"
 
    items = fetch_all(sql, tuple(params))
    return jsonify([to_json(add_stock_flags(item)) for item in items])
 
 
@inventory_bp.route("/api/inventory/movements", methods=["GET"])
@login_required
@role_required("pharmacist")
def list_movements():
    sql = """
        SELECT
            sm.movement_id,
            sm.inventory_id,
            m.name AS medicine_name,
            m.strength,
            sm.movement_type,
            sm.quantity_changed,
            u.full_name AS recorded_by,
            sm.created_at
        FROM stock_movements sm
        JOIN inventory i
          ON i.facility_id = sm.facility_id
         AND i.inventory_id = sm.inventory_id
        JOIN medicines m ON m.medicine_id = i.medicine_id
        JOIN users u
          ON u.facility_id = sm.facility_id
         AND u.user_id = sm.user_id
        WHERE sm.facility_id = %s
    """
    params = [current_facility_id()]
 
    inventory_id = request.args.get("inventory_id")
    if inventory_id is not None:
        inventory_id = whole_number(inventory_id)
        if inventory_id is None:
            return jsonify({"error": "inventory_id is not valid"}), 400
        sql += " AND sm.inventory_id = %s"
        params.append(inventory_id)
 
    sql += " ORDER BY sm.created_at DESC, sm.movement_id DESC LIMIT 50"
 
    movements = fetch_all(sql, tuple(params))
    return jsonify([to_json(movement) for movement in movements])
 
 
@inventory_bp.route("/api/inventory/movements", methods=["POST"])
@login_required
@role_required("pharmacist")
def record_movement():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send the movement details as JSON"}), 400
 
    clean, errors = validate_movement(data)
    if errors:
        return jsonify({"errors": errors}), 400
    facility_id = current_facility_id()
    quantity = clean["quantity"]
 
    # Everything below happens in ONE transaction: the stock level changes
    # and the movement is recorded together, or neither happens.
    with transaction() as cur:
        # Lock this inventory row. A second pharmacist issuing the same
        # medicine at this moment waits here until we have finished.
        cur.execute(
            """
            SELECT quantity, reorder_level
            FROM inventory
            WHERE inventory_id = %s AND facility_id = %s
            FOR UPDATE
            """,
            (clean["inventory_id"], facility_id),
        )
        stock = cur.fetchone()
        if stock is None:
            return jsonify({"error": "Medicine not found in your inventory"}), 404
 
        if clean["movement_type"] == "issued":
            if quantity > stock["quantity"]:
                return jsonify({"error": f"Not enough stock. Only {stock['quantity']} available."}), 409
            new_quantity = stock["quantity"] - quantity
        else:
            new_quantity = stock["quantity"] + quantity
 
        cur.execute(
            """
            UPDATE inventory
            SET quantity = %s, updated_at = NOW()
            WHERE inventory_id = %s AND facility_id = %s
            """,
            (new_quantity, clean["inventory_id"], facility_id),
        )
 
        cur.execute(
            """
            INSERT INTO stock_movements
                (facility_id, inventory_id, user_id,
                 movement_type, quantity_changed)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING movement_id, created_at
            """,
            (
                facility_id,
                clean["inventory_id"],
                current_user_id(),
                clean["movement_type"],
                quantity,
            ),
        )
        movement = cur.fetchone()
 
        cur.execute(
            """
            SELECT m.name, m.strength
            FROM medicines m
            JOIN inventory i ON i.medicine_id = m.medicine_id
            WHERE i.inventory_id = %s AND i.facility_id = %s
            """,
            (clean["inventory_id"], facility_id),
        )
        medicine = cur.fetchone()
    result = {
        "movement_id": movement["movement_id"],
        "inventory_id": clean["inventory_id"],
        "medicine_name": medicine["name"],
        "strength": medicine["strength"],
        "movement_type": clean["movement_type"],
        "quantity_changed": quantity,
        "quantity_after": new_quantity,
        "reorder_level": stock["reorder_level"],
        "low_stock": new_quantity < stock["reorder_level"],
        "recorded_by": session["full_name"],
        "created_at": movement["created_at"],
    }
    return jsonify(to_json(result)), 201
