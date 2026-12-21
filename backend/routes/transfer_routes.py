"""Stock replenishment request and inter-facility transfer routes (E2)."""

import datetime
import re

import pymongo
from flask import Blueprint, g, jsonify, request

from auth import require_auth
from db import get_database
from services.inventory_service import (
    generate_next_request_id,
    generate_next_reservation_id,
    generate_next_transaction_id,
    generate_next_transfer_id,
    sync_low_stock,
)
from utils.helpers import sanitize_doc, sanitize_docs

bp = Blueprint("transfer_routes", __name__)

@bp.route("/api/stock-requests", methods=["GET"])
def get_stock_requests():
    """Get stock replenishment requests with optional status and location filters."""
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    status = request.args.get("status")
    location_id = request.args.get("location_id")
    sku = request.args.get("sku")
    limit = int(request.args.get("limit", 150))

    query = {}
    if status and status != "all":
        query["status"] = {"$regex": f"^{re.escape(status)}$", "$options": "i"}
    if location_id and location_id != "all":
        query["$or"] = [{"from_location_id": location_id}, {"to_location_id": location_id}]
    if sku:
        query["sku"] = sku

    requests = list(db.stock_requests.find(query, {"_id": 0}).sort("request_date", -1).limit(limit))
    return jsonify(sanitize_docs(requests)), 200


@bp.route("/api/stock-requests/<request_id>", methods=["GET"])
def get_single_stock_request(request_id):
    """Get single stock replenishment request by ID."""
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    req_doc = db.stock_requests.find_one({"request_id": request_id}, {"_id": 0})
    if not req_doc:
        return jsonify({"error": "Not Found", "message": f"Stock request '{request_id}' not found."}), 404
    return jsonify(sanitize_doc(req_doc)), 200


