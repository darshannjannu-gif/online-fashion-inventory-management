"""Consistency audit and repair routes (E3)."""

import datetime

import pymongo
from flask import Blueprint, g, jsonify, request

from auth import require_auth
from db import get_database
from services.consistency_service import run_consistency_audit
from services.inventory_service import (
    generate_next_reservation_id,
    generate_next_transaction_id,
    sync_low_stock,
)
from utils.helpers import sanitize_doc

bp = Blueprint("consistency_routes", __name__)

@bp.route("/api/consistency/audit", methods=["GET", "POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager"])
def get_consistency_audit():
    """
    E3 - Consistency Audit API endpoint.
    Reports all stock invariant breaches, reservation drift, orphaned records,
    duplicate lifecycle records, quantity mismatches, and status anomalies
    without modifying or deleting any database records.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    payload = request.get_json(silent=True) or {} if request.method == "POST" else {}

    category = request.args.get("category") or payload.get("category")
    try:
        limit = int(request.args.get("limit") or payload.get("limit") or 500)
    except (ValueError, TypeError):
        limit = 500

    report = run_consistency_audit(db, category_filter=category, limit=limit)
    return jsonify(report), 200


@bp.route("/api/consistency/repair", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def repair_consistency():
    """
    E3 - Safe, Explicit Consistency Repair API endpoint.
    Permits unambiguous, targeted repairs strictly when:
      - Authorized by Admin or Warehouse Manager
      - Explicit confirmation is provided ('confirm: true')
      - Non-empty audit reason is recorded
      - Repaired action is strictly unambiguous (e.g. reconciling reservation drift,
        releasing stale reservations, or syncing received status)
      - Ambiguous violations are rejected with 422 Unprocessable Entity
    All repair actions insert an immutable audit record into the transactions ledger.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Bad Request", "message": "Expected JSON payload"}), 400

    action = str(data.get("action", "")).strip()
    reason = str(data.get("reason", "")).strip()
    confirm = data.get("confirm", False)
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Verified caller identity and facility scope from JWT token
    caller = g.current_user
    caller_role = caller.get("role")
    caller_facility = caller.get("facility_id", "all")

    if caller_role != "Admin" and caller_facility != "all":
        target_loc = str(data.get("location_id") or data.get("warehouse_id") or "").strip()
        if target_loc and target_loc != caller_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Facility scope mismatch: Manager at '{caller_facility}' cannot repair consistency for facility '{target_loc}'."
            }), 403

    performed_by = caller.get("username", "Admin")

    if not action:
        return jsonify({"error": "Validation Error", "message": "Repair 'action' is required."}), 400

    if not reason:
        return jsonify({
            "error": "Validation Error",
            "message": "An explicit audit reason is strictly required to execute consistency repairs."
        }), 400

    if confirm is not True:
        # Dry-run / confirmation required response
        return jsonify({
            "error": "Confirmation Required",
            "message": "Consistency repair operations require explicit confirmation. Set 'confirm': true in the request payload to execute.",
            "action_requested": action,
            "preview": {
                "action": action,
                "sku": data.get("sku"),
                "location_id": data.get("location_id"),
                "request_id": data.get("request_id"),
                "reservation_id": data.get("reservation_id")
            }
        }), 400

    # 1. Action: Reconcile Reserved Stock
    if action == "reconcile_reserved_stock":
        sku = str(data.get("sku", "")).strip()
        loc_id = str(data.get("location_id", "")).strip()
        if not sku or not loc_id:
            return jsonify({
                "error": "Validation Error",
                "message": "'sku' and 'location_id' are required to reconcile reserved stock."
            }), 400

        inv = db.inventory.find_one({"sku": sku, "location_id": loc_id})
        if not inv:
            return jsonify({
                "error": "Not Found",
                "message": f"Inventory record for SKU '{sku}' at location '{loc_id}' was not found."
            }), 404

        active_res = list(db.reservations.find({"sku": sku, "warehouse_id": loc_id, "status": "Active"}))
        active_sum = sum(int(r.get("reserved_quantity", 0)) for r in active_res)

        qoh = int(inv.get("quantity_on_hand", 0))
        old_reserved = int(inv.get("reserved_quantity", 0))

        if active_sum > qoh or active_sum < 0:
            return jsonify({
                "error": "Unprocessable Entity",
                "message": f"Cannot reconcile: active reservations sum ({active_sum}) exceeds on-hand stock ({qoh})."
            }), 422

        delta = active_sum - old_reserved
        client = db.client
        txn_id = generate_next_transaction_id(db)
        audit_doc = {
            "transaction_id": txn_id,
            "timestamp": now_iso,
            "sku": sku,
            "variant_id": inv.get("variant_id"),
            "location_id": loc_id,
            "location_name": inv.get("location_name"),
            "transaction_type": "Consistency Repair",
            "quantity_change": delta,
            "reference_id": f"REPAIR-{sku}-{loc_id}",
            "performed_by": performed_by,
            "reason": f"Reconciled reserved stock from {old_reserved} to {active_sum} (sum of active reservations). Operator reason: {reason}"
        }

        try:
            with client.start_session() as session:
                with session.start_transaction():
                    db.inventory.update_one(
                        {"sku": sku, "location_id": loc_id},
                        {"$set": {"reserved_quantity": active_sum, "last_updated": now_iso}},
                        session=session
                    )
                    db.transactions.insert_one(audit_doc, session=session)
                    sync_low_stock(db, sku, loc_id, session=session)
        except (pymongo.errors.OperationFailure, pymongo.errors.InvalidOperation):
            # Standalone compensation fallback
            db.inventory.update_one(
                {"sku": sku, "location_id": loc_id},
                {"$set": {"reserved_quantity": active_sum, "last_updated": now_iso}}
            )
            try:
                db.transactions.insert_one(audit_doc)
            except Exception as tx_err:
                db.inventory.update_one(
                    {"sku": sku, "location_id": loc_id},
                    {"$set": {"reserved_quantity": old_reserved, "last_updated": now_iso}}
                )
                return jsonify({"error": "Database Error", "message": f"Failed to record audit transaction: {str(tx_err)}"}), 500
            sync_low_stock(db, sku, loc_id)

        updated_inv = db.inventory.find_one({"sku": sku, "location_id": loc_id}, {"_id": 0})
        return jsonify({
            "success": True,
            "message": f"Successfully reconciled reserved stock for '{sku}' at '{loc_id}' from {old_reserved} to {active_sum} units.",
            "inventory": sanitize_doc(updated_inv),
            "transaction": sanitize_doc(audit_doc)
        }), 200

    # 2. Action: Sync Request Received Status
    elif action == "sync_request_received":
        req_id = str(data.get("request_id", "")).strip()
        if not req_id:
            return jsonify({"error": "Validation Error", "message": "'request_id' is required."}), 400

        req_doc = db.stock_requests.find_one({"request_id": req_id})
        if not req_doc:
            return jsonify({"error": "Not Found", "message": f"Stock request '{req_id}' was not found."}), 404

        trf_doc = db.transfers.find_one({"request_id": req_id, "status": "Received"})
        if not trf_doc:
            return jsonify({
                "error": "Unprocessable Entity",
                "message": f"Cannot sync: No received transfer manifest found for request '{req_id}'."
            }), 422

        if req_doc.get("status") == "Received":
            return jsonify({
                "error": "Conflict",
                "message": f"Stock request '{req_id}' is already marked Received."
            }), 409

        db.stock_requests.update_one(
            {"request_id": req_id},
            {
                "$set": {
                    "status": "Received",
                    "receive_date": trf_doc.get("receive_date", now_iso),
                    "received_by": trf_doc.get("received_by", performed_by)
                }
            }
        )

        txn_id = generate_next_transaction_id(db)
        audit_doc = {
            "transaction_id": txn_id,
            "timestamp": now_iso,
            "sku": req_doc.get("sku"),
            "location_id": req_doc.get("to_location_id"),
            "transaction_type": "Consistency Repair",
            "quantity_change": 0,
            "reference_id": f"REPAIR-{req_id}",
            "performed_by": performed_by,
            "reason": f"Synchronized request status to Received matching completed transfer manifest {trf_doc.get('transfer_id')}. Operator reason: {reason}"
        }
        db.transactions.insert_one(audit_doc)

        updated_req = db.stock_requests.find_one({"request_id": req_id}, {"_id": 0})
        return jsonify({
            "success": True,
            "message": f"Successfully synchronized request '{req_id}' status to Received.",
            "request": sanitize_doc(updated_req),
            "transaction": sanitize_doc(audit_doc)
        }), 200

    # 3. Action: Release Stale Reservation
    elif action == "release_stale_reservation":
        res_id = str(data.get("reservation_id", "")).strip()
        req_id = str(data.get("request_id", "")).strip()
        query = {"status": "Active"}
        if res_id:
            query["reservation_id"] = res_id
        elif req_id:
            query["request_id"] = req_id
        else:
            return jsonify({"error": "Validation Error", "message": "'reservation_id' or 'request_id' is required."}), 400

        res_doc = db.reservations.find_one(query)
        if not res_doc:
            return jsonify({"error": "Not Found", "message": "No active reservation matching criteria found."}), 404

        linked_req_id = res_doc.get("request_id")
        req_doc = db.stock_requests.find_one({"request_id": linked_req_id}) if linked_req_id else None
        if req_doc and req_doc.get("status") not in ["Rejected", "Cancelled", "Received"]:
            return jsonify({
                "error": "Unprocessable Entity",
                "message": f"Cannot release reservation: parent request '{linked_req_id}' has active status '{req_doc.get('status')}'."
            }), 422

        sku = res_doc["sku"]
        wh_id = res_doc["warehouse_id"]
        res_qty = int(res_doc.get("reserved_quantity", 0))

        client = db.client
        txn_id = generate_next_transaction_id(db)
        audit_doc = {
            "transaction_id": txn_id,
            "timestamp": now_iso,
            "sku": sku,
            "location_id": wh_id,
            "transaction_type": "Consistency Repair",
            "quantity_change": -res_qty,
            "reference_id": f"REPAIR-{res_doc['reservation_id']}",
            "performed_by": performed_by,
            "reason": f"Released stale reservation {res_doc['reservation_id']} for request {linked_req_id}. Operator reason: {reason}"
        }

        try:
            with client.start_session() as session:
                with session.start_transaction():
                    db.reservations.update_one(
                        {"reservation_id": res_doc["reservation_id"]},
                        {"$set": {"status": "Cancelled", "closed_date": now_iso}},
                        session=session
                    )
                    inv_up = db.inventory.update_one(
                        {"sku": sku, "location_id": wh_id, "reserved_quantity": {"$gte": res_qty}},
                        {"$inc": {"reserved_quantity": -res_qty}, "$set": {"last_updated": now_iso}},
                        session=session
                    )
                    if inv_up.modified_count == 0:
                        raise pymongo.errors.OperationFailure("Atomic reserved quantity deduction breached invariant.")
                    db.transactions.insert_one(audit_doc, session=session)
                    sync_low_stock(db, sku, wh_id, session=session)
        except (pymongo.errors.OperationFailure, pymongo.errors.InvalidOperation):
            # Standalone compensation fallback
            db.reservations.update_one(
                {"reservation_id": res_doc["reservation_id"]},
                {"$set": {"status": "Cancelled", "closed_date": now_iso}}
            )
            up_inv = db.inventory.update_one(
                {"sku": sku, "location_id": wh_id, "reserved_quantity": {"$gte": res_qty}},
                {"$inc": {"reserved_quantity": -res_qty}, "$set": {"last_updated": now_iso}}
            )
            if up_inv.modified_count == 0:
                db.reservations.update_one(
                    {"reservation_id": res_doc["reservation_id"]},
                    {"$set": {"status": "Active"}, "$unset": {"closed_date": ""}}
                )
                return jsonify({
                    "error": "Stock Invariant Violation",
                    "message": "Cannot release reservation: reserved_quantity is insufficient."
                }), 409
            try:
                db.transactions.insert_one(audit_doc)
            except Exception as tx_err:
                db.inventory.update_one(
                    {"sku": sku, "location_id": wh_id},
                    {"$inc": {"reserved_quantity": res_qty}, "$set": {"last_updated": now_iso}}
                )
                db.reservations.update_one(
                    {"reservation_id": res_doc["reservation_id"]},
                    {"$set": {"status": "Active"}, "$unset": {"closed_date": ""}}
                )
                return jsonify({"error": "Database Error", "message": f"Failed to record audit transaction: {str(tx_err)}"}), 500
            sync_low_stock(db, sku, wh_id)

        return jsonify({
            "success": True,
            "message": f"Successfully released stale reservation '{res_doc['reservation_id']}' and restored {res_qty} units to available stock.",
            "reservation": sanitize_doc(res_doc),
            "transaction": sanitize_doc(audit_doc)
        }), 200

    # 4. Ambiguous or unsupported action
    else:
        return jsonify({
            "error": "Ambiguous Violation",
            "message": f"Action '{action}' is either unsupported or ambiguous. Ambiguous violations cannot be repaired automatically and require manual administrative investigation."
        }), 422
