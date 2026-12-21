"""Inventory listing, excess stock, adjustment, deletion, reservations, transactions, and low-stock routes."""

import datetime
import math
import re
import time
from urllib.parse import unquote

import pymongo
from flask import Blueprint, g, jsonify, request

from auth import require_auth
from db import get_database
from excess_stock import (
    DEFAULT_FALLBACK_REORDER_LEVEL,
    EXCESS_STOCK_MULTIPLIER,
    calculate_excess_stock,
    evaluate_excess_stock_dataset,
)
from services.inventory_service import generate_next_transaction_id, sync_low_stock
from utils.helpers import sanitize_doc, sanitize_docs

bp = Blueprint("inventory_routes", __name__)

@bp.route("/api/inventory/excess-stock", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager", "Store Staff"])
def get_excess_stock():
    """
    E6 - Excess Stock Identification & Inventory Optimization Endpoint.
    Returns derived excess stock records across facilities with unreserved transferable counts.
    Respects JWT authentication, RBAC, and facility restrictions.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas"}), 503

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id", "all")

    location_id = request.args.get("location_id", "all").strip()
    category = request.args.get("category", "All").strip()
    search = request.args.get("search", "").strip()
    sort_by = request.args.get("sort_by", "excess_quantity").strip()
    sort_order = request.args.get("sort_order", "desc").strip()
    try:
        limit = int(request.args.get("limit", 100))
    except (ValueError, TypeError):
        limit = 100
    try:
        skip = int(request.args.get("skip", 0))
    except (ValueError, TypeError):
        skip = 0

    # Facility restriction: non-Admin accounts scoped to a facility can only view their own facility
    if user_role != "Admin" and user_facility and user_facility != "all":
        if location_id and location_id != "all" and location_id != user_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Facility scope mismatch: Account is restricted to facility '{user_facility}', cannot access '{location_id}'."
            }), 403
        effective_location_id = user_facility
    else:
        effective_location_id = location_id

    # Query inventory from database
    inv_query = {}
    if effective_location_id and effective_location_id != "all":
        inv_query["location_id"] = effective_location_id

    inv_items = list(db.inventory.find(inv_query, {"_id": 0}))

    # Catalog lookup for product metadata & valuation
    products = list(db.products.find({}, {"_id": 0}))
    products_map = {p.get("sku", ""): p for p in products}

    result = evaluate_excess_stock_dataset(
        inventory_items=inv_items,
        products_map=products_map,
        location_id=effective_location_id,
        category=category,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        skip=skip,
        limit=limit
    )

    return jsonify(result), 200


@bp.route("/api/inventory", methods=["GET"])
def get_inventory():
    """
    E1 - View inventory by SKU, product, and location.
    Calculates: available_quantity = quantity_on_hand - reserved_quantity.
    Supports search and filters: sku, location_id, category, search, stock_status, limit, skip.
    Enriched with E6 derived excess stock metrics (threshold, excess_quantity, transferable_excess).
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    sku = request.args.get("sku", "").strip()
    product_id = request.args.get("product_id", "").strip()
    location_id = request.args.get("location_id", "all").strip()
    category = request.args.get("category", "All").strip()
    search = request.args.get("search", "").strip()
    stock_status = request.args.get("stock_status", "all").strip()
    limit = int(request.args.get("limit", 200))
    skip = int(request.args.get("skip", 0))

    inv_match = {}
    if sku:
        inv_match["sku"] = sku
    if location_id and location_id != "all":
        inv_match["location_id"] = location_id

    pipeline = [
        {"$match": inv_match} if inv_match else {"$match": {}},
        {
            "$lookup": {
                "from": "products",
                "localField": "sku",
                "foreignField": "sku",
                "as": "product"
            }
        },
        {"$unwind": {"path": "$product", "preserveNullAndEmptyArrays": True}},
        {
            "$addFields": {
                "available_quantity": {
                    "$subtract": ["$quantity_on_hand", "$reserved_quantity"]
                },
                "product_name": "$product.product_name",
                "category": "$product.category",
                "brand": "$product.brand",
                "size": "$product.size",
                "colour": "$product.colour",
                "price_inr": "$product.price_inr",
                "style_code": "$product.style_code",
                "stock_status": {
                    "$cond": {
                        "if": {"$eq": ["$quantity_on_hand", 0]},
                        "then": "OUT_OF_STOCK",
                        "else": {
                            "$cond": {
                                "if": {"$lte": ["$quantity_on_hand", "$reorder_level"]},
                                "then": "LOW_STOCK",
                                "else": "NORMAL"
                            }
                        }
                    }
                }
            }
        }
    ]

    post_match = {}
    if category and category != "All":
        post_match["category"] = category
    if search:
        regex = re.compile(re.escape(search), re.IGNORECASE)
        post_match["$or"] = [
            {"sku": regex},
            {"product_name": regex},
            {"brand": regex},
            {"category": regex},
            {"location_name": regex},
            {"location_id": regex}
        ]

    is_excess_filter = stock_status and stock_status.lower() in ["excess", "excess_stock"]
    if stock_status and stock_status != "all" and not is_excess_filter:
        post_match["stock_status"] = stock_status.upper()

    if post_match:
        pipeline.append({"$match": post_match})

    pipeline.append({"$project": {"product": 0, "_id": 0}})
    pipeline.append({"$sort": {"sku": 1, "location_id": 1}})

    if not is_excess_filter:
        pipeline.append({"$skip": skip})
        pipeline.append({"$limit": limit})

    raw_items = list(db.inventory.aggregate(pipeline))

    # Enrich with derived E6 excess stock metrics
    enriched_items = []
    for item in raw_items:
        qoh = item.get("quantity_on_hand", 0)
        rl = item.get("reorder_level", DEFAULT_FALLBACK_REORDER_LEVEL)
        res = item.get("reserved_quantity", 0)
        calc = calculate_excess_stock(qoh, rl, res)
        item["reorder_level"] = calc["reorder_level"]
        item["excess_threshold"] = calc["excess_threshold"]
        item["is_excess"] = calc["is_excess"]
        item["excess_quantity"] = calc["excess_quantity"]
        item["transferable_excess"] = calc["transferable_excess"]
        if is_excess_filter:
            if calc["is_excess"]:
                item["stock_status"] = "EXCESS_STOCK"
                enriched_items.append(item)
        else:
            enriched_items.append(item)

    if is_excess_filter:
        if limit > 0:
            enriched_items = enriched_items[skip:skip + limit]
        else:
            enriched_items = enriched_items[skip:]

    return jsonify(enriched_items), 200


@bp.route("/api/inventory/adjust", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager"])
def adjust_inventory():
    """
    E1 - Controlled stock adjustment operation.
    Validates:
      - Required non-empty audit reason.
      - SKU and location existence.
      - Non-zero integer quantity delta.
      - Resulting stock cannot be negative (quantity_on_hand + delta >= 0).
      - Resulting stock cannot fall below reserved quantity (quantity_on_hand + delta >= reserved_quantity).
    Guarantees:
      - Atomic MongoDB update with $expr precondition filter prevents race conditions.
      - Multi-document ACID transactions across inventory, transactions, and low_stock (with safe compensation fallback).
      - Consistent audit ledger entry inserted into transactions collection.
      - Automatic synchronization of low_stock collection alerts.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas"}), 503

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Bad Request", "message": "Expected JSON payload"}), 400

    sku = str(data.get("sku", "")).strip()
    location_id = str(data.get("location_id", "")).strip()
    reason = str(data.get("reason", "")).strip()
    reference_id = str(data.get("reference_id", "")).strip()

    # Verified caller identity and facility scope from JWT token
    caller = g.current_user
    caller_role = caller.get("role")
    caller_facility = caller.get("facility_id", "all")

    if caller_role != "Admin" and caller_facility != "all":
        if location_id != caller_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Facility scope mismatch: Account restricted to facility '{caller_facility}', cannot adjust inventory at '{location_id}'."
            }), 403

    performed_by = caller.get("username", "System")

    # 1. Validation: required fields
    if not sku:
        return jsonify({"error": "Validation Error", "message": "SKU identifier is strictly required"}), 400
    if not location_id:
        return jsonify({"error": "Validation Error", "message": "Location identifier is strictly required"}), 400
    if not reason:
        return jsonify({
            "error": "Validation Error",
            "message": "Audit reason is strictly required for all stock adjustments"
        }), 400

    # 2. Extract and validate delta
    quantity_delta = None
    if "quantity_delta" in data:
        try:
            quantity_delta = int(data["quantity_delta"])
        except (ValueError, TypeError):
            return jsonify({"error": "Validation Error", "message": "quantity_delta must be an integer"}), 400
    elif "new_quantity" in data:
        try:
            new_qty_target = int(data["new_quantity"])
        except (ValueError, TypeError):
            return jsonify({"error": "Validation Error", "message": "new_quantity must be an integer"}), 400
    elif "adjustment_type" in data and "quantity" in data:
        adj_type = str(data["adjustment_type"]).lower().strip()
        try:
            qty_val = int(data["quantity"])
            if qty_val <= 0:
                return jsonify({"error": "Validation Error", "message": "Quantity must be greater than zero"}), 400
            quantity_delta = qty_val if adj_type in ["add", "inbound", "surplus"] else -qty_val
        except (ValueError, TypeError):
            return jsonify({"error": "Validation Error", "message": "quantity must be an integer"}), 400
    else:
        return jsonify({
            "error": "Validation Error",
            "message": "Must provide 'quantity_delta', 'new_quantity', or 'adjustment_type' with 'quantity'"
        }), 400

    # 3. Locate existing inventory record
    inv = db.inventory.find_one({"sku": sku, "location_id": location_id})
    if not inv:
        return jsonify({
            "error": "Not Found",
            "message": f"Inventory record for SKU '{sku}' at facility '{location_id}' not found"
        }), 404

    current_qoh = int(inv.get("quantity_on_hand", 0))
    reserved = int(inv.get("reserved_quantity", 0))
    reorder_level = int(inv.get("reorder_level", 12))

    if quantity_delta is None and "new_quantity" in data:
        quantity_delta = new_qty_target - current_qoh

    if quantity_delta == 0:
        return jsonify({
            "error": "Validation Error",
            "message": "Adjustment quantity delta cannot be zero (new quantity matches current on-hand)"
        }), 400

    new_qoh = current_qoh + quantity_delta

    # 4. Strict business rules validation (Never allow frontend to bypass backend)
    if new_qoh < 0:
        return jsonify({
            "error": "Invalid Stock Level",
            "message": f"Adjustment rejected: resulting stock on hand cannot be negative (current on-hand: {current_qoh}, delta: {quantity_delta:+d}, resulting: {new_qoh}, minimum: 0)"
        }), 400

    if new_qoh < reserved:
        return jsonify({
            "error": "Reserved Stock Conflict",
            "message": f"Adjustment rejected: resulting stock on hand ({new_qoh}) cannot fall below reserved quantity ({reserved}). Available stock cannot be negative (current available: {current_qoh - reserved}, requested delta: {quantity_delta:+d})."
        }), 400

    # 5. Atomic Update with Precondition & Consistency Guarantee
    # Atomic filter ensures that even under concurrent requests, stock cannot fall below reserved or 0
    atomic_filter = {
        "sku": sku,
        "location_id": location_id,
        "$expr": {
            "$and": [
                {"$gte": [{"$add": ["$quantity_on_hand", quantity_delta]}, 0]},
                {"$gte": [{"$add": ["$quantity_on_hand", quantity_delta]}, {"$max": ["$reserved_quantity", 0]}]}
            ]
        }
    }

    client = db.client
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ref = reference_id if reference_id else f"ADJ-{int(time.time())}"

    # Try executing with MongoDB multi-document ACID transaction
    try:
        with client.start_session() as session:
            with session.start_transaction():
                # Step A: Atomic precondition update
                up_res = db.inventory.update_one(
                    atomic_filter,
                    {
                        "$inc": {"quantity_on_hand": quantity_delta},
                        "$set": {"last_updated": now_iso}
                    },
                    session=session
                )
                if up_res.modified_count == 0:
                    session.abort_transaction()
                    return jsonify({
                        "error": "Concurrency Conflict",
                        "message": "Stock adjustment rejected due to concurrent modification or insufficient available stock."
                    }), 409

                # Step B: Insert audit transaction record
                txn_id = generate_next_transaction_id(db, session=session)
                audit_record = {
                    "transaction_id": txn_id,
                    "timestamp": now_iso,
                    "sku": sku,
                    "variant_id": inv.get("variant_id"),
                    "location_id": location_id,
                    "location_name": inv.get("location_name"),
                    "transaction_type": "Adjustment",
                    "quantity_change": quantity_delta,
                    "reference_id": ref,
                    "performed_by": performed_by,
                    "reason": reason
                }
                db.transactions.insert_one(audit_record, session=session)

                # Step C: Synchronize low_stock collection
                if new_qoh <= reorder_level:
                    stock_status = "OUT_OF_STOCK" if new_qoh == 0 else "LOW_STOCK"
                    db.low_stock.update_one(
                        {"sku": sku, "location_id": location_id},
                        {
                            "$set": {
                                "sku": sku,
                                "variant_id": inv.get("variant_id"),
                                "location_id": location_id,
                                "location_name": inv.get("location_name"),
                                "quantity_on_hand": new_qoh,
                                "reserved_quantity": reserved,
                                "reorder_level": reorder_level,
                                "stock_status": stock_status,
                                "last_updated": now_iso
                            }
                        },
                        upsert=True,
                        session=session
                    )
                else:
                    db.low_stock.delete_one({"sku": sku, "location_id": location_id}, session=session)

        # Successful transaction commit
        return jsonify({
            "success": True,
            "message": f"Successfully adjusted stock for SKU '{sku}' at {inv.get('location_name')} by {quantity_delta:+d} units.",
            "inventory": {
                "sku": sku,
                "variant_id": inv.get("variant_id"),
                "location_id": location_id,
                "location_name": inv.get("location_name"),
                "previous_quantity_on_hand": current_qoh,
                "quantity_on_hand": new_qoh,
                "reserved_quantity": reserved,
                "available_quantity": new_qoh - reserved,
                "reorder_level": reorder_level,
                "last_updated": now_iso
            },
            "transaction": sanitize_doc(audit_record)
        }), 200

    except (pymongo.errors.OperationFailure, pymongo.errors.InvalidOperation) as op_err:
        # Fallback for deployments without multi-document transaction support
        # Safe 2-step atomic update with compensation rollback
        up_res = db.inventory.update_one(
            atomic_filter,
            {
                "$inc": {"quantity_on_hand": quantity_delta},
                "$set": {"last_updated": now_iso}
            }
        )
        if up_res.modified_count == 0:
            return jsonify({
                "error": "Concurrency Conflict",
                "message": "Stock adjustment rejected due to concurrent modification or insufficient available stock."
            }), 409

        txn_id = generate_next_transaction_id(db)
        audit_record = {
            "transaction_id": txn_id,
            "timestamp": now_iso,
            "sku": sku,
            "variant_id": inv.get("variant_id"),
            "location_id": location_id,
            "location_name": inv.get("location_name"),
            "transaction_type": "Adjustment",
            "quantity_change": quantity_delta,
            "reference_id": ref,
            "performed_by": performed_by,
            "reason": reason
        }

        try:
            db.transactions.insert_one(audit_record)
        except Exception as tx_err:
            # Compensating rollback action
            db.inventory.update_one(
                {"sku": sku, "location_id": location_id},
                {"$inc": {"quantity_on_hand": -quantity_delta}}
            )
            return jsonify({
                "error": "Audit Log Failure",
                "message": f"Failed to record audit transaction; stock modification rolled back: {str(tx_err)}"
            }), 500

        # Sync low stock
        if new_qoh <= reorder_level:
            stock_status = "OUT_OF_STOCK" if new_qoh == 0 else "LOW_STOCK"
            db.low_stock.update_one(
                {"sku": sku, "location_id": location_id},
                {
                    "$set": {
                        "sku": sku,
                        "variant_id": inv.get("variant_id"),
                        "location_id": location_id,
                        "location_name": inv.get("location_name"),
                        "quantity_on_hand": new_qoh,
                        "reserved_quantity": reserved,
                        "reorder_level": reorder_level,
                        "stock_status": stock_status,
                        "last_updated": now_iso
                    }
                },
                upsert=True
            )
        else:
            db.low_stock.delete_one({"sku": sku, "location_id": location_id})

        return jsonify({
            "success": True,
            "message": f"Successfully adjusted stock for SKU '{sku}' at {inv.get('location_name')} by {quantity_delta:+d} units (standalone mode).",
            "inventory": {
                "sku": sku,
                "variant_id": inv.get("variant_id"),
                "location_id": location_id,
                "location_name": inv.get("location_name"),
                "previous_quantity_on_hand": current_qoh,
                "quantity_on_hand": new_qoh,
                "reserved_quantity": reserved,
                "available_quantity": new_qoh - reserved,
                "reorder_level": reorder_level,
                "last_updated": now_iso
            },
            "transaction": sanitize_doc(audit_record)
        }), 200


@bp.route("/api/inventory/<path:sku>/<location_id>", methods=["DELETE"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def delete_inventory_record(sku, location_id):
    """
    E1 / FR-04: Delete inventory record when stock reaches zero.
    Validates:
      - Inventory record exists.
      - quantity_on_hand == 0 (cannot delete active stock per FR-04).
      - reserved_quantity == 0 (cannot delete stock with active reservations).
      - No active pending/approved stock requests involving this SKU and location.
      - No active in-transit transfers involving this SKU and location.
      - Inserts audit transaction in transactions collection.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas"}), 503

    sku = unquote(sku).strip()
    location_id = location_id.strip()

    caller = g.current_user
    caller_role = caller.get("role")
    caller_facility = caller.get("facility_id", "all")

    if caller_role != "Admin" and caller_facility != "all":
        if location_id != caller_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Facility scope mismatch: Account restricted to facility '{caller_facility}', cannot delete inventory at '{location_id}'."
            }), 403

    performed_by = caller.get("username", "System")
    data = request.get_json(silent=True) or {}
    reason = str(data.get("reason", "Zero-stock inventory record retired")).strip()

    inv = db.inventory.find_one({"sku": sku, "location_id": location_id})
    if not inv:
        return jsonify({
            "error": "Not Found",
            "message": f"Inventory record for SKU '{sku}' at facility '{location_id}' not found."
        }), 404

    qoh = int(inv.get("quantity_on_hand", 0))
    res = int(inv.get("reserved_quantity", 0))

    if qoh > 0:
        return jsonify({
            "error": "Active Stock Conflict",
            "message": f"Cannot delete inventory record: current on-hand stock is {qoh}. Stock must be 0 before deletion (per FR-04)."
        }), 400

    if res > 0:
        return jsonify({
            "error": "Reserved Stock Conflict",
            "message": f"Cannot delete inventory record: reserved quantity is {res}. Active reservations must be fulfilled or cancelled first."
        }), 400

    # Check for active stock requests involving this SKU and location
    active_req = db.stock_requests.find_one({
        "sku": sku,
        "$or": [{"source_location_id": location_id}, {"destination_location_id": location_id}],
        "status": {"$in": ["Pending", "Approved", "In-Transit"]}
    })
    if active_req:
        return jsonify({
            "error": "Active Request Conflict",
            "message": f"Cannot delete inventory record: active stock request ({active_req.get('request_id')}) exists involving this SKU and facility."
        }), 409

    # Check for active in-transit transfers involving this SKU and location
    active_txn = db.transfers.find_one({
        "sku": sku,
        "$or": [{"source_location_id": location_id}, {"destination_location_id": location_id}],
        "status": "In-Transit"
    })
    if active_txn:
        return jsonify({
            "error": "Active Transfer Conflict",
            "message": f"Cannot delete inventory record: active transfer ({active_txn.get('transfer_id')}) is currently in transit."
        }), 409

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Safely delete inventory record and low stock record
    db.inventory.delete_one({"sku": sku, "location_id": location_id})
    db.low_stock.delete_one({"sku": sku, "location_id": location_id})

    # Log audit transaction
    txn_id = generate_next_transaction_id(db)
    audit_record = {
        "transaction_id": txn_id,
        "timestamp": now_iso,
        "sku": sku,
        "variant_id": inv.get("variant_id"),
        "location_id": location_id,
        "location_name": inv.get("location_name"),
        "transaction_type": "Deletion",
        "quantity_change": 0,
        "reference_id": f"DEL-{sku}-{location_id}",
        "performed_by": performed_by,
        "reason": reason
    }
    db.transactions.insert_one(audit_record)

    return jsonify({
        "success": True,
        "message": f"Inventory record for SKU '{sku}' at facility '{location_id}' safely deleted.",
        "transaction_id": txn_id
    }), 200