@bp.route("/api/stock-requests", methods=["POST"])
@require_auth(allowed_roles=["Store Manager", "Admin"])
def create_stock_request():
    """
    E2 - Create a new stock replenishment request.
    Only Store Managers (or Admins) can initiate requests.
    Validates:
      - Positive integer quantity
      - Valid SKU existing in catalog
      - Distinct source warehouse and destination store
      - Non-empty request/audit reason
    New requests start in 'Pending' status without altering inventory.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Bad Request", "message": "Expected JSON payload"}), 400

    sku = str(data.get("sku", "")).strip()
    from_loc_id = str(data.get("from_location_id", "")).strip()
    to_loc_id = str(data.get("to_location_id", "")).strip()
    priority = str(data.get("priority", "Normal")).strip()
    reason = str(data.get("reason", "")).strip()

    # Verified caller identity and facility scope from JWT token
    caller = g.current_user
    caller_role = caller.get("role")
    caller_facility = caller.get("facility_id", "all")

    if caller_role != "Admin" and caller_facility != "all":
        if to_loc_id != caller_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Facility scope mismatch: Store Manager at '{caller_facility}' cannot create stock request for destination store '{to_loc_id}'."
            }), 403

    requested_by = caller.get("username", "Store Manager")

    # Strict validations
    if not sku:
        return jsonify({"error": "Validation Error", "message": "SKU identifier is strictly required."}), 400
    if not from_loc_id:
        return jsonify({"error": "Validation Error", "message": "Source warehouse identifier (from_location_id) is strictly required."}), 400
    if not to_loc_id:
        return jsonify({"error": "Validation Error", "message": "Destination store identifier (to_location_id) is strictly required."}), 400
    if from_loc_id == to_loc_id:
        return jsonify({"error": "Validation Error", "message": "Source facility and destination facility cannot be identical."}), 400
    if not reason:
        return jsonify({"error": "Validation Error", "message": "Request / audit reason is strictly required."}), 400

    try:
        qty_val = data.get("requested_quantity") if "requested_quantity" in data else data.get("quantity", 0)
        requested_qty = int(qty_val)
        if requested_qty <= 0:
            return jsonify({"error": "Validation Error", "message": "requested_quantity must be a positive integer greater than zero."}), 400
    except (ValueError, TypeError):
        return jsonify({"error": "Validation Error", "message": "requested_quantity must be a valid integer."}), 400

    # Verify SKU exists
    prod = db.products.find_one({"sku": sku})
    if not prod:
        return jsonify({"error": "Not Found", "message": f"SKU '{sku}' was not found in the product catalog."}), 404

    # Verify Locations
    from_loc = db.locations.find_one({"location_id": from_loc_id})
    if not from_loc:
        return jsonify({"error": "Not Found", "message": f"Source facility '{from_loc_id}' was not found."}), 404

    to_loc = db.locations.find_one({"location_id": to_loc_id})
    if not to_loc:
        return jsonify({"error": "Not Found", "message": f"Destination facility '{to_loc_id}' was not found."}), 404

    # Normalize Priority
    p_norm = priority.capitalize()
    if p_norm not in ["Low", "Normal", "High", "Urgent"]:
        p_norm = "Normal"

    # Calculate available stock at source warehouse
    source_inv = db.inventory.find_one({"sku": sku, "location_id": from_loc_id})
    avail_at_request = 0
    if source_inv:
        avail_at_request = max(0, int(source_inv.get("quantity_on_hand", 0)) - int(source_inv.get("reserved_quantity", 0)))

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    req_id = generate_next_request_id(db)
    request_doc = {
        "request_id": req_id,
        "sku": sku,
        "from_location_id": from_loc_id,
        "from_location": from_loc.get("location_name", from_loc_id),
        "to_location_id": to_loc_id,
        "to_location": to_loc.get("location_name", to_loc_id),
        "requested_quantity": requested_qty,
        "available_at_request": avail_at_request,
        "priority": p_norm,
        "status": "Pending",
        "requested_by": requested_by,
        "request_date": now_iso,
        "reason": reason
    }

    try:
        db.stock_requests.insert_one(request_doc)
    except pymongo.errors.DuplicateKeyError:
        req_id = generate_next_request_id(db)
        request_doc["request_id"] = req_id
        db.stock_requests.insert_one(request_doc)

    return jsonify({
        "success": True,
        "message": f"Stock request {req_id} successfully created with status 'Pending'.",
        "request": sanitize_doc(request_doc)
    }), 201


@bp.route("/api/stock-requests/<request_id>/approve", methods=["POST"])
@bp.route("/api/stock-requests/approve", methods=["POST"])
@require_auth(allowed_roles=["Warehouse Manager", "Admin"])
def approve_stock_request(request_id=None):
    """
    E2 - Approve and reserve a pending stock request.
    Only Warehouse Managers (or Admins) can approve requests.
    Validates:
      - Request exists and status is strictly 'Pending'
      - Available stock (quantity_on_hand - reserved_quantity) >= requested_quantity
    Guarantees:
      - Atomic reservation update with $expr precondition
      - Exactly one reservation record created
      - Audit transaction logged with type 'Reservation'
      - ACID transaction support with safe compensation rollback
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    data = request.get_json(silent=True) or {}
    req_id = request_id or data.get("request_id")
    if not req_id:
        return jsonify({"error": "Bad Request", "message": "request_id is required"}), 400

    req_doc = db.stock_requests.find_one({"request_id": req_id})
    if not req_doc:
        return jsonify({"error": "Not Found", "message": f"Stock request '{req_id}' was not found."}), 404

    # Verified caller identity and facility scope from JWT token
    caller = g.current_user
    caller_role = caller.get("role")
    caller_facility = caller.get("facility_id", "all")

    from_loc = req_doc["from_location_id"]
    if caller_role != "Admin" and caller_facility != "all":
        if from_loc != caller_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Facility scope mismatch: Warehouse Manager at '{caller_facility}' cannot approve requests from source warehouse '{from_loc}'."
            }), 403

    approved_by = caller.get("username", "Warehouse Manager")

    # Strict status validation
    if req_doc.get("status") != "Pending":
        return jsonify({
            "error": "Invalid Status Transition",
            "message": f"Cannot approve request '{req_id}' with status '{req_doc.get('status')}'. Only Pending requests can be approved."
        }), 409

    # Prevent duplicate active reservations
    existing_res = db.reservations.find_one({"request_id": req_id, "status": "Active"})
    if existing_res:
        return jsonify({
            "error": "Duplicate Reservation",
            "message": f"Active reservation '{existing_res.get('reservation_id')}' already exists for request '{req_id}'."
        }), 409

    sku = req_doc["sku"]
    from_loc = req_doc["from_location_id"]
    qty = int(req_doc["requested_quantity"])

    inv = db.inventory.find_one({"sku": sku, "location_id": from_loc})
    if not inv:
        return jsonify({
            "error": "Not Found",
            "message": f"Inventory record for SKU '{sku}' at source facility '{from_loc}' not found."
        }), 404

    qoh = int(inv.get("quantity_on_hand", 0))
    reserved = int(inv.get("reserved_quantity", 0))
    available = qoh - reserved

    if available < qty:
        return jsonify({
            "error": "Insufficient Stock",
            "message": f"Insufficient available stock at source warehouse: requested {qty} units, but available stock is only {available} (on-hand: {qoh}, reserved: {reserved})."
        }), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    client = db.client

    inv_atomic_filter = {
        "sku": sku,
        "location_id": from_loc,
        "$expr": {
            "$gte": [
                {"$subtract": ["$quantity_on_hand", "$reserved_quantity"]},
                qty
            ]
        }
    }

    try:
        with client.start_session() as session:
            with session.start_transaction():
                # Step 1: Atomically update request status
                up_req = db.stock_requests.update_one(
                    {"request_id": req_id, "status": "Pending"},
                    {
                        "$set": {
                            "status": "Approved",
                            "approved_by": approved_by,
                            "approval_date": now_iso
                        }
                    },
                    session=session
                )
                if up_req.modified_count == 0:
                    session.abort_transaction()
                    return jsonify({
                        "error": "Concurrency Conflict",
                        "message": "Stock request has already been approved, rejected, or modified by a concurrent operation."
                    }), 409

                # Step 2: Atomically reserve inventory
                up_inv = db.inventory.update_one(
                    inv_atomic_filter,
                    {
                        "$inc": {"reserved_quantity": qty},
                        "$set": {"last_updated": now_iso}
                    },
                    session=session
                )
                if up_inv.modified_count == 0:
                    raise pymongo.errors.OperationFailure("Atomic stock reservation failed due to concurrent depletion.")

                # Step 3: Insert reservation
                res_id = generate_next_reservation_id(db, session=session)
                res_doc = {
                    "reservation_id": res_id,
                    "request_id": req_id,
                    "sku": sku,
                    "warehouse_id": from_loc,
                    "reserved_quantity": qty,
                    "status": "Active",
                    "reserved_date": now_iso
                }
                db.reservations.insert_one(res_doc, session=session)

                db.stock_requests.update_one(
                    {"request_id": req_id},
                    {"$set": {"reservation_id": res_id}},
                    session=session
                )

                # Step 4: Insert audit transaction
                txn_id = generate_next_transaction_id(db, session=session)
                audit_doc = {
                    "transaction_id": txn_id,
                    "timestamp": now_iso,
                    "sku": sku,
                    "variant_id": inv.get("variant_id"),
                    "location_id": from_loc,
                    "location_name": inv.get("location_name", req_doc.get("from_location")),
                    "transaction_type": "Reservation",
                    "quantity_change": qty,
                    "reference_id": req_id,
                    "performed_by": approved_by,
                    "reason": f"Stock reserved for request {req_id}"
                }
                db.transactions.insert_one(audit_doc, session=session)

                # Step 5: Sync low stock
                sync_low_stock(db, sku, from_loc, session=session)

        updated_req = db.stock_requests.find_one({"request_id": req_id}, {"_id": 0})
        return jsonify({
            "success": True,
            "message": f"Stock request {req_id} approved and {qty} units reserved at {inv.get('location_name')}.",
            "request": sanitize_doc(updated_req),
            "reservation": sanitize_doc(res_doc),
            "transaction": sanitize_doc(audit_doc)
        }), 200

    except (pymongo.errors.OperationFailure, pymongo.errors.InvalidOperation):
        # Fallback with safe compensation
        up_req = db.stock_requests.update_one(
            {"request_id": req_id, "status": "Pending"},
            {
                "$set": {
                    "status": "Approved",
                    "approved_by": approved_by,
                    "approval_date": now_iso
                }
            }
        )
        if up_req.modified_count == 0:
            return jsonify({
                "error": "Concurrency Conflict",
                "message": "Stock request has already been approved, rejected, or modified by a concurrent operation."
            }), 409

        up_inv = db.inventory.update_one(
            inv_atomic_filter,
            {
                "$inc": {"reserved_quantity": qty},
                "$set": {"last_updated": now_iso}
            }
        )
        if up_inv.modified_count == 0:
            db.stock_requests.update_one(
                {"request_id": req_id},
                {"$set": {"status": "Pending"}, "$unset": {"approved_by": "", "approval_date": ""}}
            )
            return jsonify({
                "error": "Concurrency Conflict",
                "message": "Insufficient available stock or concurrent modification conflict."
            }), 409

        res_id = generate_next_reservation_id(db)
        res_doc = {
            "reservation_id": res_id,
            "request_id": req_id,
            "sku": sku,
            "warehouse_id": from_loc,
            "reserved_quantity": qty,
            "status": "Active",
            "reserved_date": now_iso
        }
        try:
            db.reservations.insert_one(res_doc)
            db.stock_requests.update_one({"request_id": req_id}, {"$set": {"reservation_id": res_id}})
        except Exception as res_err:
            db.inventory.update_one(
                {"sku": sku, "location_id": from_loc},
                {"$inc": {"reserved_quantity": -qty}}
            )
            db.stock_requests.update_one(
                {"request_id": req_id},
                {"$set": {"status": "Pending"}, "$unset": {"approved_by": "", "approval_date": ""}}
            )
            return jsonify({"error": "Database Error", "message": f"Failed to record reservation: {str(res_err)}"}), 500

        txn_id = generate_next_transaction_id(db)
        audit_doc = {
            "transaction_id": txn_id,
            "timestamp": now_iso,
            "sku": sku,
            "variant_id": inv.get("variant_id"),
            "location_id": from_loc,
            "location_name": inv.get("location_name", req_doc.get("from_location")),
            "transaction_type": "Reservation",
            "quantity_change": qty,
            "reference_id": req_id,
            "performed_by": approved_by,
            "reason": f"Stock reserved for request {req_id}"
        }
        try:
            db.transactions.insert_one(audit_doc)
        except Exception as tx_err:
            db.reservations.delete_one({"reservation_id": res_id})
            db.inventory.update_one(
                {"sku": sku, "location_id": from_loc},
                {"$inc": {"reserved_quantity": -qty}}
            )
            db.stock_requests.update_one(
                {"request_id": req_id},
                {"$set": {"status": "Pending"}, "$unset": {"approved_by": "", "approval_date": "", "reservation_id": ""}}
            )
            return jsonify({"error": "Database Error", "message": f"Failed to log audit transaction: {str(tx_err)}"}), 500

        sync_low_stock(db, sku, from_loc)
        updated_req = db.stock_requests.find_one({"request_id": req_id}, {"_id": 0})
        return jsonify({
            "success": True,
            "message": f"Stock request {req_id} approved and {qty} units reserved at {inv.get('location_name')} (standalone mode).",
            "request": sanitize_doc(updated_req),
            "reservation": sanitize_doc(res_doc),
            "transaction": sanitize_doc(audit_doc)
        }), 200


