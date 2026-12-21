"""Supplier returns lifecycle, audit history, and credit integration routes (E5.5)."""

from collections import defaultdict
import datetime
import logging
import math
import re
from typing import Any, Optional

import pymongo
from flask import Blueprint, g, jsonify, request

from auth import require_auth
from db import (
    ensure_credit_indexes,
    ensure_return_audit_indexes,
    ensure_return_indexes,
    get_database,
)
from services.finance_service import compute_invoice_payment_status
from services.inventory_service import (
    generate_next_credit_id,
    generate_next_return_audit_id,
    generate_next_return_id,
    generate_next_transaction_id,
    sync_low_stock,
)
from utils.helpers import parse_date_param, sanitize_doc

logger = logging.getLogger("fashion_inventory_returns")
bp = Blueprint("supplier_return_routes", __name__)

# =====================================================================
# E5.5.1: SUPPLIER RETURNS MANAGEMENT MODULE (DATABASE & API FOUNDATION)
# =====================================================================


def get_previously_returned_quantity(db, goods_receipt_id: str, sku: str, exclude_return_id: str = None) -> int:
    """
    Calculate aggregate return_quantity for a given SKU and Goods Receipt
    across existing returns with status NOT IN ['Rejected', 'Cancelled'].
    If exclude_return_id is provided, excludes that return (useful during PATCH).
    """
    query = {
        "goods_receipt_id": goods_receipt_id,
        "status": {"$nin": ["Rejected", "Cancelled"]},
        "items.sku": sku
    }
    if exclude_return_id:
        query["return_id"] = {"$ne": exclude_return_id}

    total_returned = 0
    for ret in db.supplier_returns.find(query):
        for it in ret.get("items", []):
            if it.get("sku") == sku:
                total_returned += int(it.get("return_quantity", 0))
    return total_returned



