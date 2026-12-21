"""Purchase order management routes (E5.2)."""

import datetime
import re

import pymongo
from flask import Blueprint, g, jsonify, request

from auth import require_auth
from db import ensure_po_indexes, get_database
from services.inventory_service import generate_next_po_id

bp = Blueprint("purchase_order_routes", __name__)

# =====================================================================
# E5.2: PURCHASE ORDER MANAGEMENT MODULE
# =====================================================================

VALID_PO_STATUSES = [
    "Draft",
    "Pending Approval",
    "Approved",
    "Rejected",
    "Cancelled",
    "Partially Received",
    "Received"
]



def validate_and_calculate_po_items(db, items_raw, tax_rate_raw=0.18):
    """
    Validate and compute purchase order product lines:
    - items must be a non-empty list of dicts.
    - Each SKU must exist in the catalog products collection.
    - Quantity must be positive integer (> 0).
    - Unit price must be non-negative (>= 0).
    - Line totals and order totals calculated exclusively on backend.
    """
    if not items_raw or not isinstance(items_raw, list):
        return None, None, None, None, "Items must be a non-empty list of product lines."

    validated_items = []
    for idx, item in enumerate(items_raw):
        if not isinstance(item, dict):
            return None, None, None, None, f"Item at index {idx} must be an object."

        sku = str(item.get("sku", "")).strip()
        if not sku:
            return None, None, None, None, f"Item at index {idx} is missing required 'sku'."

        prod = db.products.find_one({"sku": sku})
        if not prod:
            return None, None, None, None, f"Product SKU '{sku}' does not exist in the catalog."

        qty = item.get("quantity")
        if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
            return None, None, None, None, f"Quantity for SKU '{sku}' must be a positive integer greater than zero."

        price_raw = item.get("unit_price")
        if price_raw is None:
            price_val = float(prod.get("price_inr", 0.0))
        else:
            try:
                price_val = float(price_raw)
                if price_val < 0:
                    return None, None, None, None, f"Unit price for SKU '{sku}' cannot be negative."
            except (ValueError, TypeError):
                return None, None, None, None, f"Unit price for SKU '{sku}' must be a valid number."

        line_total = round(qty * price_val, 2)
        validated_items.append({
            "sku": sku,
            "variant_id": prod.get("variant_id", ""),
            "product_name": prod.get("product_name", ""),
            "size": str(item.get("size") or prod.get("size", "")).strip(),
            "colour": str(item.get("colour") or prod.get("colour", "")).strip(),
            "quantity": qty,
            "unit_price": round(price_val, 2),
            "line_total": line_total
        })

    subtotal = round(sum(it["line_total"] for it in validated_items), 2)
    try:
        tax_rate = float(tax_rate_raw) if tax_rate_raw is not None else 0.18
        if tax_rate < 0:
            tax_rate = 0.18
    except (ValueError, TypeError):
        tax_rate = 0.18

    tax_amount = round(subtotal * tax_rate, 2)
    total_amount = round(subtotal + tax_amount, 2)

    return validated_items, subtotal, tax_amount, total_amount, None