@bp.route("/api/stock-requests/<request_id>/reject", methods=["POST"])
@bp.route("/api/stock-requests/reject", methods=["POST"])
@require_auth(allowed_roles=["Warehouse Manager", "Admin"])
def reject_stock_request(request_id=None):
    """
    E2 - Reject a pending stock request with a required reason.
    Only Warehouse Managers (or Admins) can reject requests.
    Validates:
      - Request exists and status is strictly 'Pending'
      - Non-empty rejection reason
    Does not modify inventory or reservations.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    data = request.get_json(silent=True) or {}
    req_id = request_id or data.get("request_id")
    if not req_id:
        return jsonify({"error": "Bad Request", "message": "request_id is required"}), 400

    reason = str(data.get("reason", "")).strip()
    if not reason:
        return jsonify({"error": "Validation Error", "message": "Rejection reason is strictly required."}), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    req_doc = db.stock_requests.find_one({"request_id": req_id})
    if not req_doc:
        return jsonify({"error": "Not Found", "message": f"Stock request '{req_id}' was not found."}), 404

    # Verified caller identity and facility scope from JWT token
    caller = g.current_user
    caller_role = caller.get("role")
    caller_facility = caller.get("facility_id", "all")

    from_loc = req_doc.get("from_location_id")
    if caller_role != "Admin" and caller_facility != "all":
        if from_loc != caller_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Facility scope mismatch: Warehouse Manager at '{caller_facility}' cannot reject requests from source warehouse '{from_loc}'."
            }), 403

    rejected_by = caller.get("username", "Warehouse Manager")

    if req_doc.get("status") != "Pending":
        return jsonify({
            "error": "Invalid Status Transition",
            "message": f"Cannot reject request '{req_id}' with status '{req_doc.get('status')}'. Only Pending requests can be rejected."
        }), 409

    up_res = db.stock_requests.update_one(
        {"request_id": req_id, "status": "Pending"},
        {
            "$set": {
                "status": "Rejected",
                "rejection_reason": reason,
                "rejected_by": rejected_by,
                "rejection_date": now_iso
            }
        }
    )
    if up_res.modified_count == 0:
        return jsonify({
            "error": "Concurrency Conflict",
            "message": "Stock request was already approved, rejected, or modified by a concurrent operation."
        }), 409

    updated_req = db.stock_requests.find_one({"request_id": req_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Stock request {req_id} rejected.",
        "request": sanitize_doc(updated_req)
    }), 200


@bp.route("/api/stock-requests/<request_id>/dispatch", methods=["POST"])
@bp.route("/api/transfers/dispatch", methods=["POST"])
@require_auth(allowed_roles=["Warehouse Manager", "Admin"])
def dispatch_stock_request(request_id=None):
    """
    E2 - Dispatch an approved stock request and generate transfer manifest.
    Only Warehouse Managers (or Admins) can dispatch requests.
    Validates:
      - Request exists and status is 'Approved' (or 'Reserved')
      - Valid active reservation exists for the request
      - Prevents duplicate dispatches
      - Deducts physical stock on hand from source warehouse
      - Inserts linked transfer manifest with status 'Dispatched'
      - Records 'Transfer Out' transaction in audit ledger
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    data = request.get_json(silent=True) or {}
    req_id = request_id or data.get("request_id")
    if not req_id:
        return jsonify({"error": "Bad Request", "message": "request_id is required"}), 400

    carrier = str(data.get("carrier", "Velox Fashion Express Logistics")).strip()
    tracking_number = str(data.get("tracking_number", "")).strip()

    req_doc = db.stock_requests.find_one({"request_id": req_id})
    if not req_doc:
        return jsonify({"error": "Not Found", "message": f"Stock request '{req_id}' was not found."}), 404

    # Verified caller identity and facility scope from JWT token
    caller = g.current_user
    caller_role = caller.get("role")
    caller_facility = caller.get("facility_id", "all")

    from_loc = req_doc["from_location_id"]
    if caller_role != "Admin" and caller_facility != "all":
        if from_loc != caller_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Facility scope mismatch: Warehouse Manager at '{caller_facility}' cannot dispatch requests from source warehouse '{from_loc}'."
            }), 403

    dispatched_by = caller.get("username", "Warehouse Manager")

    current_status = req_doc.get("status")
    if current_status == "Dispatched":
        return jsonify({
            "error": "Duplicate Dispatch",
            "message": f"Duplicate dispatch rejected: Request '{req_id}' has already been dispatched."
        }), 409
    if current_status == "Received":
        return jsonify({
            "error": "Invalid Status Transition",
            "message": f"Cannot dispatch: Request '{req_id}' has already been received."
        }), 409
    if current_status == "Pending":
        return jsonify({
            "error": "Invalid Status Transition",
            "message": f"Cannot dispatch a Pending request. Request must be approved and stock reserved first."
        }), 400
    if current_status not in ["Approved", "Reserved"]:
        return jsonify({
            "error": "Invalid Status Transition",
            "message": f"Cannot dispatch request '{req_id}' with status '{current_status}'."
        }), 400

    active_res = db.reservations.find_one({"request_id": req_id, "status": "Active"})
    if not active_res:
        return jsonify({
            "error": "Reservation Missing",
            "message": f"Cannot dispatch: No active reservation found for request '{req_id}'."
        }), 409

    existing_trf = db.transfers.find_one({"request_id": req_id})
    if existing_trf:
        return jsonify({
            "error": "Duplicate Transfer",
            "message": f"A transfer manifest ({existing_trf.get('transfer_id')}) already exists for request '{req_id}'."
        }), 409

    sku = req_doc["sku"]
    from_loc = req_doc["from_location_id"]
    to_loc = req_doc["to_location_id"]
    qty = int(req_doc["requested_quantity"])

    inv = db.inventory.find_one({"sku": sku, "location_id": from_loc})
    if not inv or int(inv.get("quantity_on_hand", 0)) < qty:
        return jsonify({
            "error": "Insufficient Stock",
            "message": f"Insufficient physical stock on hand at source facility for dispatch (required: {qty})."
        }), 409

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    client = db.client

    try:
        with client.start_session() as session:
            with session.start_transaction():
                trf_id = generate_next_transfer_id(db, session=session)
                tracking = tracking_number or f"VLX-{trf_id}-TRF"

                # 1. Update stock request status to Dispatched
                up_req = db.stock_requests.update_one(
                    {"request_id": req_id, "status": {"$in": ["Approved", "Reserved"]}},
                    {
                        "$set": {
                            "status": "Dispatched",
                            "dispatched_by": dispatched_by,
                            "dispatch_date": now_iso,
                            "transfer_id": trf_id
                        }
                    },
                    session=session
                )
                if up_req.modified_count == 0:
                    session.abort_transaction()
                    return jsonify({
                        "error": "Concurrency Conflict",
                        "message": "Stock request has already been dispatched or modified concurrently."
                    }), 409

                # 2. Deduct physical stock on hand and reserved stock from warehouse inventory
                reserved_deduct = min(qty, int(inv.get("reserved_quantity", qty)))
                inv_res = db.inventory.update_one(
                    {
                        "sku": sku,
                        "location_id": from_loc,
                        "quantity_on_hand": {"$gte": qty},
                        "reserved_quantity": {"$gte": reserved_deduct}
                    },
                    {
                        "$inc": {
                            "quantity_on_hand": -qty,
                            "reserved_quantity": -reserved_deduct
                        },
                        "$set": {"last_updated": now_iso}
                    },
                    session=session
                )
                if inv_res.modified_count == 0:
                    raise pymongo.errors.OperationFailure("Atomic stock deduction failed due to insufficient physical stock.")

                # 3. Create transfer document
                trf_doc = {
                    "transfer_id": trf_id,
                    "request_id": req_id,
                    "sku": sku,
                    "from_location_id": from_loc,
                    "to_location_id": to_loc,
                    "quantity": qty,
                    "status": "Dispatched",
                    "dispatch_date": now_iso,
                    "receive_date": None,
                    "carrier": carrier,
                    "tracking_number": tracking,
                    "dispatched_by": dispatched_by
                }
                db.transfers.insert_one(trf_doc, session=session)

                # 4. Insert audit ledger transaction
                txn_id = generate_next_transaction_id(db, session=session)
                audit_doc = {
                    "transaction_id": txn_id,
                    "timestamp": now_iso,
                    "sku": sku,
                    "variant_id": inv.get("variant_id"),
                    "location_id": from_loc,
                    "location_name": inv.get("location_name", req_doc.get("from_location")),
                    "transaction_type": "Transfer Out",
                    "quantity_change": -qty,
                    "reference_id": trf_id,
                    "performed_by": dispatched_by,
                    "reason": f"Dispatched cargo for request {req_id} (Transfer {trf_id})"
                }
                db.transactions.insert_one(audit_doc, session=session)

                # 5. Sync low stock
                sync_low_stock(db, sku, from_loc, session=session)

        updated_req = db.stock_requests.find_one({"request_id": req_id}, {"_id": 0})
        return jsonify({
            "success": True,
            "message": f"Stock request {req_id} dispatched under Transfer {trf_id}.",
            "request": sanitize_doc(updated_req),
            "transfer": sanitize_doc(trf_doc),
            "transaction": sanitize_doc(audit_doc)
        }), 200

    except (pymongo.errors.OperationFailure, pymongo.errors.InvalidOperation):
        # Fallback with safe compensation
        trf_id = generate_next_transfer_id(db)
        tracking = tracking_number or f"VLX-{trf_id}-TRF"

        up_req = db.stock_requests.update_one(
            {"request_id": req_id, "status": {"$in": ["Approved", "Reserved"]}},
            {
                "$set": {
                    "status": "Dispatched",
                    "dispatched_by": dispatched_by,
                    "dispatch_date": now_iso,
                    "transfer_id": trf_id
                }
            }
        )
        if up_req.modified_count == 0:
            return jsonify({
                "error": "Concurrency Conflict",
                "message": "Stock request has already been dispatched or modified concurrently."
            }), 409

        reserved_deduct = min(qty, int(inv.get("reserved_quantity", qty)))
        inv_res = db.inventory.update_one(
            {
                "sku": sku,
                "location_id": from_loc,
                "quantity_on_hand": {"$gte": qty},
                "reserved_quantity": {"$gte": reserved_deduct}
            },
            {
                "$inc": {
                    "quantity_on_hand": -qty,
                    "reserved_quantity": -reserved_deduct
                },
                "$set": {"last_updated": now_iso}
            }
        )
        if inv_res.modified_count == 0:
            db.stock_requests.update_one(
                {"request_id": req_id},
                {"$set": {"status": current_status}, "$unset": {"dispatched_by": "", "dispatch_date": "", "transfer_id": ""}}
            )
            return jsonify({
                "error": "Concurrency Conflict",
                "message": "Insufficient stock on hand at source warehouse."
            }), 409

        trf_doc = {
            "transfer_id": trf_id,
            "request_id": req_id,
            "sku": sku,
            "from_location_id": from_loc,
            "to_location_id": to_loc,
            "quantity": qty,
            "status": "Dispatched",
            "dispatch_date": now_iso,
            "receive_date": None,
            "carrier": carrier,
            "tracking_number": tracking,
            "dispatched_by": dispatched_by
        }
        try:
            db.transfers.insert_one(trf_doc)
        except Exception as trf_err:
            db.inventory.update_one(
                {"sku": sku, "location_id": from_loc},
                {"$inc": {"quantity_on_hand": qty, "reserved_quantity": reserved_deduct}}
            )
            db.stock_requests.update_one(
                {"request_id": req_id},
                {"$set": {"status": current_status}, "$unset": {"dispatched_by": "", "dispatch_date": "", "transfer_id": ""}}
            )
            return jsonify({"error": "Database Error", "message": f"Failed to record transfer: {str(trf_err)}"}), 500

        txn_id = generate_next_transaction_id(db)
        audit_doc = {
            "transaction_id": txn_id,
            "timestamp": now_iso,
            "sku": sku,
            "variant_id": inv.get("variant_id"),
            "location_id": from_loc,
            "location_name": inv.get("location_name", req_doc.get("from_location")),
            "transaction_type": "Transfer Out",
            "quantity_change": -qty,
            "reference_id": trf_id,
            "performed_by": dispatched_by,
            "reason": f"Dispatched cargo for request {req_id} (Transfer {trf_id})"
        }
        try:
            db.transactions.insert_one(audit_doc)
        except Exception as tx_err:
            db.transfers.delete_one({"transfer_id": trf_id})
            db.inventory.update_one(
                {"sku": sku, "location_id": from_loc},
                {"$inc": {"quantity_on_hand": qty, "reserved_quantity": reserved_deduct}}
            )
            db.stock_requests.update_one(
                {"request_id": req_id},
                {"$set": {"status": current_status}, "$unset": {"dispatched_by": "", "dispatch_date": "", "transfer_id": ""}}
            )
            return jsonify({"error": "Database Error", "message": f"Failed to log audit transaction: {str(tx_err)}"}), 500

        sync_low_stock(db, sku, from_loc)
        updated_req = db.stock_requests.find_one({"request_id": req_id}, {"_id": 0})
        return jsonify({
            "success": True,
            "message": f"Stock request {req_id} dispatched under Transfer {trf_id} (standalone mode).",
            "request": sanitize_doc(updated_req),
            "transfer": sanitize_doc(trf_doc),
            "transaction": sanitize_doc(audit_doc)
        }), 200