@bp.route("/api/reservations", methods=["GET"])
def get_reservations():
    """Get stock reservations with optional status, SKU, and location filters."""
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    status = request.args.get("status")
    request_id = request.args.get("request_id")
    sku = request.args.get("sku")
    warehouse_id = request.args.get("warehouse_id")
    limit = int(request.args.get("limit", 150))

    query = {}
    if status and status != "all":
        query["status"] = {"$regex": f"^{re.escape(status)}$", "$options": "i"}
    if request_id:
        query["request_id"] = request_id
    if sku:
        query["sku"] = sku
    if warehouse_id and warehouse_id != "all":
        query["warehouse_id"] = warehouse_id

    reservations = list(db.reservations.find(query, {"_id": 0}).sort("reserved_date", -1).limit(limit))
    return jsonify(sanitize_docs(reservations)), 200


@bp.route("/api/transactions", methods=["GET"])
def get_transactions():
    """Get immutable stock transactions audit ledger with optional type and location filters."""
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    tx_type = request.args.get("type")
    location_id = request.args.get("location_id")
    search = request.args.get("search", "").strip()
    limit = int(request.args.get("limit", 150))

    query = {}
    if tx_type and tx_type != "all":
        query["transaction_type"] = tx_type
    if location_id and location_id != "all":
        query["location_id"] = location_id
    if search:
        regex = re.compile(re.escape(search), re.IGNORECASE)
        query["$or"] = [
            {"sku": regex},
            {"transaction_id": regex},
            {"reference_id": regex},
            {"performed_by": regex}
        ]

    transactions = list(db.transactions.find(query, {"_id": 0}).sort("timestamp", -1).limit(limit))
    return jsonify(sanitize_docs(transactions)), 200


@bp.route("/api/low-stock", methods=["GET"])
def get_low_stock():
    """Get low-stock safety threshold radar items."""
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    location_id = request.args.get("location_id")
    limit = int(request.args.get("limit", 100))

    query = {}
    if location_id and location_id != "all":
        query["location_id"] = location_id

    low_stock_items = list(db.low_stock.find(query, {"_id": 0}).limit(limit))
    return jsonify(sanitize_docs(low_stock_items)), 200