def log_supplier_return_audit(
    db,
    return_id: str,
    event_type: str,
    previous_status: Optional[str],
    new_status: str,
    actor_user_id: str,
    actor_username: str,
    warehouse_id: str,
    supplier_id: str,
    reason: Optional[str] = None,
    notes: Optional[str] = None,
    changed_fields: Optional[Any] = None,
    session=None
) -> Optional[dict]:
    """
    E5.5.3: Record an immutable audit event for supplier return lifecycle actions.
    Guarantees:
    - Immutable audit logs.
    - Strict authenticated user attribution.
    - Deduplication against rapid repeat/retry requests.
    """
    if db is None:
        return None

    ensure_return_audit_indexes(db)

    now = datetime.datetime.now(datetime.timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    # Deduplication guard:
    # If identical event logged within last 10 seconds for the same return_id, event_type, new_status, and actor
    ten_seconds_ago = (now - datetime.timedelta(seconds=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    dup_filter = {
        "return_id": return_id,
        "event_type": event_type,
        "new_status": new_status,
        "previous_status": previous_status,
        "user_id": actor_user_id,
        "timestamp": {"$gte": ten_seconds_ago}
    }
    existing = db.supplier_return_audits.find_one(dup_filter, session=session)
    if existing:
        return sanitize_doc(existing)

    audit_id = generate_next_return_audit_id(db, session=session)
    audit_doc = {
        "audit_id": audit_id,
        "event_type": event_type,
        "return_id": return_id,
        "supplier_id": supplier_id,
        "warehouse_id": warehouse_id,
        "previous_status": previous_status,
        "new_status": new_status,
        "user_id": actor_user_id,
        "username": actor_username,
        "timestamp": now_iso,
        "reason": reason,
        "notes": notes,
        "changed_fields": changed_fields
    }

    try:
        db.supplier_return_audits.insert_one(audit_doc, session=session)
        return sanitize_doc(audit_doc)
    except Exception as e:
        logger.error(f"Failed to record supplier return audit event: {e}")
        return None



@bp.route("/api/supplier-returns", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def list_supplier_returns():
    """
    E5.5.1: List all supplier returns with filtering and pagination.
    Facility scoped for Warehouse Manager.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_return_indexes(db)
    ensure_credit_indexes(db)

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")

    status_param = request.args.get("status", "").strip()
    supplier_param = request.args.get("supplier_id", "").strip()
    warehouse_param = request.args.get("warehouse_id", "").strip()
    po_param = request.args.get("purchase_order_id", "").strip()
    gr_param = request.args.get("goods_receipt_id", "").strip()
    search_query = request.args.get("search", "").strip()

    try:
        page = max(1, int(request.args.get("page", 1)))
        limit = min(200, max(1, int(request.args.get("limit", 50))))
    except (ValueError, TypeError):
        page = 1
        limit = 50

    filter_criteria = {}

    if user_role == "Warehouse Manager":
        if not user_facility or user_facility == "all":
            return jsonify({"error": "Forbidden", "message": "Warehouse Manager has no assigned facility."}), 403
        if warehouse_param and warehouse_param != user_facility:
            return jsonify({"error": "Forbidden", "message": f"Unauthorized facility: Assigned to '{user_facility}'."}), 403
        filter_criteria["warehouse_id"] = user_facility
    elif warehouse_param and warehouse_param.lower() != "all":
        filter_criteria["warehouse_id"] = warehouse_param

    if status_param and status_param.lower() != "all":
        filter_criteria["status"] = status_param

    if supplier_param and supplier_param.lower() != "all":
        filter_criteria["supplier_id"] = supplier_param

    if po_param:
        filter_criteria["purchase_order_id"] = po_param

    if gr_param:
        filter_criteria["goods_receipt_id"] = gr_param

    if search_query:
        escaped_query = re.escape(search_query)
        search_regex = {"$regex": escaped_query, "$options": "i"}
        filter_criteria["$or"] = [
            {"return_id": search_regex},
            {"supplier_id": search_regex},
            {"supplier_name": search_regex},
            {"purchase_order_id": search_regex},
            {"goods_receipt_id": search_regex},
            {"return_reason": search_regex},
            {"notes": search_regex}
        ]

    total_count = db.supplier_returns.count_documents(filter_criteria)
    skip = (page - 1) * limit
    returns = list(db.supplier_returns.find(filter_criteria, {"_id": 0}).sort("created_at", -1).skip(skip).limit(limit))

    return jsonify({
        "success": True,
        "count": total_count,
        "page": page,
        "limit": limit,
        "returns": returns
    }), 200


@bp.route("/api/supplier-returns/audit-events", methods=["GET"])
@bp.route("/api/supplier-returns/history", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_supplier_return_audit_events():
    """
    E5.5.3: Retrieve paginated supplier return audit events with filtering.
    Facility scoped: Warehouse Manager can only view events for their facility.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_return_audit_indexes(db)

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")

    query = {}
    if user_role == "Warehouse Manager":
        query["warehouse_id"] = user_facility

    # Filters
    return_id = request.args.get("return_id")
    if return_id:
        query["return_id"] = return_id.strip()

    supplier_id = request.args.get("supplier_id")
    if supplier_id:
        query["supplier_id"] = supplier_id.strip()

    event_type = request.args.get("event_type")
    if event_type:
        query["event_type"] = event_type.strip()

    filter_user_id = request.args.get("user_id")
    if filter_user_id:
        query["user_id"] = filter_user_id.strip()

    filter_username = request.args.get("username")
    if filter_username:
        query["username"] = filter_username.strip()

    warehouse_id = request.args.get("warehouse_id")
    if warehouse_id and user_role == "Admin":
        query["warehouse_id"] = warehouse_id.strip()

    # Date range filters
    start_date_raw = request.args.get("start_date")
    end_date_raw = request.args.get("end_date")
    date_filter = {}
    if start_date_raw:
        try:
            start_iso = parse_date_param(start_date_raw, is_end=False)
            date_filter["$gte"] = start_iso
        except ValueError as e:
            return jsonify({"error": "Validation Error", "message": str(e)}), 400

    if end_date_raw:
        try:
            end_iso = parse_date_param(end_date_raw, is_end=True)
            date_filter["$lte"] = end_iso
        except ValueError as e:
            return jsonify({"error": "Validation Error", "message": str(e)}), 400

    if date_filter:
        query["timestamp"] = date_filter

    # Pagination validation
    try:
        page = int(request.args.get("page", 1))
        if page < 1:
            return jsonify({"error": "Validation Error", "message": "'page' must be an integer >= 1."}), 400
    except (ValueError, TypeError):
        return jsonify({"error": "Validation Error", "message": "'page' must be a valid integer."}), 400

    try:
        limit = int(request.args.get("limit", 20))
        if limit < 1 or limit > 100:
            return jsonify({"error": "Validation Error", "message": "'limit' must be between 1 and 100."}), 400
    except (ValueError, TypeError):
        return jsonify({"error": "Validation Error", "message": "'limit' must be a valid integer."}), 400

    sort_order = request.args.get("sort_order", "desc").lower()
    sort_dir = 1 if sort_order == "asc" else -1

    total_count = db.supplier_return_audits.count_documents(query)
    skip = (page - 1) * limit
    cursor = db.supplier_return_audits.find(query, {"_id": 0}).sort([("timestamp", sort_dir), ("audit_id", sort_dir)]).skip(skip).limit(limit)
    events = list(cursor)

    total_pages = math.ceil(total_count / limit) if total_count > 0 else 1

    return jsonify({
        "success": True,
        "page": page,
        "limit": limit,
        "total": total_count,
        "total_pages": total_pages,
        "events": events
    }), 200


@bp.route("/api/supplier-returns/reports/summary", methods=["GET"])
@bp.route("/api/supplier-returns/summary", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_supplier_returns_summary_report():
    """
    E5.5.3: Read-only summary reporting API for supplier returns.
    Aggregates:
    - Total returns
    - Count by status
    - Total return quantity & value
    - Dispatched quantity & value
    - Grouped by supplier
    - Grouped by warehouse
    - Date-range filtering
    Facility scoped for Warehouse Manager.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_return_indexes(db)
    ensure_credit_indexes(db)

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")

    match_filter = {}
    if user_role == "Warehouse Manager":
        match_filter["warehouse_id"] = user_facility
    else:
        warehouse_arg = request.args.get("warehouse_id")
        if warehouse_arg:
            match_filter["warehouse_id"] = warehouse_arg.strip()

    supplier_arg = request.args.get("supplier_id")
    if supplier_arg:
        match_filter["supplier_id"] = supplier_arg.strip()

    start_date_raw = request.args.get("start_date")
    end_date_raw = request.args.get("end_date")
    date_filter = {}
    if start_date_raw:
        try:
            start_iso = parse_date_param(start_date_raw, is_end=False)
            date_filter["$gte"] = start_iso
        except ValueError as e:
            return jsonify({"error": "Validation Error", "message": str(e)}), 400

    if end_date_raw:
        try:
            end_iso = parse_date_param(end_date_raw, is_end=True)
            date_filter["$lte"] = end_iso
        except ValueError as e:
            return jsonify({"error": "Validation Error", "message": str(e)}), 400

    if date_filter:
        match_filter["created_at"] = date_filter

    returns = list(db.supplier_returns.find(match_filter, {"_id": 0}))

    status_counts = {
        "Draft": 0,
        "Pending Approval": 0,
        "Approved": 0,
        "Rejected": 0,
        "Cancelled": 0,
        "Dispatched": 0
    }

    total_returns = len(returns)
    total_quantity = 0
    total_value = 0.0
    dispatched_quantity = 0
    dispatched_value = 0.0

    by_supplier_map = defaultdict(lambda: {
        "supplier_id": "",
        "supplier_name": "",
        "total_returns": 0,
        "total_quantity": 0,
        "total_value": 0.0,
        "dispatched_quantity": 0,
        "dispatched_value": 0.0
    })

    by_warehouse_map = defaultdict(lambda: {
        "warehouse_id": "",
        "warehouse_name": "",
        "total_returns": 0,
        "total_quantity": 0,
        "total_value": 0.0,
        "dispatched_quantity": 0,
        "dispatched_value": 0.0
    })

    for r in returns:
        st = r.get("status", "Draft")
        status_counts[st] = status_counts.get(st, 0) + 1

        qty = int(r.get("total_quantity", 0))
        amt = float(r.get("total_amount", 0.0))

        total_quantity += qty
        total_value += amt

        is_disp = (st == "Dispatched")
        if is_disp:
            dispatched_quantity += qty
            dispatched_value += amt

        s_id = r.get("supplier_id", "Unknown")
        s_data = by_supplier_map[s_id]
        s_data["supplier_id"] = s_id
        s_data["supplier_name"] = r.get("supplier_name", s_id)
        s_data["total_returns"] += 1
        s_data["total_quantity"] += qty
        s_data["total_value"] = round(s_data["total_value"] + amt, 2)
        if is_disp:
            s_data["dispatched_quantity"] += qty
            s_data["dispatched_value"] = round(s_data["dispatched_value"] + amt, 2)

        w_id = r.get("warehouse_id", "Unknown")
        w_data = by_warehouse_map[w_id]
        w_data["warehouse_id"] = w_id
        w_data["warehouse_name"] = r.get("warehouse_name", w_id)
        w_data["total_returns"] += 1
        w_data["total_quantity"] += qty
        w_data["total_value"] = round(w_data["total_value"] + amt, 2)
        if is_disp:
            w_data["dispatched_quantity"] += qty
            w_data["dispatched_value"] = round(w_data["dispatched_value"] + amt, 2)

    by_supplier = sorted(by_supplier_map.values(), key=lambda x: x["total_value"], reverse=True)
    by_warehouse = sorted(by_warehouse_map.values(), key=lambda x: x["total_value"], reverse=True)

    summary_data = {
        "total_returns": total_returns,
        "status_counts": status_counts,
        "total_return_quantity": total_quantity,
        "total_return_value": round(total_value, 2),
        "dispatched_return_quantity": dispatched_quantity,
        "dispatched_return_value": round(dispatched_value, 2),
        "by_supplier": by_supplier,
        "by_warehouse": by_warehouse,
        "filters_applied": {
            "warehouse_id": match_filter.get("warehouse_id"),
            "supplier_id": match_filter.get("supplier_id"),
            "start_date": start_date_raw,
            "end_date": end_date_raw
        }
    }

    return jsonify({
        "success": True,
        "summary": summary_data
    }), 200


@bp.route("/api/supplier-returns/<return_id>", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_supplier_return_detail(return_id):
    """
    E5.5.1: Retrieve single supplier return details.
    Facility scoped for Warehouse Manager.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_return_indexes(db)
    ensure_credit_indexes(db)

    ret = db.supplier_returns.find_one({"return_id": return_id}, {"_id": 0})
    if not ret:
        return jsonify({"error": "Not Found", "message": f"Supplier return '{return_id}' was not found."}), 404

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    if user_role == "Warehouse Manager":
        if ret.get("warehouse_id") != user_facility:
            return jsonify({"error": "Forbidden", "message": "Unauthorized facility access to return."}), 403

    return jsonify({
        "success": True,
        "supplier_return": ret
    }), 200


@bp.route("/api/supplier-returns/<return_id>/history", methods=["GET"])
@bp.route("/api/supplier-returns/<return_id>/audit-history", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_supplier_return_single_history(return_id):
    """
    E5.5.3: Retrieve the full audit event history of one supplier return.
    Facility scoped for Warehouse Manager.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_return_audit_indexes(db)

    ret = db.supplier_returns.find_one({"return_id": return_id})
    if not ret:
        return jsonify({"error": "Not Found", "message": f"Supplier return '{return_id}' was not found."}), 404

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    if user_role == "Warehouse Manager":
        if ret.get("warehouse_id") != user_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Unauthorized facility: Return belongs to '{ret.get('warehouse_id')}', but you are assigned to '{user_facility}'."
            }), 403

    sort_order = request.args.get("sort_order", "desc").lower()
    sort_dir = 1 if sort_order == "asc" else -1

    events = list(db.supplier_return_audits.find(
        {"return_id": return_id},
        {"_id": 0}
    ).sort([("timestamp", sort_dir), ("audit_id", sort_dir)]))

    return jsonify({
        "success": True,
        "return_id": return_id,
        "total_events": len(events),
        "audit_history": events
    }), 200


@bp.route("/api/supplier-returns/<return_id>/tracking", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_supplier_return_tracking(return_id):
    """
    E5.5.3: Detailed read-only tracking endpoint for a supplier return.
    Includes item quantities, financial totals, status timestamps, actors, and audit history.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_return_indexes(db)
    ensure_credit_indexes(db)
    ensure_return_audit_indexes(db)

    ret = db.supplier_returns.find_one({"return_id": return_id}, {"_id": 0})
    if not ret:
        return jsonify({"error": "Not Found", "message": f"Supplier return '{return_id}' was not found."}), 404

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    if user_role == "Warehouse Manager":
        if ret.get("warehouse_id") != user_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Unauthorized facility: Return belongs to '{ret.get('warehouse_id')}', but you are assigned to '{user_facility}'."
            }), 403

    # Audit history for this return
    audit_events = list(db.supplier_return_audits.find(
        {"return_id": return_id},
        {"_id": 0}
    ).sort([("timestamp", -1), ("audit_id", -1)]))

    is_dispatched = (ret.get("status") == "Dispatched")
    tracking_items = []
    for item in ret.get("items", []):
        qty = int(item.get("return_quantity", 0))
        tracking_items.append({
            "sku": item.get("sku"),
            "variant_id": item.get("variant_id"),
            "product_name": item.get("product_name"),
            "size": item.get("size"),
            "colour": item.get("colour"),
            "requested_quantity": qty,
            "dispatched_quantity": qty if is_dispatched else 0,
            "unit_price": item.get("unit_price"),
            "line_total": item.get("line_total")
        })

    tracking_data = {
        "return_id": ret.get("return_id"),
        "status": ret.get("status"),
        "supplier": {
            "supplier_id": ret.get("supplier_id"),
            "supplier_name": ret.get("supplier_name")
        },
        "purchase_order_id": ret.get("purchase_order_id"),
        "goods_receipt_id": ret.get("goods_receipt_id"),
        "warehouse": {
            "warehouse_id": ret.get("warehouse_id"),
            "warehouse_name": ret.get("warehouse_name")
        },
        "items": tracking_items,
        "financial_totals": {
            "total_quantity": ret.get("total_quantity", 0),
            "total_amount": ret.get("total_amount", 0.0)
        },
        "credit_id": ret.get("credit_id"),
        "credit_status": ret.get("credit_status"),
        "credit_amount": ret.get("credit_amount"),
        "timestamps": {
            "created_at": ret.get("created_at"),
            "submitted_at": ret.get("submitted_at"),
            "approved_at": ret.get("approved_at"),
            "rejected_at": ret.get("rejected_at"),
            "cancelled_at": ret.get("cancelled_at"),
            "dispatched_at": ret.get("dispatch_date") or ret.get("dispatched_at")
        },
        "actors": {
            "created_by": ret.get("created_by"),
            "created_by_name": ret.get("created_by_name"),
            "submitted_by": ret.get("submitted_by"),
            "submitted_by_name": ret.get("submitted_by_name"),
            "approved_by": ret.get("approved_by"),
            "approved_by_name": ret.get("approved_by_name"),
            "rejected_by": ret.get("rejected_by"),
            "rejected_by_name": ret.get("rejected_by_name"),
            "cancelled_by": ret.get("cancelled_by"),
            "cancelled_by_name": ret.get("cancelled_by_name"),
            "dispatched_by": ret.get("dispatched_by"),
            "dispatched_by_name": ret.get("dispatched_by_name")
        },
        "reasons": {
            "return_reason": ret.get("return_reason"),
            "rejection_reason": ret.get("rejection_reason"),
            "cancellation_reason": ret.get("cancellation_reason"),
            "notes": ret.get("notes")
        },
        "audit_history": audit_events
    }

    return jsonify({
        "success": True,
        "tracking": tracking_data
    }), 200



@bp.route("/api/supplier-returns", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def create_supplier_return():
    """
    E5.5.1: Create a supplier return record in Draft status.
    Validates:
    - Active supplier.
    - Purchase order and goods receipt existence & alignment with supplier.
    - Warehouse alignment and facility scoping.
    - Eligible received items and non-negative/positive integer quantities.
    - Invariant: Return quantity cannot exceed eligible received quantity accounting for previous active returns.
    - Recalculates line_total, total_quantity, and total_amount on backend.
    - Strictly Draft status; zero inventory reduction at this stage.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_return_indexes(db)
    ensure_credit_indexes(db)

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Bad Request", "message": "Expected JSON payload with return details."}), 400

    supplier_id = str(data.get("supplier_id", "")).strip()
    if not supplier_id:
        return jsonify({"error": "Validation Error", "message": "'supplier_id' is required."}), 400

    po_id = str(data.get("purchase_order_id", "")).strip()
    if not po_id:
        return jsonify({"error": "Validation Error", "message": "'purchase_order_id' is required."}), 400

    gr_id = str(data.get("goods_receipt_id", "")).strip()
    if not gr_id:
        return jsonify({"error": "Validation Error", "message": "'goods_receipt_id' is required."}), 400

    return_reason = str(data.get("return_reason", "")).strip()
    if not return_reason:
        return jsonify({"error": "Validation Error", "message": "'return_reason' is required."}), 400

    # 1. Supplier verification
    supplier = db.suppliers.find_one({"supplier_id": supplier_id})
    if not supplier:
        return jsonify({"error": "Not Found", "message": f"Supplier '{supplier_id}' was not found."}), 404

    if supplier.get("status") != "Active":
        return jsonify({
            "error": "Validation Error",
            "message": f"Supplier '{supplier_id}' is inactive. Returns can only be initiated for active suppliers."
        }), 400

    # 2. Purchase Order verification
    po = db.purchase_orders.find_one({"purchase_order_id": po_id})
    if not po:
        return jsonify({"error": "Not Found", "message": f"Purchase order '{po_id}' was not found."}), 404

    if po.get("supplier_id") != supplier_id:
        return jsonify({
            "error": "Validation Error",
            "message": f"Purchase order '{po_id}' belongs to supplier '{po.get('supplier_id')}', not '{supplier_id}'."
        }), 400

    # 3. Goods Receipt verification
    gr = db.goods_receipts.find_one({"goods_receipt_id": gr_id})
    if not gr:
        return jsonify({"error": "Not Found", "message": f"Goods receipt '{gr_id}' was not found."}), 404

    if gr.get("purchase_order_id") != po_id:
        return jsonify({
            "error": "Validation Error",
            "message": f"Goods receipt '{gr_id}' belongs to purchase order '{gr.get('purchase_order_id')}', not '{po_id}'."
        }), 400

    if gr.get("supplier_id") != supplier_id:
        return jsonify({
            "error": "Validation Error",
            "message": f"Goods receipt '{gr_id}' belongs to supplier '{gr.get('supplier_id')}', not '{supplier_id}'."
        }), 400

    # 4. Warehouse & facility scoping
    warehouse_id = gr.get("warehouse_id", "WH01")
    warehouse_name = gr.get("warehouse_name", "Central Warehouse")

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    if user_role == "Warehouse Manager":
        if not user_facility or warehouse_id != user_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Unauthorized facility: Warehouse Manager can only create returns for assigned warehouse '{user_facility}'."
            }), 403

    # 5. Items validation
    raw_items = data.get("items")
    if not raw_items or not isinstance(raw_items, list) or len(raw_items) == 0:
        return jsonify({"error": "Validation Error", "message": "'items' must be a non-empty list of product lines."}), 400

    gr_items_by_sku = {it["sku"]: it for it in gr.get("received_items", []) if "sku" in it}
    po_items_by_sku = {it["sku"]: it for it in po.get("items", []) if "sku" in it}

    validated_items = []
    seen_skus = set()

    for idx, r_item in enumerate(raw_items):
        if not isinstance(r_item, dict):
            return jsonify({"error": "Validation Error", "message": f"Item at index {idx} must be an object."}), 400

        sku = str(r_item.get("sku", "")).strip()
        if not sku:
            return jsonify({"error": "Validation Error", "message": f"Item at index {idx} is missing 'sku'."}), 400

        if sku in seen_skus:
            return jsonify({
                "error": "Validation Error",
                "message": f"Duplicate SKU '{sku}' specified in items list. Consolidate quantities into a single line."
            }), 400
        seen_skus.add(sku)

        if sku not in gr_items_by_sku:
            return jsonify({
                "error": "Validation Error",
                "message": f"SKU '{sku}' was not found in goods receipt '{gr_id}'. Only eligible received items may be returned."
            }), 400

        gr_line = gr_items_by_sku[sku]
        gr_rcvd = int(gr_line.get("received_quantity", 0))

        qty_raw = r_item.get("return_quantity")
        if isinstance(qty_raw, bool) or not isinstance(qty_raw, (int, float)) or int(qty_raw) != qty_raw or int(qty_raw) <= 0:
            return jsonify({
                "error": "Validation Error",
                "message": f"Return quantity for SKU '{sku}' must be a positive integer."
            }), 400
        return_qty = int(qty_raw)

        # Check previously returned quantities across existing active returns for this GR
        prev_returned = get_previously_returned_quantity(db, gr_id, sku)
        eligible_qty = gr_rcvd - prev_returned

        if return_qty > eligible_qty:
            return jsonify({
                "error": "Validation Error",
                "message": f"Return quantity ({return_qty}) for SKU '{sku}' exceeds eligible received quantity ({eligible_qty}). Total received: {gr_rcvd}, previously returned: {prev_returned}."
            }), 400

        po_line = po_items_by_sku.get(sku, {})
        unit_price = float(gr_line.get("unit_price") or po_line.get("unit_price", 0.0))
        variant_id = gr_line.get("variant_id") or po_line.get("variant_id", "")
        product_name = gr_line.get("product_name") or po_line.get("product_name", "")
        size = gr_line.get("size") or po_line.get("size", "")
        colour = gr_line.get("colour") or po_line.get("colour", "")

        if not size or not colour or not product_name:
            prod = db.products.find_one({"sku": sku})
            if prod:
                size = size or prod.get("size", "")
                colour = colour or prod.get("colour", "")
                product_name = product_name or prod.get("product_name", "")

        line_total = round(return_qty * unit_price, 2)

        validated_items.append({
            "sku": sku,
            "variant_id": variant_id,
            "product_name": product_name,
            "size": size,
            "colour": colour,
            "received_quantity": gr_rcvd,
            "previously_returned_quantity": prev_returned,
            "return_quantity": return_qty,
            "unit_price": unit_price,
            "line_total": line_total
        })

    total_quantity = sum(it["return_quantity"] for it in validated_items)
    total_amount = round(sum(it["line_total"] for it in validated_items), 2)
    return_id = generate_next_return_id(db)
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    return_doc = {
        "return_id": return_id,
        "supplier_id": supplier_id,
        "supplier_name": supplier.get("supplier_name", ""),
        "purchase_order_id": po_id,
        "goods_receipt_id": gr_id,
        "warehouse_id": warehouse_id,
        "warehouse_name": warehouse_name,
        "items": validated_items,
        "total_quantity": total_quantity,
        "total_amount": total_amount,
        "return_reason": return_reason,
        "notes": str(data.get("notes", "")).strip() or None,
        "status": "Draft",
        "created_by": g.current_user.get("user_id", "USR0001"),
        "created_by_name": g.current_user.get("username", "Admin"),
        "approved_by": None,
        "approved_at": None,
        "rejection_reason": None,
        "dispatch_date": None,
        "created_at": now_iso,
        "updated_at": now_iso
    }

    db.supplier_returns.insert_one(return_doc)

    log_supplier_return_audit(
        db=db,
        return_id=return_id,
        event_type="RETURN_CREATED",
        previous_status=None,
        new_status="Draft",
        actor_user_id=g.current_user.get("user_id", "USR0001"),
        actor_username=g.current_user.get("username", "Admin"),
        warehouse_id=warehouse_id,
        supplier_id=supplier_id,
        reason=return_reason,
        notes=str(data.get("notes", "")).strip() or None,
        changed_fields={"items": validated_items, "total_quantity": total_quantity, "total_amount": total_amount}
    )

    created_return = db.supplier_returns.find_one({"return_id": return_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Supplier return '{return_id}' created in Draft status.",
        "supplier_return": created_return
    }), 201


@bp.route("/api/supplier-returns/<return_id>", methods=["PATCH"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def update_supplier_return(return_id):
    """
    E5.5.1: Edit an existing supplier return.
    Strict rules:
    - Only Draft returns may be modified.
    - Status transitions (approval/dispatch) are forbidden in this stage.
    - Re-validates quantities and recalculates totals on backend.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_return_indexes(db)
    ensure_credit_indexes(db)

    ret = db.supplier_returns.find_one({"return_id": return_id})
    if not ret:
        return jsonify({"error": "Not Found", "message": f"Supplier return '{return_id}' was not found."}), 404

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    if user_role == "Warehouse Manager":
        if ret.get("warehouse_id") != user_facility:
            return jsonify({"error": "Forbidden", "message": f"Unauthorized facility access to return '{return_id}'."}), 403

    if ret.get("status") != "Draft":
        return jsonify({
            "error": "Validation Error",
            "message": f"Cannot edit return '{return_id}' with status '{ret.get('status')}'. Only 'Draft' returns can be modified."
        }), 400

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Bad Request", "message": "Expected JSON payload with update fields."}), 400

    # Prevent premature status changes in E5.5.1
    if "status" in data and data["status"] != "Draft":
        return jsonify({
            "error": "Validation Error",
            "message": "Status transitions (approval/dispatch) are not permitted in this stage."
        }), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    update_fields = {"updated_at": now_iso}

    if "return_reason" in data:
        new_reason = str(data["return_reason"]).strip()
        if not new_reason:
            return jsonify({"error": "Validation Error", "message": "'return_reason' cannot be empty."}), 400
        update_fields["return_reason"] = new_reason

    if "notes" in data:
        update_fields["notes"] = str(data["notes"]).strip() or None

    if "items" in data:
        raw_items = data.get("items")
        if not raw_items or not isinstance(raw_items, list) or len(raw_items) == 0:
            return jsonify({"error": "Validation Error", "message": "'items' must be a non-empty list of product lines."}), 400

        gr_id = ret["goods_receipt_id"]
        gr = db.goods_receipts.find_one({"goods_receipt_id": gr_id})
        if not gr:
            return jsonify({"error": "Not Found", "message": f"Goods receipt '{gr_id}' not found."}), 404

        po_id = ret["purchase_order_id"]
        po = db.purchase_orders.find_one({"purchase_order_id": po_id}) or {}

        gr_items_by_sku = {it["sku"]: it for it in gr.get("received_items", []) if "sku" in it}
        po_items_by_sku = {it["sku"]: it for it in po.get("items", []) if "sku" in it}

        validated_items = []
        seen_skus = set()

        for idx, r_item in enumerate(raw_items):
            if not isinstance(r_item, dict):
                return jsonify({"error": "Validation Error", "message": f"Item at index {idx} must be an object."}), 400

            sku = str(r_item.get("sku", "")).strip()
            if not sku:
                return jsonify({"error": "Validation Error", "message": f"Item at index {idx} is missing 'sku'."}), 400

            if sku in seen_skus:
                return jsonify({
                    "error": "Validation Error",
                    "message": f"Duplicate SKU '{sku}' specified in items list. Consolidate quantities into a single line."
                }), 400
            seen_skus.add(sku)

            if sku not in gr_items_by_sku:
                return jsonify({
                    "error": "Validation Error",
                    "message": f"SKU '{sku}' was not found in goods receipt '{gr_id}'."
                }), 400

            gr_line = gr_items_by_sku[sku]
            gr_rcvd = int(gr_line.get("received_quantity", 0))

            qty_raw = r_item.get("return_quantity")
            if isinstance(qty_raw, bool) or not isinstance(qty_raw, (int, float)) or int(qty_raw) != qty_raw or int(qty_raw) <= 0:
                return jsonify({
                    "error": "Validation Error",
                    "message": f"Return quantity for SKU '{sku}' must be a positive integer."
                }), 400
            return_qty = int(qty_raw)

            # Previously returned excluding current return_id
            prev_returned = get_previously_returned_quantity(db, gr_id, sku, exclude_return_id=return_id)
            eligible_qty = gr_rcvd - prev_returned

            if return_qty > eligible_qty:
                return jsonify({
                    "error": "Validation Error",
                    "message": f"Return quantity ({return_qty}) for SKU '{sku}' exceeds eligible received quantity ({eligible_qty}). Total received: {gr_rcvd}, previously returned: {prev_returned}."
                }), 400

            po_line = po_items_by_sku.get(sku, {})
            unit_price = float(gr_line.get("unit_price") or po_line.get("unit_price", 0.0))
            variant_id = gr_line.get("variant_id") or po_line.get("variant_id", "")
            product_name = gr_line.get("product_name") or po_line.get("product_name", "")
            size = gr_line.get("size") or po_line.get("size", "")
            colour = gr_line.get("colour") or po_line.get("colour", "")

            if not size or not colour or not product_name:
                prod = db.products.find_one({"sku": sku})
                if prod:
                    size = size or prod.get("size", "")
                    colour = colour or prod.get("colour", "")
                    product_name = product_name or prod.get("product_name", "")

            line_total = round(return_qty * unit_price, 2)

            validated_items.append({
                "sku": sku,
                "variant_id": variant_id,
                "product_name": product_name,
                "size": size,
                "colour": colour,
                "received_quantity": gr_rcvd,
                "previously_returned_quantity": prev_returned,
                "return_quantity": return_qty,
                "unit_price": unit_price,
                "line_total": line_total
            })

        total_quantity = sum(it["return_quantity"] for it in validated_items)
        total_amount = round(sum(it["line_total"] for it in validated_items), 2)
        update_fields["items"] = validated_items
        update_fields["total_quantity"] = total_quantity
        update_fields["total_amount"] = total_amount

    db.supplier_returns.update_one(
        {"return_id": return_id},
        {"$set": update_fields}
    )

    changed_keys = [k for k in update_fields.keys() if k != "updated_at"]
    log_supplier_return_audit(
        db=db,
        return_id=return_id,
        event_type="RETURN_UPDATED",
        previous_status=ret.get("status", "Draft"),
        new_status="Draft",
        actor_user_id=g.current_user.get("user_id", "USR0001"),
        actor_username=g.current_user.get("username", "Admin"),
        warehouse_id=ret.get("warehouse_id", "WH01"),
        supplier_id=ret.get("supplier_id"),
        reason=str(data.get("notes") or data.get("return_reason") or "Return details updated"),
        notes=str(data.get("notes", "")).strip() or None,
        changed_fields=changed_keys
    )

    updated_return = db.supplier_returns.find_one({"return_id": return_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Supplier return '{return_id}' updated successfully.",
        "supplier_return": updated_return
    }), 200


@bp.route("/api/supplier-returns/<return_id>/submit", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def submit_supplier_return(return_id):
    """
    E5.5.2: Transition Draft return to Pending Approval.
    - Only Draft returns can be submitted.
    - Prevents duplicate submission.
    - Revalidates supplier, PO, Goods Receipt, and cumulative quantities.
    - Does NOT modify inventory.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_return_indexes(db)
    ensure_credit_indexes(db)

    ret = db.supplier_returns.find_one({"return_id": return_id})
    if not ret:
        return jsonify({"error": "Not Found", "message": f"Supplier return '{return_id}' was not found."}), 404

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    if user_role == "Warehouse Manager":
        if ret.get("warehouse_id") != user_facility:
            return jsonify({"error": "Forbidden", "message": f"Unauthorized facility: Return belongs to '{ret.get('warehouse_id')}', but you are assigned to '{user_facility}'."}), 403

    current_status = ret.get("status")
    if current_status == "Pending Approval":
        return jsonify({"error": "Conflict", "message": f"Supplier return '{return_id}' has already been submitted for approval."}), 409

    if current_status != "Draft":
        return jsonify({"error": "Validation Error", "message": f"Only 'Draft' returns can be submitted. Current status is '{current_status}'."}), 400

    # Re-validate supplier status
    supplier = db.suppliers.find_one({"supplier_id": ret.get("supplier_id")})
    if not supplier or supplier.get("status") != "Active":
        return jsonify({"error": "Validation Error", "message": f"Supplier '{ret.get('supplier_id')}' is no longer active."}), 400

    # Re-validate cumulative quantities
    gr_id = ret.get("goods_receipt_id")
    gr = db.goods_receipts.find_one({"goods_receipt_id": gr_id})
    if not gr:
        return jsonify({"error": "Validation Error", "message": f"Goods receipt '{gr_id}' not found."}), 400

    gr_items_by_sku = {it["sku"]: it for it in gr.get("received_items", []) if "sku" in it}
    for item in ret.get("items", []):
        sku = item["sku"]
        return_qty = item["return_quantity"]
        gr_line = gr_items_by_sku.get(sku)
        if not gr_line:
            return jsonify({"error": "Validation Error", "message": f"SKU '{sku}' not found in goods receipt '{gr_id}'."}), 400
        gr_rcvd = int(gr_line.get("received_quantity", 0))
        prev_returned = get_previously_returned_quantity(db, gr_id, sku, exclude_return_id=return_id)
        if prev_returned + return_qty > gr_rcvd:
            return jsonify({
                "error": "Validation Error",
                "message": f"Cumulative return quantity for SKU '{sku}' exceeds received quantity. Received: {gr_rcvd}, Other returns: {prev_returned}, This return: {return_qty}."
            }), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.supplier_returns.update_one(
        {"return_id": return_id},
        {"$set": {
            "status": "Pending Approval",
            "submitted_by": g.current_user.get("user_id", "USR0001"),
            "submitted_by_name": g.current_user.get("username", "Admin"),
            "submitted_at": now_iso,
            "updated_at": now_iso
        }}
    )

    log_supplier_return_audit(
        db=db,
        return_id=return_id,
        event_type="RETURN_SUBMITTED",
        previous_status=current_status,
        new_status="Pending Approval",
        actor_user_id=g.current_user.get("user_id", "USR0001"),
        actor_username=g.current_user.get("username", "Admin"),
        warehouse_id=ret.get("warehouse_id", "WH01"),
        supplier_id=ret.get("supplier_id"),
        reason=ret.get("return_reason"),
        notes=ret.get("notes")
    )

    updated_return = db.supplier_returns.find_one({"return_id": return_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Supplier return '{return_id}' submitted for approval.",
        "supplier_return": updated_return
    }), 200


@bp.route("/api/supplier-returns/<return_id>/approve", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def approve_supplier_return(return_id):
    """
    E5.5.2: Transition Pending Approval return to Approved.
    - Only Pending Approval returns can be approved.
    - Prevents duplicate approval.
    - Revalidates supplier, PO, Goods Receipt, and cumulative quantities.
    - Does NOT modify inventory.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_return_indexes(db)
    ensure_credit_indexes(db)

    ret = db.supplier_returns.find_one({"return_id": return_id})
    if not ret:
        return jsonify({"error": "Not Found", "message": f"Supplier return '{return_id}' was not found."}), 404

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    if user_role == "Warehouse Manager":
        if ret.get("warehouse_id") != user_facility:
            return jsonify({"error": "Forbidden", "message": f"Unauthorized facility: Return belongs to '{ret.get('warehouse_id')}', but you are assigned to '{user_facility}'."}), 403

    current_status = ret.get("status")
    if current_status == "Approved":
        return jsonify({"error": "Conflict", "message": f"Supplier return '{return_id}' has already been approved."}), 409

    if current_status != "Pending Approval":
        return jsonify({"error": "Validation Error", "message": f"Only 'Pending Approval' returns can be approved. Current status is '{current_status}'."}), 400

    # Re-validate supplier status
    supplier = db.suppliers.find_one({"supplier_id": ret.get("supplier_id")})
    if not supplier or supplier.get("status") != "Active":
        return jsonify({"error": "Validation Error", "message": f"Supplier '{ret.get('supplier_id')}' is no longer active."}), 400

    # Re-validate cumulative quantities
    gr_id = ret.get("goods_receipt_id")
    gr = db.goods_receipts.find_one({"goods_receipt_id": gr_id})
    if not gr:
        return jsonify({"error": "Validation Error", "message": f"Goods receipt '{gr_id}' not found."}), 400

    gr_items_by_sku = {it["sku"]: it for it in gr.get("received_items", []) if "sku" in it}
    for item in ret.get("items", []):
        sku = item["sku"]
        return_qty = item["return_quantity"]
        gr_line = gr_items_by_sku.get(sku)
        if not gr_line:
            return jsonify({"error": "Validation Error", "message": f"SKU '{sku}' not found in goods receipt '{gr_id}'."}), 400
        gr_rcvd = int(gr_line.get("received_quantity", 0))
        prev_returned = get_previously_returned_quantity(db, gr_id, sku, exclude_return_id=return_id)
        if prev_returned + return_qty > gr_rcvd:
            return jsonify({
                "error": "Validation Error",
                "message": f"Cumulative return quantity for SKU '{sku}' exceeds received quantity. Received: {gr_rcvd}, Other returns: {prev_returned}, This return: {return_qty}."
            }), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.supplier_returns.update_one(
        {"return_id": return_id},
        {"$set": {
            "status": "Approved",
            "approved_by": g.current_user.get("user_id", "USR0001"),
            "approved_by_name": g.current_user.get("username", "Admin"),
            "approved_at": now_iso,
            "rejection_reason": None,
            "updated_at": now_iso
        }}
    )

    log_supplier_return_audit(
        db=db,
        return_id=return_id,
        event_type="RETURN_APPROVED",
        previous_status=current_status,
        new_status="Approved",
        actor_user_id=g.current_user.get("user_id", "USR0001"),
        actor_username=g.current_user.get("username", "Admin"),
        warehouse_id=ret.get("warehouse_id", "WH01"),
        supplier_id=ret.get("supplier_id"),
        reason=None,
        notes=ret.get("notes")
    )

    updated_return = db.supplier_returns.find_one({"return_id": return_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Supplier return '{return_id}' approved successfully.",
        "supplier_return": updated_return
    }), 200


@bp.route("/api/supplier-returns/<return_id>/reject", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def reject_supplier_return(return_id):
    """
    E5.5.2: Reject a Pending Approval return.
    - Only Pending Approval returns can be rejected.
    - Requires non-empty rejection reason.
    - Does NOT modify inventory.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_return_indexes(db)
    ensure_credit_indexes(db)

    ret = db.supplier_returns.find_one({"return_id": return_id})
    if not ret:
        return jsonify({"error": "Not Found", "message": f"Supplier return '{return_id}' was not found."}), 404

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    if user_role == "Warehouse Manager":
        if ret.get("warehouse_id") != user_facility:
            return jsonify({"error": "Forbidden", "message": f"Unauthorized facility: Return belongs to '{ret.get('warehouse_id')}', but you are assigned to '{user_facility}'."}), 403

    current_status = ret.get("status")
    if current_status == "Rejected":
        return jsonify({"error": "Conflict", "message": f"Supplier return '{return_id}' has already been rejected."}), 409

    if current_status != "Pending Approval":
        return jsonify({"error": "Validation Error", "message": f"Only 'Pending Approval' returns can be rejected. Current status is '{current_status}'."}), 400

    data = request.get_json(silent=True) or {}
    rejection_reason = str(data.get("rejection_reason", "")).strip()
    if not rejection_reason:
        return jsonify({"error": "Validation Error", "message": "'rejection_reason' is required."}), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.supplier_returns.update_one(
        {"return_id": return_id},
        {"$set": {
            "status": "Rejected",
            "rejected_by": g.current_user.get("user_id", "USR0001"),
            "rejected_by_name": g.current_user.get("username", "Admin"),
            "rejected_at": now_iso,
            "rejection_reason": rejection_reason,
            "updated_at": now_iso
        }}
    )

    log_supplier_return_audit(
        db=db,
        return_id=return_id,
        event_type="RETURN_REJECTED",
        previous_status=current_status,
        new_status="Rejected",
        actor_user_id=g.current_user.get("user_id", "USR0001"),
        actor_username=g.current_user.get("username", "Admin"),
        warehouse_id=ret.get("warehouse_id", "WH01"),
        supplier_id=ret.get("supplier_id"),
        reason=rejection_reason,
        notes=None
    )

    updated_return = db.supplier_returns.find_one({"return_id": return_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Supplier return '{return_id}' has been rejected.",
        "supplier_return": updated_return
    }), 200


@bp.route("/api/supplier-returns/<return_id>/cancel", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def cancel_supplier_return(return_id):
    """
    E5.5.2: Cancel an eligible Draft return.
    - Only Draft returns can be cancelled.
    - Records cancellation actor, timestamp, and reason.
    - Does NOT modify inventory.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_return_indexes(db)
    ensure_credit_indexes(db)

    ret = db.supplier_returns.find_one({"return_id": return_id})
    if not ret:
        return jsonify({"error": "Not Found", "message": f"Supplier return '{return_id}' was not found."}), 404

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    if user_role == "Warehouse Manager":
        if ret.get("warehouse_id") != user_facility:
            return jsonify({"error": "Forbidden", "message": f"Unauthorized facility: Return belongs to '{ret.get('warehouse_id')}', but you are assigned to '{user_facility}'."}), 403

    current_status = ret.get("status")
    if current_status == "Cancelled":
        return jsonify({"error": "Conflict", "message": f"Supplier return '{return_id}' has already been cancelled."}), 409

    if current_status != "Draft":
        return jsonify({"error": "Validation Error", "message": f"Only 'Draft' returns can be cancelled. Current status is '{current_status}'."}), 400

    data = request.get_json(silent=True) or {}
    cancellation_reason = str(data.get("cancellation_reason", "")).strip() or "Cancelled by user"

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.supplier_returns.update_one(
        {"return_id": return_id},
        {"$set": {
            "status": "Cancelled",
            "cancelled_by": g.current_user.get("user_id", "USR0001"),
            "cancelled_by_name": g.current_user.get("username", "Admin"),
            "cancelled_at": now_iso,
            "cancellation_reason": cancellation_reason,
            "updated_at": now_iso
        }}
    )

    log_supplier_return_audit(
        db=db,
        return_id=return_id,
        event_type="RETURN_CANCELLED",
        previous_status=current_status,
        new_status="Cancelled",
        actor_user_id=g.current_user.get("user_id", "USR0001"),
        actor_username=g.current_user.get("username", "Admin"),
        warehouse_id=ret.get("warehouse_id", "WH01"),
        supplier_id=ret.get("supplier_id"),
        reason=cancellation_reason,
        notes=None
    )

    updated_return = db.supplier_returns.find_one({"return_id": return_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Supplier return '{return_id}' cancelled successfully.",
        "supplier_return": updated_return
    }), 200


@bp.route("/api/supplier-returns/<return_id>/dispatch", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def dispatch_supplier_return(return_id):
    """
    E5.5.2: Dispatch an Approved supplier return.
    - THE ONLY STAGE WHERE INVENTORY IS REDUCED.
    - Requires status == 'Approved'.
    - Revalidates available warehouse stock for every SKU: (quantity_on_hand - reserved_quantity >= return_quantity).
    - NEVER consumes reserved stock.
    - Rechecks cumulative return quantities against Goods Receipt received quantities.
    - Prevents duplicate/concurrent dispatch through atomic conditional status transition.
    - Decrements quantity_on_hand; preserves reserved_quantity intact.
    - Synchronizes low_stock collection.
    - Emits one transaction per SKU line with type 'Supplier Return'.
    - Uses session transaction with compensation rollback fallback.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_return_indexes(db)
    ensure_credit_indexes(db)

    ret = db.supplier_returns.find_one({"return_id": return_id})
    if not ret:
        return jsonify({"error": "Not Found", "message": f"Supplier return '{return_id}' was not found."}), 404

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    warehouse_id = ret.get("warehouse_id", "WH01")
    warehouse_name = ret.get("warehouse_name", "Central Warehouse")

    if user_role == "Warehouse Manager":
        if warehouse_id != user_facility:
            return jsonify({"error": "Forbidden", "message": f"Unauthorized facility: Return belongs to '{warehouse_id}', but you are assigned to '{user_facility}'."}), 403

    current_status = ret.get("status")
    if current_status == "Dispatched":
        return jsonify({"error": "Conflict", "message": f"Supplier return '{return_id}' has already been dispatched."}), 409

    if current_status != "Approved":
        return jsonify({"error": "Validation Error", "message": f"Only 'Approved' returns can be dispatched. Current status is '{current_status}'."}), 400

    items = ret.get("items", [])
    if not items:
        return jsonify({"error": "Validation Error", "message": "Cannot dispatch a return with no items."}), 400

    # Aggregate quantities by SKU (in case multiple lines share an SKU)
    sku_aggregates = defaultdict(int)
    for it in items:
        sku = it["sku"]
        sku_aggregates[sku] += int(it["return_quantity"])

    # 1. Stock availability validation: (QOH - Reserved >= Required)
    for sku, needed_qty in sku_aggregates.items():
        inv = db.inventory.find_one({"sku": sku, "location_id": warehouse_id})
        if not inv:
            return jsonify({
                "error": "Validation Error",
                "message": f"Inventory record for SKU '{sku}' not found at warehouse '{warehouse_id}'."
            }), 400

        qoh = int(inv.get("quantity_on_hand", 0))
        reserved = int(inv.get("reserved_quantity", 0))
        available = qoh - reserved

        if available < needed_qty:
            return jsonify({
                "error": "Validation Error",
                "message": f"Insufficient available stock for SKU '{sku}' at warehouse '{warehouse_id}'. Available: {available} (QOH: {qoh}, Reserved: {reserved}), Required return quantity: {needed_qty}."
            }), 400

    # 2. Recheck cumulative return quantities against Goods Receipt
    gr_id = ret.get("goods_receipt_id")
    gr = db.goods_receipts.find_one({"goods_receipt_id": gr_id})
    if not gr:
        return jsonify({"error": "Validation Error", "message": f"Goods receipt '{gr_id}' not found."}), 400

    gr_items_by_sku = {it["sku"]: it for it in gr.get("received_items", []) if "sku" in it}
    for sku, needed_qty in sku_aggregates.items():
        gr_line = gr_items_by_sku.get(sku)
        if not gr_line:
            return jsonify({"error": "Validation Error", "message": f"SKU '{sku}' not found in goods receipt '{gr_id}'."}), 400
        gr_rcvd = int(gr_line.get("received_quantity", 0))
        prev_returned = get_previously_returned_quantity(db, gr_id, sku, exclude_return_id=return_id)
        if prev_returned + needed_qty > gr_rcvd:
            return jsonify({
                "error": "Validation Error",
                "message": f"Cumulative return quantity for SKU '{sku}' exceeds received quantity. Total received: {gr_rcvd}, Other returns: {prev_returned}, This return: {needed_qty}."
            }), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    current_username = g.current_user.get("username", "Admin")
    current_user_id = g.current_user.get("user_id", "USR0001")

    # Transaction Execution with compensation rollback fallback
    client = db.client
    use_session = True
    session = None
    try:
        session = client.start_session()
    except Exception:
        use_session = False

    if use_session and session is not None:
        try:
            with session.start_transaction():
                # Concurrency check & status transition
                upd_res = db.supplier_returns.update_one(
                    {"return_id": return_id, "status": "Approved"},
                    {"$set": {
                        "status": "Dispatched",
                        "dispatched_by": current_user_id,
                        "dispatched_by_name": current_username,
                        "dispatch_date": now_iso,
                        "updated_at": now_iso
                    }},
                    session=session
                )
                if upd_res.matched_count == 0 or upd_res.modified_count == 0:
                    raise ValueError(f"Supplier return '{return_id}' is no longer in Approved status or has already been dispatched.")

                # Process stock reductions and transactions per item line
                for item in items:
                    sku = item["sku"]
                    qty_to_deduct = int(item["return_quantity"])

                    # Re-verify stock in session
                    fresh_inv = db.inventory.find_one({"sku": sku, "location_id": warehouse_id}, session=session)
                    cur_qoh = int(fresh_inv.get("quantity_on_hand", 0))
                    cur_res = int(fresh_inv.get("reserved_quantity", 0))
                    if cur_qoh - cur_res < qty_to_deduct:
                        raise ValueError(f"Insufficient stock under lock for SKU '{sku}'. Available: {cur_qoh - cur_res}, Required: {qty_to_deduct}")

                    # Atomic precondition prevents concurrent deductions from breaching reserved stock
                    inv_upd = db.inventory.update_one(
                        {
                            "sku": sku,
                            "location_id": warehouse_id,
                            "$expr": {
                                "$gte": [
                                    {"$subtract": ["$quantity_on_hand", {"$max": ["$reserved_quantity", 0]}]},
                                    qty_to_deduct,
                                ]
                            },
                        },
                        {
                            "$inc": {"quantity_on_hand": -qty_to_deduct},
                            "$set": {"last_updated": now_iso}
                        },
                        session=session
                    )
                    if inv_upd.modified_count == 0:
                        raise ValueError(
                            f"Insufficient available stock under lock for SKU '{sku}' (concurrent update or reservation conflict)."
                        )

                    txn_id = generate_next_transaction_id(db, session=session)
                    txn_doc = {
                        "transaction_id": txn_id,
                        "timestamp": now_iso,
                        "sku": sku,
                        "variant_id": item.get("variant_id"),
                        "location_id": warehouse_id,
                        "location_name": warehouse_name,
                        "transaction_type": "Supplier Return",
                        "quantity_change": -qty_to_deduct,
                        "reference_id": return_id,
                        "performed_by": current_username,
                        "reason": ret.get("return_reason") or "Supplier Return Dispatch"
                    }
                    db.transactions.insert_one(txn_doc, session=session)
                    sync_low_stock(db, sku, warehouse_id, session=session)

                log_supplier_return_audit(
                    db=db,
                    return_id=return_id,
                    event_type="RETURN_DISPATCHED",
                    previous_status=current_status,
                    new_status="Dispatched",
                    actor_user_id=current_user_id,
                    actor_username=current_username,
                    warehouse_id=warehouse_id,
                    supplier_id=ret.get("supplier_id"),
                    reason=ret.get("return_reason") or "Supplier Return Dispatch",
                    notes=ret.get("notes"),
                    session=session
                )

                # Generate financial credit note for dispatched return (E5.5 Integration)
                credit_amount = round(float(ret.get("total_amount", 0.0)), 2)
                if credit_amount < 0.0:
                    raise ValueError(f"Credit amount cannot be negative ({credit_amount}).")

                # Duplicate credit check
                existing_credit = db.supplier_credits.find_one({"return_id": return_id}, session=session)
                if existing_credit:
                    raise ValueError(f"Credit note already exists for return '{return_id}'.")

                credit_id = generate_next_credit_id(db, session=session)

                # Link to invoice if exists for this PO or GR
                matching_inv = db.supplier_invoices.find_one({
                    "$or": [
                        {"purchase_order_id": ret.get("purchase_order_id")},
                        {"goods_receipt_ids": ret.get("goods_receipt_id")}
                    ]
                }, session=session)

                credit_status = "Unallocated"
                inv_id = None

                if matching_inv:
                    inv_id = matching_inv["invoice_id"]
                    credit_status = "Applied"
                    cur_credit = float(matching_inv.get("credit_amount", 0.0))
                    new_credit = round(cur_credit + credit_amount, 2)
                    cur_total = float(matching_inv.get("total_amount", 0.0))
                    cur_paid = float(matching_inv.get("paid_amount", 0.0))
                    new_outstanding = max(0.0, round(cur_total - cur_paid - new_credit, 2))
                    new_inv_status = compute_invoice_payment_status(
                        cur_total, cur_paid, matching_inv.get("due_date"), credit_amount=new_credit
                    )
                    db.supplier_invoices.update_one(
                        {"invoice_id": inv_id},
                        {
                            "$inc": {"credit_amount": credit_amount},
                            "$push": {"credit_ids": credit_id},
                            "$set": {
                                "outstanding_amount": new_outstanding,
                                "payment_status": new_inv_status,
                                "updated_at": now_iso
                            }
                        },
                        session=session
                    )

                credit_doc = {
                    "credit_id": credit_id,
                    "return_id": return_id,
                    "supplier_id": ret.get("supplier_id"),
                    "supplier_name": ret.get("supplier_name", ""),
                    "purchase_order_id": ret.get("purchase_order_id"),
                    "goods_receipt_id": ret.get("goods_receipt_id"),
                    "invoice_id": inv_id,
                    "credit_amount": credit_amount,
                    "credit_date": now_iso,
                    "status": credit_status,
                    "reason": ret.get("return_reason") or "Supplier Return Dispatch Credit",
                    "created_by": current_user_id,
                    "created_by_name": current_username,
                    "created_at": now_iso,
                    "updated_at": now_iso
                }
                db.supplier_credits.insert_one(credit_doc, session=session)

                db.supplier_returns.update_one(
                    {"return_id": return_id},
                    {"$set": {
                        "credit_id": credit_id,
                        "credit_amount": credit_amount,
                        "credit_status": credit_status,
                        "updated_at": now_iso
                    }},
                    session=session
                )

            session.end_session()

            dispatched_ret = db.supplier_returns.find_one({"return_id": return_id}, {"_id": 0})
            return jsonify({
                "success": True,
                "message": f"Supplier return '{return_id}' dispatched successfully. Stock deducted at {warehouse_name}.",
                "supplier_return": dispatched_ret
            }), 200

        except (pymongo.errors.OperationFailure, pymongo.errors.InvalidOperation):
            if session:
                try:
                    session.end_session()
                except Exception:
                    pass
            # Fall through to non-transactional with compensation
            pass
        except ValueError as v_err:
            if session:
                try:
                    session.end_session()
                except Exception:
                    pass
            return jsonify({"error": "Conflict", "message": str(v_err)}), 409
        except Exception as general_err:
            if session:
                try:
                    session.end_session()
                except Exception:
                    pass
            return jsonify({"error": "Dispatch Error", "message": f"Failed to dispatch return: {str(general_err)}"}), 500

    # Non-transactional execution with compensating rollback
    applied_stock_deductions = []
    created_txns = []
    created_credit_id = None
    updated_invoice_id = None
    orig_invoice_state = None

    # Atomic conditional update
    upd_res = db.supplier_returns.update_one(
        {"return_id": return_id, "status": "Approved"},
        {"$set": {
            "status": "Dispatched",
            "dispatched_by": current_user_id,
            "dispatched_by_name": current_username,
            "dispatch_date": now_iso,
            "updated_at": now_iso
        }}
    )
    if upd_res.matched_count == 0 or upd_res.modified_count == 0:
        return jsonify({"error": "Conflict", "message": f"Supplier return '{return_id}' is no longer in Approved status or has already been dispatched."}), 409

    try:
        for item in items:
            sku = item["sku"]
            qty_to_deduct = int(item["return_quantity"])

            fresh_inv = db.inventory.find_one({"sku": sku, "location_id": warehouse_id})
            cur_qoh = int(fresh_inv.get("quantity_on_hand", 0))
            cur_res = int(fresh_inv.get("reserved_quantity", 0))
            if cur_qoh - cur_res < qty_to_deduct:
                raise ValueError(f"Insufficient stock for SKU '{sku}'. Available: {cur_qoh - cur_res}, Required: {qty_to_deduct}")

            # Atomic precondition prevents concurrent deductions from breaching reserved stock
            inv_upd = db.inventory.update_one(
                {
                    "sku": sku,
                    "location_id": warehouse_id,
                    "$expr": {
                        "$gte": [
                            {"$subtract": ["$quantity_on_hand", {"$max": ["$reserved_quantity", 0]}]},
                            qty_to_deduct,
                        ]
                    },
                },
                {
                    "$inc": {"quantity_on_hand": -qty_to_deduct},
                    "$set": {"last_updated": now_iso}
                }
            )
            if inv_upd.modified_count == 0:
                raise ValueError(
                    f"Insufficient available stock for SKU '{sku}' (concurrent update or reservation conflict)."
                )
            applied_stock_deductions.append((sku, qty_to_deduct))

            txn_id = generate_next_transaction_id(db)
            txn_doc = {
                "transaction_id": txn_id,
                "timestamp": now_iso,
                "sku": sku,
                "variant_id": item.get("variant_id"),
                "location_id": warehouse_id,
                "location_name": warehouse_name,
                "transaction_type": "Supplier Return",
                "quantity_change": -qty_to_deduct,
                "reference_id": return_id,
                "performed_by": current_username,
                "reason": ret.get("return_reason") or "Supplier Return Dispatch"
            }
            db.transactions.insert_one(txn_doc)
            created_txns.append(txn_id)
            sync_low_stock(db, sku, warehouse_id)

        log_supplier_return_audit(
            db=db,
            return_id=return_id,
            event_type="RETURN_DISPATCHED",
            previous_status=current_status,
            new_status="Dispatched",
            actor_user_id=current_user_id,
            actor_username=current_username,
            warehouse_id=warehouse_id,
            supplier_id=ret.get("supplier_id"),
            reason=ret.get("return_reason") or "Supplier Return Dispatch",
            notes=ret.get("notes")
        )

        # Generate financial credit for dispatched return (E5.5 Integration)
        credit_amount = round(float(ret.get("total_amount", 0.0)), 2)
        if credit_amount < 0.0:
            raise ValueError(f"Credit amount cannot be negative ({credit_amount}).")

        # Duplicate credit check
        existing_credit = db.supplier_credits.find_one({"return_id": return_id})
        if existing_credit:
            raise ValueError(f"Credit note already exists for return '{return_id}'.")

        credit_id = generate_next_credit_id(db)

        matching_inv = db.supplier_invoices.find_one({
            "$or": [
                {"purchase_order_id": ret.get("purchase_order_id")},
                {"goods_receipt_ids": ret.get("goods_receipt_id")}
            ]
        })

        credit_status = "Unallocated"
        inv_id = None

        if matching_inv:
            inv_id = matching_inv["invoice_id"]
            credit_status = "Applied"
            cur_credit = float(matching_inv.get("credit_amount", 0.0))
            new_credit = round(cur_credit + credit_amount, 2)
            cur_total = float(matching_inv.get("total_amount", 0.0))
            cur_paid = float(matching_inv.get("paid_amount", 0.0))
            new_outstanding = max(0.0, round(cur_total - cur_paid - new_credit, 2))
            new_inv_status = compute_invoice_payment_status(
                cur_total, cur_paid, matching_inv.get("due_date"), credit_amount=new_credit
            )

            orig_invoice_state = {
                "outstanding_amount": matching_inv.get("outstanding_amount"),
                "payment_status": matching_inv.get("payment_status")
            }

            db.supplier_invoices.update_one(
                {"invoice_id": inv_id},
                {
                    "$inc": {"credit_amount": credit_amount},
                    "$push": {"credit_ids": credit_id},
                    "$set": {
                        "outstanding_amount": new_outstanding,
                        "payment_status": new_inv_status,
                        "updated_at": now_iso
                    }
                }
            )
            updated_invoice_id = inv_id

        credit_doc = {
            "credit_id": credit_id,
            "return_id": return_id,
            "supplier_id": ret.get("supplier_id"),
            "supplier_name": ret.get("supplier_name", ""),
            "purchase_order_id": ret.get("purchase_order_id"),
            "goods_receipt_id": ret.get("goods_receipt_id"),
            "invoice_id": inv_id,
            "credit_amount": credit_amount,
            "credit_date": now_iso,
            "status": credit_status,
            "reason": ret.get("return_reason") or "Supplier Return Dispatch Credit",
            "created_by": current_user_id,
            "created_by_name": current_username,
            "created_at": now_iso,
            "updated_at": now_iso
        }
        db.supplier_credits.insert_one(credit_doc)
        created_credit_id = credit_id

        db.supplier_returns.update_one(
            {"return_id": return_id},
            {"$set": {
                "credit_id": credit_id,
                "credit_amount": credit_amount,
                "credit_status": credit_status,
                "updated_at": now_iso
            }}
        )

        dispatched_ret = db.supplier_returns.find_one({"return_id": return_id}, {"_id": 0})
        return jsonify({
            "success": True,
            "message": f"Supplier return '{return_id}' dispatched successfully. Stock deducted at {warehouse_name}.",
            "supplier_return": dispatched_ret
        }), 200

    except Exception as exc:
        # Compensating rollback
        for sku, delta in applied_stock_deductions:
            try:
                db.inventory.update_one(
                    {"sku": sku, "location_id": warehouse_id},
                    {"$inc": {"quantity_on_hand": delta}, "$set": {"last_updated": now_iso}}
                )
                sync_low_stock(db, sku, warehouse_id)
            except Exception:
                pass

        for tid in created_txns:
            try:
                db.transactions.delete_one({"transaction_id": tid})
            except Exception:
                pass

        if created_credit_id:
            try:
                db.supplier_credits.delete_one({"credit_id": created_credit_id})
            except Exception:
                pass

        if updated_invoice_id and orig_invoice_state:
            try:
                db.supplier_invoices.update_one(
                    {"invoice_id": updated_invoice_id},
                    {
                        "$inc": {"credit_amount": -credit_amount},
                        "$pull": {"credit_ids": created_credit_id},
                        "$set": {
                            "outstanding_amount": orig_invoice_state["outstanding_amount"],
                            "payment_status": orig_invoice_state["payment_status"],
                            "updated_at": now_iso
                        }
                    }
                )
            except Exception:
                pass

        try:
            db.supplier_returns.update_one(
                {"return_id": return_id},
                {"$set": {
                    "status": "Approved",
                    "dispatched_by": None,
                    "dispatched_by_name": None,
                    "dispatch_date": None,
                    "credit_id": None,
                    "credit_amount": None,
                    "credit_status": None,
                    "updated_at": now_iso
                }}
            )
        except Exception:
            pass

        return jsonify({
            "error": "Compensation Error",
            "message": f"Dispatch failed and stock updates were rolled back: {str(exc)}"
        }), 500