@bp.route("/api/transfers", methods=["GET"])
def get_transfers():
    """Get inter-facility stock transfers with optional status, request, and location filters."""
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    status = request.args.get("status")
    location_id = request.args.get("location_id")
    request_id = request.args.get("request_id")
    sku = request.args.get("sku")
    limit = int(request.args.get("limit", 150))

    query = {}
    if status and status != "all":
        query["status"] = {"$regex": f"^{re.escape(status)}$", "$options": "i"}
    if location_id and location_id != "all":
        query["$or"] = [{"from_location_id": location_id}, {"to_location_id": location_id}]
    if request_id:
        query["request_id"] = request_id
    if sku:
        query["sku"] = sku

    transfers = list(db.transfers.find(query, {"_id": 0}).sort("dispatch_date", -1).limit(limit))
    return jsonify(sanitize_docs(transfers)), 200


@bp.route("/api/transfers/<transfer_id>", methods=["GET"])
def get_single_transfer(transfer_id):
    """Get single transfer manifest by ID."""
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    trf_doc = db.transfers.find_one({"transfer_id": transfer_id}, {"_id": 0})
    if not trf_doc:
        return jsonify({"error": "Not Found", "message": f"Transfer '{transfer_id}' not found."}), 404
    return jsonify(sanitize_doc(trf_doc)), 200


