"""Goods receipt and inward stock routes (E5.3)."""

import datetime
import re

import pymongo
from flask import Blueprint, g, jsonify, request

from auth import require_auth
from db import ensure_gr_indexes, ensure_po_indexes, get_database
from services.inventory_service import (
    generate_next_gr_id,
    generate_next_transaction_id,
    sync_low_stock,
)

bp = Blueprint("goods_receipt_routes", __name__)

# =====================================================================
# E5.3: GOODS RECEIPT & INWARD STOCK MANAGEMENT MODULE
# =====================================================================


@bp.route("/api/goods-receipts/eligible-pos", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def list_eligible_purchase_orders():
    """
    List purchase orders eligible for goods receipt (status Approved or Partially Received).
    Enforces facility scoping for Warehouse Manager.
    Calculates outstanding quantity per item.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_po_indexes(db)
    ensure_gr_indexes(db)

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")

    query = {"status": {"$in": ["Approved", "Partially Received"]}}

    if user_role == "Warehouse Manager":
        if not user_facility or user_facility == "all":
            return jsonify({
                "error": "Forbidden",
                "message": "Warehouse Manager has no assigned warehouse facility."
            }), 403
        query["destination_location_id"] = user_facility
    else:
        # Admin can filter by warehouse if query param provided
        wh_param = request.args.get("warehouse_id", "").strip()
        if wh_param and wh_param.lower() != "all":
            query["destination_location_id"] = wh_param

    pos = list(db.purchase_orders.find(query, {"_id": 0}).sort("created_at", -1))

    # Enrich POs with computed quantities
    eligible_pos = []
    for po in pos:
        items = po.get("items", [])
        enriched_items = []
        has_outstanding = False
        for it in items:
            ordered = int(it.get("quantity", 0))
            prev_rcvd = int(it.get("received_quantity", 0))
            outstanding = max(0, ordered - prev_rcvd)
            if outstanding > 0:
                has_outstanding = True
            enriched_items.append({
                **it,
                "ordered_quantity": ordered,
                "previously_received_quantity": prev_rcvd,
                "outstanding_quantity": outstanding
            })
        if has_outstanding:
            po["items"] = enriched_items
            eligible_pos.append(po)

    return jsonify({
        "success": True,
        "count": len(eligible_pos),
        "purchase_orders": eligible_pos
    }), 200


@bp.route("/api/goods-receipts", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def list_goods_receipts():
    """
    List all goods receipts with optional filters.
    Enforces facility scoping: Warehouse Manager can only view receipts for their assigned warehouse.
    Admin can view any warehouse or all warehouses.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_gr_indexes(db)

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")

    warehouse_param = request.args.get("warehouse_id", "").strip()
    po_param = request.args.get("purchase_order_id", "").strip()
    supplier_param = request.args.get("supplier_id", "").strip()
    search_query = request.args.get("search", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()

    filter_criteria = {}

    # Facility Scoping
    if user_role == "Warehouse Manager":
        if not user_facility or user_facility == "all":
            return jsonify({
                "error": "Forbidden",
                "message": "Warehouse Manager has no assigned warehouse facility."
            }), 403
        if warehouse_param and warehouse_param != user_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Unauthorized facility access: Warehouse Manager is assigned to '{user_facility}'."
            }), 403
        filter_criteria["warehouse_id"] = user_facility
    else:
        # Admin
        if warehouse_param and warehouse_param.lower() != "all":
            filter_criteria["warehouse_id"] = warehouse_param

    if po_param:
        filter_criteria["purchase_order_id"] = po_param

    if supplier_param:
        filter_criteria["supplier_id"] = supplier_param

    if start_date or end_date:
        date_filter = {}
        if start_date:
            date_filter["$gte"] = start_date
        if end_date:
            date_filter["$lte"] = end_date
        filter_criteria["receipt_date"] = date_filter

    if search_query:
        escaped_query = re.escape(search_query)
        search_regex = {"$regex": escaped_query, "$options": "i"}
        filter_criteria["$or"] = [
            {"goods_receipt_id": search_regex},
            {"purchase_order_id": search_regex},
            {"supplier_id": search_regex},
            {"supplier_name": search_regex},
            {"warehouse_name": search_regex},
            {"notes": search_regex}
        ]

    receipts = list(db.goods_receipts.find(filter_criteria, {"_id": 0}).sort("created_at", -1))

    return jsonify({
        "success": True,
        "count": len(receipts),
        "goods_receipts": receipts
    }), 200