@bp.route("/api/purchase-orders", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def list_purchase_orders():
    """
    List purchase orders with optional filtering by status, supplier_id, destination_location_id, or search.
    Authorized for Admin and Warehouse Manager roles.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_po_indexes(db)

    status_filter = request.args.get("status", "").strip()
    supplier_filter = request.args.get("supplier_id", "").strip()
    dest_filter = request.args.get("destination_location_id", "").strip()
    search_query = request.args.get("search", "").strip()

    filter_criteria = {}

    if status_filter and status_filter.lower() != "all":
        if status_filter in VALID_PO_STATUSES:
            filter_criteria["status"] = status_filter
        else:
            return jsonify({
                "error": "Validation Error",
                "message": f"Invalid status filter. Allowed: {', '.join(VALID_PO_STATUSES)}."
            }), 400

    if supplier_filter and supplier_filter.lower() != "all":
        filter_criteria["supplier_id"] = supplier_filter

    if dest_filter and dest_filter.lower() != "all":
        filter_criteria["destination_location_id"] = dest_filter

    if search_query:
        escaped_query = re.escape(search_query)
        search_regex = {"$regex": escaped_query, "$options": "i"}
        filter_criteria["$or"] = [
            {"purchase_order_id": search_regex},
            {"supplier_name": search_regex},
            {"supplier_id": search_regex},
            {"destination_location_name": search_regex},
            {"notes": search_regex}
        ]

    orders = list(db.purchase_orders.find(filter_criteria, {"_id": 0}).sort("created_at", -1))
    return jsonify({
        "success": True,
        "count": len(orders),
        "purchase_orders": orders
    }), 200


@bp.route("/api/purchase-orders/<purchase_order_id>", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_purchase_order_details(purchase_order_id):
    """
    Retrieve single purchase order details by purchase_order_id.
    Authorized for Admin and Warehouse Manager roles.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    po = db.purchase_orders.find_one({"purchase_order_id": purchase_order_id}, {"_id": 0})
    if not po:
        return jsonify({
            "error": "Not Found",
            "message": f"Purchase order '{purchase_order_id}' was not found."
        }), 404

    return jsonify({
        "success": True,
        "purchase_order": po
    }), 200


@bp.route("/api/purchase-orders", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def create_purchase_order():
    """
    Create a new Purchase Order in Draft status.
    Authorized for Admin and Warehouse Manager roles.
    Calculates subtotal, tax, and total strictly on the server.
    Inventory quantities are NOT modified.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_po_indexes(db)

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({
            "error": "Bad Request",
            "message": "Expected JSON payload with purchase order details."
        }), 400

    # 1. Supplier validation
    supplier_id = str(data.get("supplier_id", "")).strip()
    if not supplier_id:
        return jsonify({"error": "Validation Error", "message": "'supplier_id' is required."}), 400

    supplier = db.suppliers.find_one({"supplier_id": supplier_id})
    if not supplier:
        return jsonify({"error": "Validation Error", "message": f"Supplier '{supplier_id}' not found."}), 400

    if supplier.get("status") != "Active":
        return jsonify({
            "error": "Validation Error",
            "message": f"Supplier '{supplier_id}' is inactive. Cannot issue purchase orders to inactive suppliers."
        }), 400

    # 2. Destination warehouse validation
    dest_loc_id = str(data.get("destination_location_id", "")).strip()
    if not dest_loc_id:
        return jsonify({"error": "Validation Error", "message": "'destination_location_id' is required."}), 400

    loc = db.locations.find_one({"location_id": dest_loc_id})
    if not loc:
        return jsonify({"error": "Validation Error", "message": f"Destination location '{dest_loc_id}' not found."}), 400

    if loc.get("location_type") != "Warehouse":
        return jsonify({
            "error": "Validation Error",
            "message": f"Destination location '{dest_loc_id}' is not a warehouse. Purchase orders must be delivered to a warehouse facility."
        }), 400

    # 3. Item validation & server-side totals calculation
    items_raw = data.get("items")
    tax_rate_raw = data.get("tax_rate", 0.18)
    validated_items, subtotal, tax_amount, total_amount, err = validate_and_calculate_po_items(db, items_raw, tax_rate_raw)
    if err:
        return jsonify({"error": "Validation Error", "message": err}), 400

    # 4. Resolve purchase_order_id (allow explicit ID for test isolation, else auto-generate)
    custom_id = str(data.get("purchase_order_id", "")).strip()
    if custom_id:
        if db.purchase_orders.find_one({"purchase_order_id": custom_id}):
            return jsonify({
                "error": "Conflict",
                "message": f"Purchase order with ID '{custom_id}' already exists."
            }), 409
        final_po_id = custom_id
    else:
        final_po_id = generate_next_po_id(db)

    # 5. Metadata and timestamps
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    order_date = str(data.get("order_date", "")).strip() or now_iso[:10]
    expected_delivery = str(data.get("expected_delivery_date", "")).strip() or None
    notes = str(data.get("notes", "")).strip()
    created_by = g.current_user.get("username", "System")

    po_doc = {
        "purchase_order_id": final_po_id,
        "supplier_id": supplier_id,
        "supplier_name": supplier.get("supplier_name", ""),
        "destination_location_id": dest_loc_id,
        "destination_location_name": loc.get("location_name", ""),
        "items": validated_items,
        "subtotal": subtotal,
        "tax_amount": tax_amount,
        "total_amount": total_amount,
        "order_date": order_date,
        "expected_delivery_date": expected_delivery,
        "status": "Draft",
        "notes": notes,
        "created_by": created_by,
        "approved_by": None,
        "approved_at": None,
        "rejection_reason": None,
        "cancelled_by": None,
        "cancelled_at": None,
        "created_at": now_iso,
        "updated_at": now_iso
    }

    try:
        db.purchase_orders.insert_one(po_doc)
    except pymongo.errors.DuplicateKeyError as dup_err:
        return jsonify({"error": "Conflict", "message": f"Duplicate purchase order ID: {str(dup_err)}"}), 409

    po_doc.pop("_id", None)
    return jsonify({
        "success": True,
        "message": f"Purchase order '{final_po_id}' successfully created as Draft.",
        "purchase_order": po_doc
    }), 201


@bp.route("/api/purchase-orders/<purchase_order_id>", methods=["PATCH"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def update_purchase_order(purchase_order_id):
    """
    Update a Draft Purchase Order.
    Only orders in Draft status can be edited.
    Recalculates totals server-side if items are modified.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    po = db.purchase_orders.find_one({"purchase_order_id": purchase_order_id})
    if not po:
        return jsonify({"error": "Not Found", "message": f"Purchase order '{purchase_order_id}' was not found."}), 404

    # Business rule: Only Draft orders can be edited
    if po.get("status") != "Draft":
        return jsonify({
            "error": "Validation Error",
            "message": f"Only Draft purchase orders can be edited. Current status is '{po.get('status')}'."
        }), 400

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Bad Request", "message": "Expected JSON payload with update fields."}), 400

    # Immutable fields protection
    if "purchase_order_id" in data and str(data["purchase_order_id"]).strip() != purchase_order_id:
        return jsonify({"error": "Validation Error", "message": "The 'purchase_order_id' is immutable."}), 400

    update_fields = {}

    # 1. Update supplier
    if "supplier_id" in data:
        new_sup_id = str(data["supplier_id"]).strip()
        new_sup = db.suppliers.find_one({"supplier_id": new_sup_id})
        if not new_sup:
            return jsonify({"error": "Validation Error", "message": f"Supplier '{new_sup_id}' not found."}), 400
        if new_sup.get("status") != "Active":
            return jsonify({"error": "Validation Error", "message": f"Supplier '{new_sup_id}' is inactive."}), 400
        update_fields["supplier_id"] = new_sup_id
        update_fields["supplier_name"] = new_sup.get("supplier_name", "")

    # 2. Update destination warehouse
    if "destination_location_id" in data:
        new_dest_id = str(data["destination_location_id"]).strip()
        loc = db.locations.find_one({"location_id": new_dest_id})
        if not loc:
            return jsonify({"error": "Validation Error", "message": f"Destination location '{new_dest_id}' not found."}), 400
        if loc.get("location_type") != "Warehouse":
            return jsonify({"error": "Validation Error", "message": f"Location '{new_dest_id}' is not a warehouse."}), 400
        update_fields["destination_location_id"] = new_dest_id
        update_fields["destination_location_name"] = loc.get("location_name", "")

    # 3. Update items
    if "items" in data:
        tax_rate_raw = data.get("tax_rate", 0.18)
        val_items, subtotal, tax_amount, total_amount, err = validate_and_calculate_po_items(db, data["items"], tax_rate_raw)
        if err:
            return jsonify({"error": "Validation Error", "message": err}), 400
        update_fields["items"] = val_items
        update_fields["subtotal"] = subtotal
        update_fields["tax_amount"] = tax_amount
        update_fields["total_amount"] = total_amount

    # 4. Optional fields
    if "expected_delivery_date" in data:
        update_fields["expected_delivery_date"] = str(data["expected_delivery_date"]).strip() or None
    if "order_date" in data:
        update_fields["order_date"] = str(data["order_date"]).strip() or po.get("order_date")
    if "notes" in data:
        update_fields["notes"] = str(data["notes"]).strip()

    if not update_fields:
        return jsonify({"error": "Validation Error", "message": "No valid updatable fields provided."}), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    update_fields["updated_at"] = now_iso
    update_fields["updated_by"] = g.current_user.get("username", "Admin")

    db.purchase_orders.update_one({"purchase_order_id": purchase_order_id}, {"$set": update_fields})
    updated_doc = db.purchase_orders.find_one({"purchase_order_id": purchase_order_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Purchase order '{purchase_order_id}' updated successfully.",
        "purchase_order": updated_doc
    }), 200


@bp.route("/api/purchase-orders/<purchase_order_id>/submit", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def submit_purchase_order(purchase_order_id):
    """
    Submit a Draft Purchase Order for approval (Draft -> Pending Approval).
    Authorized for Admin and Warehouse Manager roles.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    po = db.purchase_orders.find_one({"purchase_order_id": purchase_order_id})
    if not po:
        return jsonify({"error": "Not Found", "message": f"Purchase order '{purchase_order_id}' was not found."}), 404

    # Business rule: Only Draft can be submitted
    if po.get("status") != "Draft":
        return jsonify({
            "error": "Validation Error",
            "message": f"Only Draft purchase orders can be submitted for approval. Current status is '{po.get('status')}'."
        }), 400

    # Ensure supplier is still Active
    sup = db.suppliers.find_one({"supplier_id": po.get("supplier_id")})
    if not sup or sup.get("status") != "Active":
        return jsonify({
            "error": "Validation Error",
            "message": f"Cannot submit: Supplier '{po.get('supplier_id')}' is not active."
        }), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.purchase_orders.update_one(
        {"purchase_order_id": purchase_order_id},
        {"$set": {
            "status": "Pending Approval",
            "submitted_by": g.current_user.get("username", "Admin"),
            "submitted_at": now_iso,
            "updated_at": now_iso
        }}
    )

    updated_doc = db.purchase_orders.find_one({"purchase_order_id": purchase_order_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Purchase order '{purchase_order_id}' submitted for approval.",
        "purchase_order": updated_doc
    }), 200


@bp.route("/api/purchase-orders/<purchase_order_id>/approve", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def approve_purchase_order(purchase_order_id):
    """
    Approve a Pending Approval Purchase Order (Pending Approval -> Approved).
    Authorized for Admin and Warehouse Manager roles.
    Prevents duplicate approval.
    Inventory quantities are NOT modified.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    po = db.purchase_orders.find_one({"purchase_order_id": purchase_order_id})
    if not po:
        return jsonify({"error": "Not Found", "message": f"Purchase order '{purchase_order_id}' was not found."}), 404

    # Business rule: Duplicate approval prevention
    if po.get("status") == "Approved":
        return jsonify({
            "error": "Conflict",
            "message": f"Purchase order '{purchase_order_id}' has already been approved."
        }), 409

    # Business rule: Only Pending Approval orders can be approved
    if po.get("status") != "Pending Approval":
        return jsonify({
            "error": "Validation Error",
            "message": f"Only Pending Approval purchase orders can be approved. Current status is '{po.get('status')}'."
        }), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.purchase_orders.update_one(
        {"purchase_order_id": purchase_order_id},
        {"$set": {
            "status": "Approved",
            "approved_by": g.current_user.get("username", "Admin"),
            "approved_at": now_iso,
            "rejection_reason": None,
            "updated_at": now_iso
        }}
    )

    updated_doc = db.purchase_orders.find_one({"purchase_order_id": purchase_order_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Purchase order '{purchase_order_id}' approved successfully.",
        "purchase_order": updated_doc
    }), 200


@bp.route("/api/purchase-orders/<purchase_order_id>/reject", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def reject_purchase_order(purchase_order_id):
    """
    Reject a Pending Approval Purchase Order (Pending Approval -> Rejected).
    Authorized for Admin and Warehouse Manager roles.
    Requires rejection reason.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    po = db.purchase_orders.find_one({"purchase_order_id": purchase_order_id})
    if not po:
        return jsonify({"error": "Not Found", "message": f"Purchase order '{purchase_order_id}' was not found."}), 404

    # Business rule: Only Pending Approval orders can be rejected
    if po.get("status") != "Pending Approval":
        return jsonify({
            "error": "Validation Error",
            "message": f"Only Pending Approval purchase orders can be rejected. Current status is '{po.get('status')}'."
        }), 400

    data = request.get_json(silent=True) or {}
    reason = str(data.get("rejection_reason", "")).strip()
    if not reason:
        return jsonify({
            "error": "Validation Error",
            "message": "A 'rejection_reason' is required to reject a purchase order."
        }), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.purchase_orders.update_one(
        {"purchase_order_id": purchase_order_id},
        {"$set": {
            "status": "Rejected",
            "rejection_reason": reason,
            "rejected_by": g.current_user.get("username", "Admin"),
            "rejected_at": now_iso,
            "updated_at": now_iso
        }}
    )

    updated_doc = db.purchase_orders.find_one({"purchase_order_id": purchase_order_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Purchase order '{purchase_order_id}' rejected.",
        "purchase_order": updated_doc
    }), 200


@bp.route("/api/purchase-orders/<purchase_order_id>/cancel", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def cancel_purchase_order(purchase_order_id):
    """
    Cancel a Purchase Order (Draft, Pending Approval, or Approved -> Cancelled).
    Authorized for Admin and Warehouse Manager roles.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    po = db.purchase_orders.find_one({"purchase_order_id": purchase_order_id})
    if not po:
        return jsonify({"error": "Not Found", "message": f"Purchase order '{purchase_order_id}' was not found."}), 404

    curr_status = po.get("status")
    if curr_status in ["Cancelled", "Received", "Partially Received"]:
        return jsonify({
            "error": "Validation Error",
            "message": f"Cannot cancel purchase order with status '{curr_status}'."
        }), 400

    data = request.get_json(silent=True) or {}
    cancel_reason = str(data.get("reason", "")).strip() or None

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    update_data = {
        "status": "Cancelled",
        "cancelled_by": g.current_user.get("username", "Admin"),
        "cancelled_at": now_iso,
        "updated_at": now_iso
    }
    if cancel_reason:
        update_data["cancellation_reason"] = cancel_reason

    db.purchase_orders.update_one({"purchase_order_id": purchase_order_id}, {"$set": update_data})
    updated_doc = db.purchase_orders.find_one({"purchase_order_id": purchase_order_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Purchase order '{purchase_order_id}' cancelled.",
        "purchase_order": updated_doc
    }), 200