@bp.route("/api/transfers/<transfer_id>/receive", methods=["POST"])
@bp.route("/api/transfers/receive", methods=["POST"])
@bp.route("/api/stock-requests/<request_id>/receive", methods=["POST"])
@require_auth(allowed_roles=["Store Manager", "Admin", "Warehouse Manager"])
def receive_transfer(transfer_id=None, request_id=None):
    """
    E2 - Receive an in-transit transfer manifest at destination store.
    Only Store Managers (or Admins / Warehouse Managers) can receive transfers.
    Validates:
      - Transfer exists and status is strictly 'Dispatched'
      - Prevents repeated receipt processing
      - Atomically increments destination inventory
      - Closes linked reservation to 'Released'
      - Marks transfer and linked stock request as 'Received'
      - Records 'Transfer In' transaction in audit ledger
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    data = request.get_json(silent=True) or {}
    trf_id = transfer_id or data.get("transfer_id")
    req_id = request_id or data.get("request_id")

    trf_doc = None
    if trf_id:
        trf_doc = db.transfers.find_one({"transfer_id": trf_id})
    elif req_id:
        trf_doc = db.transfers.find_one({"request_id": req_id})
        if trf_doc:
            trf_id = trf_doc["transfer_id"]

    if not trf_doc:
        id_display = trf_id or req_id or "unknown"
        return jsonify({"error": "Not Found", "message": f"Transfer manifest for '{id_display}' was not found."}), 404

    # Verified caller identity and facility scope from JWT token
    caller = g.current_user
    caller_role = caller.get("role")
    caller_facility = caller.get("facility_id", "all")

    to_loc = trf_doc["to_location_id"]
    if caller_role != "Admin" and caller_facility != "all":
        if to_loc != caller_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Facility scope mismatch: User restricted to facility '{caller_facility}' cannot receive transfers at destination facility '{to_loc}'."
            }), 403

    received_by = caller.get("username", "Store Manager")

    current_status = trf_doc.get("status")
    if current_status == "Received":
        return jsonify({
            "error": "Duplicate Receipt",
            "message": f"Repeated receipt processing rejected: Transfer '{trf_doc.get('transfer_id')}' has already been received."
        }), 409
    if current_status != "Dispatched":
        return jsonify({
            "error": "Invalid Status Transition",
            "message": f"Cannot receive transfer '{trf_doc.get('transfer_id')}' with status '{current_status}'. Only Dispatched transfers can be received."
        }), 400

    sku = trf_doc["sku"]
    to_loc = trf_doc["to_location_id"]
    qty = int(trf_doc["quantity"])
    linked_req_id = trf_doc.get("request_id")
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    client = db.client

    try:
        with client.start_session() as session:
            with session.start_transaction():
                # 1. Update transfer to Received
                up_trf = db.transfers.update_one(
                    {"transfer_id": trf_doc["transfer_id"], "status": "Dispatched"},
                    {
                        "$set": {
                            "status": "Received",
                            "receive_date": now_iso,
                            "received_by": received_by
                        }
                    },
                    session=session
                )
                if up_trf.modified_count == 0:
                    session.abort_transaction()
                    return jsonify({
                        "error": "Concurrency Conflict",
                        "message": "Transfer was already received by another concurrent operation."
                    }), 409

                # 2. Update destination inventory (upsert if needed)
                dest_inv = db.inventory.find_one({"sku": sku, "location_id": to_loc}, session=session)
                if dest_inv:
                    db.inventory.update_one(
                        {"sku": sku, "location_id": to_loc},
                        {
                            "$inc": {"quantity_on_hand": qty},
                            "$set": {"last_updated": now_iso}
                        },
                        session=session
                    )
                    dest_loc_name = dest_inv.get("location_name", to_loc)
                    variant_id = dest_inv.get("variant_id")
                else:
                    loc_info = db.locations.find_one({"location_id": to_loc}, session=session) or {}
                    prod_info = db.products.find_one({"sku": sku}, session=session) or {}
                    dest_loc_name = loc_info.get("location_name", to_loc)
                    variant_id = prod_info.get("variant_id")
                    new_inv_doc = {
                        "inventory_id": f"INV_{sku}_{to_loc}",
                        "variant_id": variant_id,
                        "sku": sku,
                        "location_id": to_loc,
                        "location_name": dest_loc_name,
                        "location_type": loc_info.get("location_type", "Store"),
                        "city": loc_info.get("city", ""),
                        "quantity_on_hand": qty,
                        "reserved_quantity": 0,
                        "reorder_level": 12,
                        "last_updated": now_iso
                    }
                    db.inventory.insert_one(new_inv_doc, session=session)

                # 3. Update linked stock request if present
                if linked_req_id:
                    db.stock_requests.update_one(
                        {"request_id": linked_req_id},
                        {
                            "$set": {
                                "status": "Received",
                                "receive_date": now_iso,
                                "received_by": received_by
                            }
                        },
                        session=session
                    )

                # 4. Close reservation: set status to 'Released'
                if linked_req_id:
                    db.reservations.update_one(
                        {"request_id": linked_req_id, "status": "Active"},
                        {
                            "$set": {
                                "status": "Released",
                                "closed_date": now_iso
                            }
                        },
                        session=session
                    )

                # 5. Insert audit transaction
                txn_id = generate_next_transaction_id(db, session=session)
                audit_doc = {
                    "transaction_id": txn_id,
                    "timestamp": now_iso,
                    "sku": sku,
                    "variant_id": variant_id,
                    "location_id": to_loc,
                    "location_name": dest_loc_name,
                    "transaction_type": "Transfer In",
                    "quantity_change": qty,
                    "reference_id": trf_doc["transfer_id"],
                    "performed_by": received_by,
                    "reason": f"Stock received from transfer {trf_doc['transfer_id']}"
                }
                db.transactions.insert_one(audit_doc, session=session)

                # 6. Sync low stock
                sync_low_stock(db, sku, to_loc, session=session)

        updated_trf = db.transfers.find_one({"transfer_id": trf_doc["transfer_id"]}, {"_id": 0})
        updated_req = db.stock_requests.find_one({"request_id": linked_req_id}, {"_id": 0}) if linked_req_id else None
        return jsonify({
            "success": True,
            "message": f"Transfer {trf_doc['transfer_id']} received successfully into {dest_loc_name}.",
            "transfer": sanitize_doc(updated_trf),
            "request": sanitize_doc(updated_req),
            "transaction": sanitize_doc(audit_doc)
        }), 200

    except (pymongo.errors.OperationFailure, pymongo.errors.InvalidOperation):
        # Fallback with safe compensation
        up_trf = db.transfers.update_one(
            {"transfer_id": trf_doc["transfer_id"], "status": "Dispatched"},
            {
                "$set": {
                    "status": "Received",
                    "receive_date": now_iso,
                    "received_by": received_by
                }
            }
        )
        if up_trf.modified_count == 0:
            return jsonify({
                "error": "Concurrency Conflict",
                "message": "Transfer was already received by another concurrent operation."
            }), 409

        dest_inv = db.inventory.find_one({"sku": sku, "location_id": to_loc})
        if dest_inv:
            db.inventory.update_one(
                {"sku": sku, "location_id": to_loc},
                {"$inc": {"quantity_on_hand": qty}, "$set": {"last_updated": now_iso}}
            )
            dest_loc_name = dest_inv.get("location_name", to_loc)
            variant_id = dest_inv.get("variant_id")
        else:
            loc_info = db.locations.find_one({"location_id": to_loc}) or {}
            prod_info = db.products.find_one({"sku": sku}) or {}
            dest_loc_name = loc_info.get("location_name", to_loc)
            variant_id = prod_info.get("variant_id")
            db.inventory.insert_one({
                "inventory_id": f"INV_{sku}_{to_loc}",
                "variant_id": variant_id,
                "sku": sku,
                "location_id": to_loc,
                "location_name": dest_loc_name,
                "location_type": loc_info.get("location_type", "Store"),
                "city": loc_info.get("city", ""),
                "quantity_on_hand": qty,
                "reserved_quantity": 0,
                "reorder_level": 12,
                "last_updated": now_iso
            })

        if linked_req_id:
            db.stock_requests.update_one(
                {"request_id": linked_req_id},
                {"$set": {"status": "Received", "receive_date": now_iso, "received_by": received_by}}
            )
            db.reservations.update_one(
                {"request_id": linked_req_id, "status": "Active"},
                {"$set": {"status": "Released", "closed_date": now_iso}}
            )

        txn_id = generate_next_transaction_id(db)
        audit_doc = {
            "transaction_id": txn_id,
            "timestamp": now_iso,
            "sku": sku,
            "variant_id": variant_id,
            "location_id": to_loc,
            "location_name": dest_loc_name,
            "transaction_type": "Transfer In",
            "quantity_change": qty,
            "reference_id": trf_doc["transfer_id"],
            "performed_by": received_by,
            "reason": f"Stock received from transfer {trf_doc['transfer_id']}"
        }
        try:
            db.transactions.insert_one(audit_doc)
        except Exception as tx_err:
            db.inventory.update_one(
                {"sku": sku, "location_id": to_loc},
                {"$inc": {"quantity_on_hand": -qty}}
            )
            db.transfers.update_one(
                {"transfer_id": trf_doc["transfer_id"]},
                {"$set": {"status": "Dispatched"}, "$unset": {"receive_date": "", "received_by": ""}}
            )
            if linked_req_id:
                db.stock_requests.update_one(
                    {"request_id": linked_req_id},
                    {"$set": {"status": "Dispatched"}, "$unset": {"receive_date": "", "received_by": ""}}
                )
                db.reservations.update_one(
                    {"request_id": linked_req_id},
                    {"$set": {"status": "Active"}, "$unset": {"closed_date": ""}}
                )
            return jsonify({"error": "Database Error", "message": f"Failed to log audit transaction: {str(tx_err)}"}), 500

        sync_low_stock(db, sku, to_loc)
        updated_trf = db.transfers.find_one({"transfer_id": trf_doc["transfer_id"]}, {"_id": 0})
        updated_req = db.stock_requests.find_one({"request_id": linked_req_id}, {"_id": 0}) if linked_req_id else None
        return jsonify({
            "success": True,
            "message": f"Transfer {trf_doc['transfer_id']} received successfully into {dest_loc_name} (standalone mode).",
            "transfer": sanitize_doc(updated_trf),
            "request": sanitize_doc(updated_req),
            "transaction": sanitize_doc(audit_doc)
        }), 200