@bp.route("/api/goods-receipts/<receipt_id>", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_goods_receipt_detail(receipt_id):
    """
    Retrieve single goods receipt details by goods_receipt_id.
    Authorized for Admin and Warehouse Manager (facility-scoped).
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_gr_indexes(db)

    receipt = db.goods_receipts.find_one({"goods_receipt_id": receipt_id}, {"_id": 0})
    if not receipt:
        return jsonify({
            "error": "Not Found",
            "message": f"Goods receipt '{receipt_id}' was not found."
        }), 404

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    if user_role == "Warehouse Manager":
        if receipt.get("warehouse_id") != user_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Unauthorized facility access: Goods receipt belongs to warehouse '{receipt.get('warehouse_id')}', but you are assigned to '{user_facility}'."
            }), 403

    return jsonify({
        "success": True,
        "goods_receipt": receipt
    }), 200


@bp.route("/api/goods-receipts", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def create_goods_receipt():
    """
    E5.3: Process Goods Receipt & Inward Stock.
    Receives goods against an Approved or Partially Received PO.
    - Validates received quantities (non-negative integer, <= outstanding, at least 1 positive).
    - Increases quantity_on_hand at destination warehouse.
    - Preserves reserved_quantity and store inventory unchanged.
    - Generates corresponding audit transactions.
    - Updates PO item received quantities and PO status (Partially Received or Received).
    - Atomic execution with compensation rollback fallback.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_gr_indexes(db)
    ensure_po_indexes(db)

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({
            "error": "Bad Request",
            "message": "Expected JSON payload with goods receipt details."
        }), 400

    po_id = str(data.get("purchase_order_id", "")).strip()
    if not po_id:
        return jsonify({"error": "Validation Error", "message": "'purchase_order_id' is required."}), 400

    warehouse_id = str(data.get("warehouse_id", "")).strip()
    if not warehouse_id:
        return jsonify({"error": "Validation Error", "message": "'warehouse_id' is required."}), 400

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")

    # Facility scoping check
    if user_role == "Warehouse Manager":
        if not user_facility or warehouse_id != user_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Unauthorized facility: Warehouse Manager can only receive goods into assigned warehouse '{user_facility}'."
            }), 403

    # Fetch PO
    po = db.purchase_orders.find_one({"purchase_order_id": po_id})
    if not po:
        return jsonify({
            "error": "Not Found",
            "message": f"Purchase order '{po_id}' was not found."
        }), 404

    # Validate PO status
    po_status = po.get("status")
    if po_status not in ["Approved", "Partially Received"]:
        return jsonify({
            "error": "Validation Error",
            "message": f"Cannot receive goods against purchase order with status '{po_status}'. PO must be 'Approved' or 'Partially Received'."
        }), 400

    # Validate destination warehouse
    po_dest = po.get("destination_location_id")
    if warehouse_id != po_dest:
        return jsonify({
            "error": "Validation Error",
            "message": f"Selected warehouse '{warehouse_id}' does not match purchase order destination '{po_dest}'."
        }), 400

    wh_doc = db.locations.find_one({"location_id": warehouse_id})
    if not wh_doc or wh_doc.get("location_type") != "Warehouse":
        return jsonify({
            "error": "Validation Error",
            "message": f"Destination '{warehouse_id}' is not a valid warehouse location."
        }), 400
    wh_name = wh_doc.get("location_name", "Central Warehouse")

    # Validate items
    raw_items = data.get("received_items")
    if not raw_items or not isinstance(raw_items, list):
        return jsonify({
            "error": "Validation Error",
            "message": "'received_items' must be a non-empty list of product lines."
        }), 400

    po_items_by_sku = {it["sku"]: it for it in po.get("items", [])}
    total_received_qty = 0
    items_to_process = []

    for idx, r_item in enumerate(raw_items):
        if not isinstance(r_item, dict):
            return jsonify({"error": "Validation Error", "message": f"Item at index {idx} must be an object."}), 400

        sku = str(r_item.get("sku", "")).strip()
        if not sku:
            return jsonify({"error": "Validation Error", "message": f"Item at index {idx} is missing 'sku'."}), 400

        if sku not in po_items_by_sku:
            return jsonify({
                "error": "Validation Error",
                "message": f"SKU '{sku}' is not part of purchase order '{po_id}'."
            }), 400

        po_line = po_items_by_sku[sku]
        ordered_qty = int(po_line.get("quantity", 0))
        previously_rcvd = int(po_line.get("received_quantity", 0))
        outstanding_qty = max(0, ordered_qty - previously_rcvd)

        qty_raw = r_item.get("received_quantity")
        if isinstance(qty_raw, bool) or not isinstance(qty_raw, int):
            return jsonify({
                "error": "Validation Error",
                "message": f"Received quantity for SKU '{sku}' must be an integer."
            }), 400

        if qty_raw < 0:
            return jsonify({
                "error": "Validation Error",
                "message": f"Received quantity for SKU '{sku}' cannot be negative."
            }), 400

        if qty_raw > 0:
            if outstanding_qty <= 0:
                return jsonify({
                    "error": "Validation Error",
                    "message": f"Item SKU '{sku}' has already been fully received (Ordered: {ordered_qty}, Previously Received: {previously_rcvd})."
                }), 400

            if qty_raw > outstanding_qty:
                return jsonify({
                    "error": "Validation Error",
                    "message": f"Received quantity ({qty_raw}) exceeds outstanding quantity ({outstanding_qty}) for SKU '{sku}'."
                }), 400

            # Verify existing inventory record exists at warehouse
            inv_rec = db.inventory.find_one({"sku": sku, "location_id": warehouse_id})
            if not inv_rec:
                return jsonify({
                    "error": "Validation Error",
                    "message": f"Missing inventory record for SKU '{sku}' at warehouse '{warehouse_id}'. Cannot process receipt without an existing inventory record."
                }), 400

            unit_price = float(po_line.get("unit_price", 0.0))
            line_total = round(qty_raw * unit_price, 2)
            items_to_process.append({
                "sku": sku,
                "variant_id": po_line.get("variant_id"),
                "product_name": po_line.get("product_name"),
                "ordered_quantity": ordered_qty,
                "previously_received_quantity": previously_rcvd,
                "received_quantity": qty_raw,
                "unit_price": unit_price,
                "line_total": line_total
            })
            total_received_qty += qty_raw

    if total_received_qty <= 0:
        return jsonify({
            "error": "Validation Error",
            "message": "At least one item must have a received quantity greater than zero."
        }), 400

    notes = str(data.get("notes", "")).strip() or None
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    current_username = g.current_user.get("username", "Admin")
    current_user_id = g.current_user.get("user_id", "USR0001")

    # Execution with Transaction / Compensation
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
                # Step 1: Generate unique GR ID
                gr_id = generate_next_gr_id(db, session=session)

                # Step 2: Update inventory, create transactions, sync low stock
                for item in items_to_process:
                    sku = item["sku"]
                    rcvd_qty = item["received_quantity"]

                    # Increase quantity_on_hand; do NOT modify reserved_quantity
                    db.inventory.update_one(
                        {"sku": sku, "location_id": warehouse_id},
                        {
                            "$inc": {"quantity_on_hand": rcvd_qty},
                            "$set": {"last_updated": now_iso}
                        },
                        session=session
                    )

                    txn_id = generate_next_transaction_id(db, session=session)
                    txn_doc = {
                        "transaction_id": txn_id,
                        "timestamp": now_iso,
                        "sku": sku,
                        "variant_id": item["variant_id"],
                        "location_id": warehouse_id,
                        "location_name": wh_name,
                        "transaction_type": "Goods Receipt",
                        "quantity_change": rcvd_qty,
                        "reference_id": gr_id,
                        "performed_by": current_username,
                        "reason": "Purchase Order Goods Receipt"
                    }
                    db.transactions.insert_one(txn_doc, session=session)
                    sync_low_stock(db, sku, warehouse_id, session=session)

                # Step 3: Update PO item received quantities and overall PO status
                rcvd_map = {it["sku"]: it["received_quantity"] for it in items_to_process}
                updated_po_items = []
                all_received = True

                for po_item in po.get("items", []):
                    item_sku = po_item["sku"]
                    current_rcvd = int(po_item.get("received_quantity", 0))
                    increment = rcvd_map.get(item_sku, 0)
                    new_rcvd = current_rcvd + increment
                    ordered = int(po_item.get("quantity", 0))

                    if new_rcvd < ordered:
                        all_received = False

                    po_item_copy = dict(po_item)
                    po_item_copy["received_quantity"] = new_rcvd
                    updated_po_items.append(po_item_copy)

                new_po_status = "Received" if all_received else "Partially Received"
                db.purchase_orders.update_one(
                    {"purchase_order_id": po_id},
                    {
                        "$set": {
                            "status": new_po_status,
                            "items": updated_po_items,
                            "updated_at": now_iso
                        }
                    },
                    session=session
                )

                # Step 4: Insert goods receipt record
                gr_doc = {
                    "goods_receipt_id": gr_id,
                    "purchase_order_id": po_id,
                    "supplier_id": po.get("supplier_id"),
                    "supplier_name": po.get("supplier_name"),
                    "warehouse_id": warehouse_id,
                    "warehouse_name": wh_name,
                    "receipt_date": now_iso,
                    "received_items": items_to_process,
                    "total_received_quantity": total_received_qty,
                    "notes": notes,
                    "status": "Completed",
                    "received_by": current_user_id,
                    "received_by_name": current_username,
                    "created_at": now_iso
                }
                db.goods_receipts.insert_one(gr_doc, session=session)

            session.end_session()

            created_gr = db.goods_receipts.find_one({"goods_receipt_id": gr_id}, {"_id": 0})
            updated_po = db.purchase_orders.find_one({"purchase_order_id": po_id}, {"_id": 0})
            return jsonify({
                "success": True,
                "message": f"Goods receipt '{gr_id}' processed successfully. Stock updated at {wh_name}.",
                "goods_receipt": created_gr,
                "purchase_order_status": new_po_status,
                "purchase_order": updated_po
            }), 201

        except (pymongo.errors.OperationFailure, pymongo.errors.InvalidOperation) as session_err:
            if session:
                try:
                    session.end_session()
                except Exception:
                    pass
            # Fall through to non-transactional with compensation
            pass
        except Exception as general_err:
            if session:
                try:
                    session.end_session()
                except Exception:
                    pass
            return jsonify({
                "error": "Transaction Error",
                "message": f"Failed to process goods receipt: {str(general_err)}"
            }), 500

    # Non-transactional fallback with compensating rollback
    applied_inv_updates = []
    created_txns = []
    gr_id = generate_next_gr_id(db)

    try:
        # Step 1: Inventory increments and transactions
        for item in items_to_process:
            sku = item["sku"]
            rcvd_qty = item["received_quantity"]

            db.inventory.update_one(
                {"sku": sku, "location_id": warehouse_id},
                {
                    "$inc": {"quantity_on_hand": rcvd_qty},
                    "$set": {"last_updated": now_iso}
                }
            )
            applied_inv_updates.append((sku, rcvd_qty))

            txn_id = generate_next_transaction_id(db)
            txn_doc = {
                "transaction_id": txn_id,
                "timestamp": now_iso,
                "sku": sku,
                "variant_id": item["variant_id"],
                "location_id": warehouse_id,
                "location_name": wh_name,
                "transaction_type": "Goods Receipt",
                "quantity_change": rcvd_qty,
                "reference_id": gr_id,
                "performed_by": current_username,
                "reason": "Purchase Order Goods Receipt"
            }
            db.transactions.insert_one(txn_doc)
            created_txns.append(txn_id)
            sync_low_stock(db, sku, warehouse_id)

        # Step 2: Update PO
        rcvd_map = {it["sku"]: it["received_quantity"] for it in items_to_process}
        updated_po_items = []
        all_received = True

        for po_item in po.get("items", []):
            item_sku = po_item["sku"]
            current_rcvd = int(po_item.get("received_quantity", 0))
            increment = rcvd_map.get(item_sku, 0)
            new_rcvd = current_rcvd + increment
            ordered = int(po_item.get("quantity", 0))

            if new_rcvd < ordered:
                all_received = False

            po_item_copy = dict(po_item)
            po_item_copy["received_quantity"] = new_rcvd
            updated_po_items.append(po_item_copy)

        new_po_status = "Received" if all_received else "Partially Received"
        db.purchase_orders.update_one(
            {"purchase_order_id": po_id},
            {
                "$set": {
                    "status": new_po_status,
                    "items": updated_po_items,
                    "updated_at": now_iso
                }
            }
        )

        # Step 3: Insert Goods Receipt
        gr_doc = {
            "goods_receipt_id": gr_id,
            "purchase_order_id": po_id,
            "supplier_id": po.get("supplier_id"),
            "supplier_name": po.get("supplier_name"),
            "warehouse_id": warehouse_id,
            "warehouse_name": wh_name,
            "receipt_date": now_iso,
            "received_items": items_to_process,
            "total_received_quantity": total_received_qty,
            "notes": notes,
            "status": "Completed",
            "received_by": current_user_id,
            "received_by_name": current_username,
            "created_at": now_iso
        }
        db.goods_receipts.insert_one(gr_doc)

        created_gr = db.goods_receipts.find_one({"goods_receipt_id": gr_id}, {"_id": 0})
        updated_po = db.purchase_orders.find_one({"purchase_order_id": po_id}, {"_id": 0})
        return jsonify({
            "success": True,
            "message": f"Goods receipt '{gr_id}' processed successfully. Stock updated at {wh_name}.",
            "goods_receipt": created_gr,
            "purchase_order_status": new_po_status,
            "purchase_order": updated_po
        }), 201

    except Exception as exc:
        # Compensating rollback: Revert inventory updates and purge audit records
        for sku, delta in applied_inv_updates:
            try:
                db.inventory.update_one(
                    {"sku": sku, "location_id": warehouse_id},
                    {"$inc": {"quantity_on_hand": -delta}, "$set": {"last_updated": now_iso}}
                )
                sync_low_stock(db, sku, warehouse_id)
            except Exception:
                pass
        for tid in created_txns:
            try:
                db.transactions.delete_one({"transaction_id": tid})
            except Exception:
                pass
        try:
            db.purchase_orders.update_one(
                {"purchase_order_id": po_id},
                {"$set": {"status": po_status, "items": po.get("items", []), "updated_at": now_iso}}
            )
        except Exception:
            pass

        return jsonify({
            "error": "Compensation Error",
            "message": f"Goods receipt failed and changes were rolled back: {str(exc)}"
        }), 500
