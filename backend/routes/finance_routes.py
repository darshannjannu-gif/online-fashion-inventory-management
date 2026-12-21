"""Supplier invoices, payments, credits, and financial reporting routes (E5.4)."""

from collections import defaultdict
import datetime
import re

import pymongo
from flask import Blueprint, g, jsonify, request

from auth import require_auth
from db import (
    ensure_credit_indexes,
    ensure_invoice_indexes,
    ensure_payment_indexes,
    get_database,
)
from services.finance_service import compute_invoice_payment_status
from services.inventory_service import (
    generate_next_credit_id,
    generate_next_invoice_id,
    generate_next_payment_id,
)

bp = Blueprint("finance_routes", __name__)

# =====================================================================
# E5.4: SUPPLIER INVOICE, PAYMENT & PURCHASE TRACKING MODULE
# =====================================================================


@bp.route("/api/supplier-invoices/candidates", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_invoicing_candidates():
    """
    Retrieve candidate purchase orders and goods receipts eligible for invoicing.
    Calculates total received quantities vs already invoiced quantities per SKU.
    Enforces facility scoping for Warehouse Manager.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_invoice_indexes(db)
    ensure_payment_indexes(db)

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")

    supplier_filter = request.args.get("supplier_id", "").strip()
    warehouse_filter = request.args.get("warehouse_id", "").strip()

    po_query = {"status": {"$in": ["Partially Received", "Received"]}}

    if user_role == "Warehouse Manager":
        if not user_facility or user_facility == "all":
            return jsonify({"error": "Forbidden", "message": "Warehouse Manager has no assigned facility."}), 403
        po_query["destination_location_id"] = user_facility
    elif warehouse_filter and warehouse_filter.lower() != "all":
        po_query["destination_location_id"] = warehouse_filter

    if supplier_filter and supplier_filter.lower() != "all":
        po_query["supplier_id"] = supplier_filter

    pos = list(db.purchase_orders.find(po_query, {"_id": 0}).sort("created_at", -1))
    candidates = []

    for po in pos:
        po_id = po["purchase_order_id"]
        grs = list(db.goods_receipts.find({"purchase_order_id": po_id}, {"_id": 0}))
        if not grs:
            continue

        # Sum received per SKU
        received_by_sku = defaultdict(int)
        for gr in grs:
            for item in gr.get("received_items", []):
                received_by_sku[item["sku"]] += int(item.get("received_quantity", 0))

        # Sum invoiced per SKU
        existing_invoices = list(db.supplier_invoices.find({"purchase_order_id": po_id}, {"_id": 0}))
        invoiced_by_sku = defaultdict(int)
        for inv in existing_invoices:
            for item in inv.get("items", []):
                invoiced_by_sku[item["sku"]] += int(item.get("quantity", 0))

        # Check if there is remaining uninvoiced stock
        candidate_items = []
        has_uninvoiced = False
        for po_item in po.get("items", []):
            sku = po_item["sku"]
            total_rcvd = received_by_sku.get(sku, 0)
            already_inv = invoiced_by_sku.get(sku, 0)
            uninvoiced_qty = max(0, total_rcvd - already_inv)
            if uninvoiced_qty > 0:
                has_uninvoiced = True

            candidate_items.append({
                **po_item,
                "total_received_quantity": total_rcvd,
                "already_invoiced_quantity": already_inv,
                "uninvoiced_quantity": uninvoiced_qty
            })

        if has_uninvoiced:
            candidates.append({
                "purchase_order": {**po, "items": candidate_items},
                "goods_receipts": grs,
                "existing_invoices_count": len(existing_invoices)
            })

    return jsonify({
        "success": True,
        "count": len(candidates),
        "candidates": candidates
    }), 200


@bp.route("/api/supplier-invoices", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def list_supplier_invoices():
    """
    List all supplier invoices with filtering options.
    Enforces facility scoping: Warehouse Manager can only view invoices for their warehouse.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_invoice_indexes(db)
    ensure_payment_indexes(db)

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")

    supplier_param = request.args.get("supplier_id", "").strip()
    po_param = request.args.get("purchase_order_id", "").strip()
    warehouse_param = request.args.get("warehouse_id", "").strip()
    status_param = request.args.get("payment_status", "").strip()
    search_query = request.args.get("search", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()

    filter_criteria = {}

    if user_role == "Warehouse Manager":
        if not user_facility or user_facility == "all":
            return jsonify({"error": "Forbidden", "message": "Warehouse Manager has no assigned facility."}), 403
        if warehouse_param and warehouse_param != user_facility:
            return jsonify({"error": "Forbidden", "message": f"Unauthorized facility: Assigned to '{user_facility}'."}), 403
        filter_criteria["warehouse_id"] = user_facility
    elif warehouse_param and warehouse_param.lower() != "all":
        filter_criteria["warehouse_id"] = warehouse_param

    if supplier_param and supplier_param.lower() != "all":
        filter_criteria["supplier_id"] = supplier_param

    if po_param:
        filter_criteria["purchase_order_id"] = po_param

    if status_param and status_param.lower() != "all":
        filter_criteria["payment_status"] = status_param

    if start_date or end_date:
        date_filter = {}
        if start_date:
            date_filter["$gte"] = start_date
        if end_date:
            date_filter["$lte"] = end_date
        filter_criteria["invoice_date"] = date_filter

    if search_query:
        escaped_query = re.escape(search_query)
        search_regex = {"$regex": escaped_query, "$options": "i"}
        filter_criteria["$or"] = [
            {"invoice_id": search_regex},
            {"supplier_invoice_number": search_regex},
            {"purchase_order_id": search_regex},
            {"supplier_id": search_regex},
            {"supplier_name": search_regex},
            {"notes": search_regex}
        ]

    invoices = list(db.supplier_invoices.find(filter_criteria, {"_id": 0}).sort("created_at", -1))

    # Dynamically verify / recompute overdue status on view
    now_date = datetime.datetime.now(datetime.timezone.utc).date()
    for inv in invoices:
        if inv.get("payment_status") not in ["Paid"]:
            computed_st = compute_invoice_payment_status(
                inv.get("total_amount", 0),
                inv.get("paid_amount", 0),
                inv.get("due_date"),
                credit_amount=inv.get("credit_amount", 0.0)
            )
            if computed_st != inv.get("payment_status"):
                inv["payment_status"] = computed_st

    return jsonify({
        "success": True,
        "count": len(invoices),
        "invoices": invoices
    }), 200


@bp.route("/api/supplier-invoices/<invoice_id>", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_supplier_invoice_detail(invoice_id):
    """
    Retrieve single supplier invoice with attached payment ledger history.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_invoice_indexes(db)
    ensure_payment_indexes(db)
    ensure_credit_indexes(db)

    invoice = db.supplier_invoices.find_one({"invoice_id": invoice_id}, {"_id": 0})
    if not invoice:
        return jsonify({"error": "Not Found", "message": f"Supplier invoice '{invoice_id}' was not found."}), 404

    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    if user_role == "Warehouse Manager":
        if invoice.get("warehouse_id") != user_facility:
            return jsonify({"error": "Forbidden", "message": "Unauthorized facility access to invoice."}), 403

    # Dynamic status update check
    current_status = compute_invoice_payment_status(
        invoice.get("total_amount", 0),
        invoice.get("paid_amount", 0),
        invoice.get("due_date"),
        credit_amount=invoice.get("credit_amount", 0.0)
    )
    invoice["payment_status"] = current_status

    # Attach payment history
    payments = list(db.supplier_payments.find({"invoice_id": invoice_id}, {"_id": 0}).sort("payment_date", -1))
    invoice["payments"] = payments

    # Attach credit notes history
    credits = list(db.supplier_credits.find({"invoice_id": invoice_id}, {"_id": 0}).sort("credit_date", -1))
    invoice["credits"] = credits

    return jsonify({
        "success": True,
        "invoice": invoice
    }), 200


@bp.route("/api/supplier-invoices", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def create_supplier_invoice():
    """
    Create a new supplier invoice against an existing PO and Goods Receipts.
    Validations:
    - Supplier and PO existence & alignment.
    - Goods receipts exist and belong to PO/supplier.
    - Supplier invoice number uniqueness per supplier.
    - Due date >= invoice date.
    - Non-negative financial amounts.
    - Invoiced quantities cannot exceed received quantities or already invoiced balances.
    - Recalculates subtotal, tax, discount, and total exclusively on the backend.
    - Zero modifications to inventory or stock quantities.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_invoice_indexes(db)
    ensure_payment_indexes(db)

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Bad Request", "message": "Expected JSON payload with invoice details."}), 400

    supplier_id = str(data.get("supplier_id", "")).strip()
    if not supplier_id:
        return jsonify({"error": "Validation Error", "message": "'supplier_id' is required."}), 400

    po_id = str(data.get("purchase_order_id", "")).strip()
    if not po_id:
        return jsonify({"error": "Validation Error", "message": "'purchase_order_id' is required."}), 400

    supplier_invoice_number = str(data.get("supplier_invoice_number", "")).strip()
    if not supplier_invoice_number:
        return jsonify({"error": "Validation Error", "message": "'supplier_invoice_number' is required."}), 400

    invoice_date_str = str(data.get("invoice_date", "")).strip()
    if not invoice_date_str:
        return jsonify({"error": "Validation Error", "message": "'invoice_date' is required."}), 400

    due_date_str = str(data.get("due_date", "")).strip()
    if not due_date_str:
        return jsonify({"error": "Validation Error", "message": "'due_date' is required."}), 400

    # 1. Date chronological validation
    try:
        inv_dt = datetime.datetime.strptime(invoice_date_str.split("T")[0], "%Y-%m-%d").date()
        due_dt = datetime.datetime.strptime(due_date_str.split("T")[0], "%Y-%m-%d").date()
        if due_dt < inv_dt:
            return jsonify({"error": "Validation Error", "message": "Due date cannot be earlier than invoice date."}), 400
    except ValueError as d_err:
        return jsonify({"error": "Validation Error", "message": f"Invalid date format (expected YYYY-MM-DD): {str(d_err)}"}), 400

    # 2. Supplier verification
    supplier = db.suppliers.find_one({"supplier_id": supplier_id})
    if not supplier:
        return jsonify({"error": "Not Found", "message": f"Supplier '{supplier_id}' was not found."}), 404

    # 3. Purchase order verification
    po = db.purchase_orders.find_one({"purchase_order_id": po_id})
    if not po:
        return jsonify({"error": "Not Found", "message": f"Purchase order '{po_id}' was not found."}), 404

    if po.get("supplier_id") != supplier_id:
        return jsonify({
            "error": "Validation Error",
            "message": f"Invoice supplier '{supplier_id}' does not match purchase order supplier '{po.get('supplier_id')}'."
        }), 400

    warehouse_id = po.get("destination_location_id", "WH01")
    warehouse_name = po.get("destination_location_name", "Central Warehouse")

    # Facility scoping check for Warehouse Manager
    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    if user_role == "Warehouse Manager":
        if not user_facility or warehouse_id != user_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Unauthorized facility: Warehouse Manager can only invoice for assigned facility '{user_facility}'."
            }), 403

    # 4. Check duplicate supplier invoice number for this supplier
    existing_num = db.supplier_invoices.find_one({
        "supplier_id": supplier_id,
        "supplier_invoice_number": supplier_invoice_number
    })
    if existing_num:
        return jsonify({
            "error": "Conflict",
            "message": f"Supplier invoice number '{supplier_invoice_number}' already exists for supplier '{supplier_id}'."
        }), 409

    # 5. Goods receipt verification
    raw_gr_ids = data.get("goods_receipt_ids")
    if not raw_gr_ids or not isinstance(raw_gr_ids, list):
        return jsonify({"error": "Validation Error", "message": "'goods_receipt_ids' must be a non-empty list of goods receipts."}), 400

    gr_ids = [str(g_id).strip() for g_id in raw_gr_ids if str(g_id).strip()]
    if not gr_ids:
        return jsonify({"error": "Validation Error", "message": "At least one goods receipt ID is required."}), 400

    gr_docs = list(db.goods_receipts.find({"goods_receipt_id": {"$in": gr_ids}}))
    if len(gr_docs) != len(gr_ids):
        found_ids = {g["goods_receipt_id"] for g in gr_docs}
        missing_ids = set(gr_ids) - found_ids
        return jsonify({
            "error": "Validation Error",
            "message": f"Goods receipts not found: {', '.join(missing_ids)}."
        }), 400

    for gr in gr_docs:
        if gr.get("purchase_order_id") != po_id:
            return jsonify({
                "error": "Validation Error",
                "message": f"Goods receipt '{gr.get('goods_receipt_id')}' belongs to purchase order '{gr.get('purchase_order_id')}', not '{po_id}'."
            }), 400
        if gr.get("supplier_id") != supplier_id:
            return jsonify({
                "error": "Validation Error",
                "message": f"Goods receipt '{gr.get('goods_receipt_id')}' belongs to another supplier."
            }), 400

    # 6. Aggregate received quantities calculation
    all_po_grs = list(db.goods_receipts.find({"purchase_order_id": po_id}))
    total_received_by_sku = defaultdict(int)
    for gr in all_po_grs:
        for item in gr.get("received_items", []):
            total_received_by_sku[item["sku"]] += int(item.get("received_quantity", 0))

    # Existing aggregate invoiced quantities
    existing_invoices = list(db.supplier_invoices.find({"purchase_order_id": po_id}))
    already_invoiced_by_sku = defaultdict(int)
    for inv in existing_invoices:
        for it in inv.get("items", []):
            already_invoiced_by_sku[it["sku"]] += int(it.get("quantity", 0))

    # 7. Line items validation & calculation
    raw_items = data.get("items")
    if not raw_items or not isinstance(raw_items, list):
        return jsonify({"error": "Validation Error", "message": "'items' must be a non-empty list of line items."}), 400

    po_items_map = {it["sku"]: it for it in po.get("items", [])}
    validated_items = []
    subtotal = 0.0

    for idx, item in enumerate(raw_items):
        if not isinstance(item, dict):
            return jsonify({"error": "Validation Error", "message": f"Item at index {idx} must be an object."}), 400

        sku = str(item.get("sku", "")).strip()
        if not sku:
            return jsonify({"error": "Validation Error", "message": f"Item at index {idx} is missing 'sku'."}), 400

        if sku not in po_items_map:
            return jsonify({"error": "Validation Error", "message": f"SKU '{sku}' is not part of purchase order '{po_id}'."}), 400

        po_line = po_items_map[sku]
        qty_raw = item.get("quantity")
        if isinstance(qty_raw, bool) or not isinstance(qty_raw, int) or qty_raw <= 0:
            return jsonify({"error": "Validation Error", "message": f"Quantity for SKU '{sku}' must be a positive integer greater than zero."}), 400

        total_rcvd = total_received_by_sku.get(sku, 0)
        already_inv = already_invoiced_by_sku.get(sku, 0)
        remaining_invoicable = max(0, total_rcvd - already_inv)

        if total_rcvd == 0:
            return jsonify({
                "error": "Validation Error",
                "message": f"Cannot invoice SKU '{sku}': No received goods exist under purchase order '{po_id}'."
            }), 400

        if qty_raw > remaining_invoicable:
            return jsonify({
                "error": "Validation Error",
                "message": f"Invoiced quantity ({qty_raw}) for SKU '{sku}' exceeds uninvoiced received quantity ({remaining_invoicable}). Total received: {total_rcvd}, Already invoiced: {already_inv}."
            }), 400

        # Price validation
        price_raw = item.get("unit_price")
        if price_raw is None:
            unit_price = float(po_line.get("unit_price", 0.0))
        else:
            try:
                unit_price = float(price_raw)
                if unit_price < 0:
                    return jsonify({"error": "Validation Error", "message": f"Unit price for SKU '{sku}' cannot be negative."}), 400
            except (ValueError, TypeError):
                return jsonify({"error": "Validation Error", "message": f"Invalid unit price for SKU '{sku}'."}), 400

        line_total = round(qty_raw * unit_price, 2)
        subtotal += line_total

        validated_items.append({
            "sku": sku,
            "variant_id": po_line.get("variant_id", ""),
            "product_name": po_line.get("product_name", ""),
            "quantity": qty_raw,
            "unit_price": unit_price,
            "line_total": line_total
        })

    subtotal = round(subtotal, 2)

    # 8. Financial adjustments (Tax, Discount, Total)
    try:
        tax_amount = round(float(data.get("tax_amount", 0.0)), 2)
        discount_amount = round(float(data.get("discount_amount", 0.0)), 2)
    except (ValueError, TypeError):
        return jsonify({"error": "Validation Error", "message": "Tax and discount amounts must be valid numeric values."}), 400

    if tax_amount < 0:
        return jsonify({"error": "Validation Error", "message": "Tax amount cannot be negative."}), 400

    if discount_amount < 0:
        return jsonify({"error": "Validation Error", "message": "Discount amount cannot be negative."}), 400

    total_amount = round(subtotal + tax_amount - discount_amount, 2)
    if total_amount < 0:
        return jsonify({"error": "Validation Error", "message": "Total invoice amount cannot be negative."}), 400

    # Check for unallocated credits for this PO / GR
    unallocated_credits = list(db.supplier_credits.find({
        "status": "Unallocated",
        "$or": [
            {"purchase_order_id": po_id},
            {"goods_receipt_id": {"$in": gr_ids}}
        ]
    }))

    tot_unalloc_cred = round(sum(float(c.get("credit_amount", 0.0)) for c in unallocated_credits), 2)
    applied_credit = min(total_amount, tot_unalloc_cred)
    initial_outstanding = max(0.0, round(total_amount - applied_credit, 2))
    applied_credit_ids = [c["credit_id"] for c in unallocated_credits]

    # 9. Compute initial status and insert invoice
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    initial_status = compute_invoice_payment_status(total_amount, 0.0, due_date_str, credit_amount=applied_credit)
    invoice_id = generate_next_invoice_id(db)

    invoice_doc = {
        "invoice_id": invoice_id,
        "supplier_invoice_number": supplier_invoice_number,
        "supplier_id": supplier_id,
        "supplier_name": supplier.get("supplier_name", ""),
        "purchase_order_id": po_id,
        "goods_receipt_ids": gr_ids,
        "warehouse_id": warehouse_id,
        "warehouse_name": warehouse_name,
        "invoice_date": invoice_date_str,
        "due_date": due_date_str,
        "items": validated_items,
        "subtotal": subtotal,
        "tax_amount": tax_amount,
        "discount_amount": discount_amount,
        "total_amount": total_amount,
        "paid_amount": 0.0,
        "credit_amount": applied_credit,
        "credit_ids": applied_credit_ids,
        "outstanding_amount": initial_outstanding,
        "payment_status": initial_status,
        "notes": str(data.get("notes", "")).strip() or None,
        "created_by": g.current_user.get("user_id", "USR0001"),
        "created_by_name": g.current_user.get("username", "Admin"),
        "created_at": now_iso,
        "updated_at": now_iso
    }

    try:
        db.supplier_invoices.insert_one(invoice_doc)
        if applied_credit_ids:
            db.supplier_credits.update_many(
                {"credit_id": {"$in": applied_credit_ids}},
                {"$set": {
                    "status": "Applied",
                    "invoice_id": invoice_id,
                    "updated_at": now_iso
                }}
            )
    except pymongo.errors.DuplicateKeyError:
        return jsonify({
            "error": "Conflict",
            "message": f"Supplier invoice number '{supplier_invoice_number}' already exists for supplier '{supplier_id}'."
        }), 409

    created_inv = db.supplier_invoices.find_one({"invoice_id": invoice_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Supplier invoice '{invoice_id}' created successfully.",
        "invoice": created_inv
    }), 201


@bp.route("/api/supplier-payments", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def list_supplier_payments():
    """
    List all supplier payment records with filtering options.
    Enforces facility scoping for Warehouse Manager.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_invoice_indexes(db)
    ensure_payment_indexes(db)

    invoice_param = request.args.get("invoice_id", "").strip()
    supplier_param = request.args.get("supplier_id", "").strip()
    method_param = request.args.get("payment_method", "").strip()
    search_query = request.args.get("search", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()

    filter_criteria = {}

    if invoice_param:
        filter_criteria["invoice_id"] = invoice_param

    if supplier_param and supplier_param.lower() != "all":
        filter_criteria["supplier_id"] = supplier_param

    if method_param and method_param.lower() != "all":
        filter_criteria["payment_method"] = method_param

    if start_date or end_date:
        date_filter = {}
        if start_date:
            date_filter["$gte"] = start_date
        if end_date:
            date_filter["$lte"] = end_date
        filter_criteria["payment_date"] = date_filter

    if search_query:
        escaped_query = re.escape(search_query)
        search_regex = {"$regex": escaped_query, "$options": "i"}
        filter_criteria["$or"] = [
            {"payment_id": search_regex},
            {"invoice_id": search_regex},
            {"supplier_id": search_regex},
            {"supplier_name": search_regex},
            {"reference_number": search_regex},
            {"notes": search_regex}
        ]

    # Facility scoping: if Warehouse Manager, only return payments for invoices in their facility
    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")

    if user_role == "Warehouse Manager":
        wh_invoices = db.supplier_invoices.distinct("invoice_id", {"warehouse_id": user_facility})
        filter_criteria["invoice_id"] = {"$in": wh_invoices}

    payments = list(db.supplier_payments.find(filter_criteria, {"_id": 0}).sort("created_at", -1))

    return jsonify({
        "success": True,
        "count": len(payments),
        "payments": payments
    }), 200


@bp.route("/api/supplier-payments/<payment_id>", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_supplier_payment_detail(payment_id):
    """
    Retrieve single supplier payment details.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_invoice_indexes(db)
    ensure_payment_indexes(db)

    payment = db.supplier_payments.find_one({"payment_id": payment_id}, {"_id": 0})
    if not payment:
        return jsonify({"error": "Not Found", "message": f"Payment '{payment_id}' was not found."}), 404

    return jsonify({
        "success": True,
        "payment": payment
    }), 200


@bp.route("/api/supplier-payments", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def record_supplier_payment():
    """
    Record a supplier payment against an existing invoice.
    Validations:
    - Invoice existence and facility scoping.
    - Payment amount must be positive (> 0).
    - Payment amount must not exceed invoice outstanding balance.
    - Prevents negative and zero amounts.
    - Atomic update of invoice paid_amount, outstanding_amount, and payment_status.
    - Records immutable payment document.
    - Zero modifications to inventory or goods receipts.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_invoice_indexes(db)
    ensure_payment_indexes(db)

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Bad Request", "message": "Expected JSON payload with payment details."}), 400

    invoice_id = str(data.get("invoice_id", "")).strip()
    if not invoice_id:
        return jsonify({"error": "Validation Error", "message": "'invoice_id' is required."}), 400

    amount_raw = data.get("amount")
    try:
        amount = round(float(amount_raw), 2)
    except (ValueError, TypeError):
        return jsonify({"error": "Validation Error", "message": "Payment amount must be a valid number."}), 400

    if amount <= 0:
        return jsonify({"error": "Validation Error", "message": "Payment amount must be greater than zero."}), 400

    method = str(data.get("payment_method", "Bank Transfer")).strip()
    valid_methods = ["Cash", "Bank Transfer", "UPI", "Cheque", "Other"]
    if method not in valid_methods:
        return jsonify({
            "error": "Validation Error",
            "message": f"Invalid payment method '{method}'. Allowed methods: {', '.join(valid_methods)}."
        }), 400

    payment_date = str(data.get("payment_date", "")).strip()
    if not payment_date:
        payment_date = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

    reference_number = str(data.get("reference_number", "")).strip()
    notes = str(data.get("notes", "")).strip() or None

    # Fetch Invoice
    invoice = db.supplier_invoices.find_one({"invoice_id": invoice_id})
    if not invoice:
        return jsonify({"error": "Not Found", "message": f"Supplier invoice '{invoice_id}' was not found."}), 404

    # Facility scoping check
    user_role = g.current_user.get("role")
    user_facility = g.current_user.get("facility_id")
    if user_role == "Warehouse Manager":
        if invoice.get("warehouse_id") != user_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Unauthorized facility: Invoice belongs to '{invoice.get('warehouse_id')}', but you are assigned to '{user_facility}'."
            }), 403

    outstanding_balance = round(float(invoice.get("outstanding_amount", 0.0)), 2)
    if amount > outstanding_balance:
        return jsonify({
            "error": "Validation Error",
            "message": f"Payment amount ({amount}) exceeds invoice outstanding balance ({outstanding_balance})."
        }), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    current_username = g.current_user.get("username", "Admin")
    current_user_id = g.current_user.get("user_id", "USR0001")

    # Atomic execution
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
                # Re-check invoice balance under transaction lock
                fresh_inv = db.supplier_invoices.find_one({"invoice_id": invoice_id}, session=session)
                fresh_outstanding = round(float(fresh_inv.get("outstanding_amount", 0.0)), 2)
                if amount > fresh_outstanding:
                    raise ValueError(f"Payment amount ({amount}) exceeds remaining outstanding balance ({fresh_outstanding}).")

                inv_credit = float(fresh_inv.get("credit_amount", 0.0))
                new_paid = round(float(fresh_inv.get("paid_amount", 0.0)) + amount, 2)
                new_outstanding = max(0.0, round(float(fresh_inv.get("total_amount", 0.0)) - new_paid - inv_credit, 2))
                new_status = compute_invoice_payment_status(
                    fresh_inv.get("total_amount", 0.0),
                    new_paid,
                    fresh_inv.get("due_date"),
                    credit_amount=inv_credit
                )

                # Update invoice
                db.supplier_invoices.update_one(
                    {"invoice_id": invoice_id},
                    {
                        "$set": {
                            "paid_amount": new_paid,
                            "outstanding_amount": new_outstanding,
                            "payment_status": new_status,
                            "updated_at": now_iso
                        }
                    },
                    session=session
                )

                # Insert payment document
                pay_id = generate_next_payment_id(db, session=session)
                payment_doc = {
                    "payment_id": pay_id,
                    "invoice_id": invoice_id,
                    "supplier_id": fresh_inv.get("supplier_id"),
                    "supplier_name": fresh_inv.get("supplier_name"),
                    "payment_date": payment_date,
                    "amount": amount,
                    "payment_method": method,
                    "reference_number": reference_number,
                    "notes": notes,
                    "recorded_by": current_user_id,
                    "recorded_by_name": current_username,
                    "created_at": now_iso
                }
                db.supplier_payments.insert_one(payment_doc, session=session)

            session.end_session()

            created_pay = db.supplier_payments.find_one({"payment_id": pay_id}, {"_id": 0})
            updated_inv = db.supplier_invoices.find_one({"invoice_id": invoice_id}, {"_id": 0})
            return jsonify({
                "success": True,
                "message": f"Payment '{pay_id}' of ₹{amount} recorded successfully against invoice '{invoice_id}'.",
                "payment": created_pay,
                "invoice": updated_inv
            }), 201

        except (pymongo.errors.OperationFailure, pymongo.errors.InvalidOperation):
            if session:
                try:
                    session.end_session()
                except Exception:
                    pass
        except ValueError as v_err:
            if session:
                try:
                    session.end_session()
                except Exception:
                    pass
            return jsonify({"error": "Validation Error", "message": str(v_err)}), 400
        except Exception as e_err:
            if session:
                try:
                    session.end_session()
                except Exception:
                    pass
            return jsonify({"error": "Transaction Error", "message": f"Failed to record payment: {str(e_err)}"}), 500

    # Non-transactional fallback with compensating rollback
    pay_id = generate_next_payment_id(db)
    inv_credit = float(invoice.get("credit_amount", 0.0))
    new_paid = round(float(invoice.get("paid_amount", 0.0)) + amount, 2)
    new_outstanding = max(0.0, round(float(invoice.get("total_amount", 0.0)) - new_paid - inv_credit, 2))
    new_status = compute_invoice_payment_status(
        invoice.get("total_amount", 0.0),
        new_paid,
        invoice.get("due_date"),
        credit_amount=inv_credit
    )

    payment_doc = {
        "payment_id": pay_id,
        "invoice_id": invoice_id,
        "supplier_id": invoice.get("supplier_id"),
        "supplier_name": invoice.get("supplier_name"),
        "payment_date": payment_date,
        "amount": amount,
        "payment_method": method,
        "reference_number": reference_number,
        "notes": notes,
        "recorded_by": current_user_id,
        "recorded_by_name": current_username,
        "created_at": now_iso
    }

    try:
        db.supplier_payments.insert_one(payment_doc)
        db.supplier_invoices.update_one(
            {"invoice_id": invoice_id},
            {
                "$set": {
                    "paid_amount": new_paid,
                    "outstanding_amount": new_outstanding,
                    "payment_status": new_status,
                    "updated_at": now_iso
                }
            }
        )

        created_pay = db.supplier_payments.find_one({"payment_id": pay_id}, {"_id": 0})
        updated_inv = db.supplier_invoices.find_one({"invoice_id": invoice_id}, {"_id": 0})
        return jsonify({
            "success": True,
            "message": f"Payment '{pay_id}' of ₹{amount} recorded successfully against invoice '{invoice_id}'.",
            "payment": created_pay,
            "invoice": updated_inv
        }), 201

    except Exception as exc:
        try:
            db.supplier_payments.delete_one({"payment_id": pay_id})
        except Exception:
            pass
        return jsonify({
            "error": "Payment Recording Failure",
            "message": f"Failed to record payment: {str(exc)}"
        }), 500


@bp.route("/api/suppliers/<supplier_id>/financial-summary", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_supplier_financial_summary(supplier_id):
    """
    Compute supplier-wise financial summary dynamically from underlying invoices, payments, and return credits.
    Never stores independently editable totals that can drift.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_invoice_indexes(db)
    ensure_payment_indexes(db)
    ensure_credit_indexes(db)

    supplier = db.suppliers.find_one({"supplier_id": supplier_id}, {"_id": 0})
    if not supplier:
        return jsonify({"error": "Not Found", "message": f"Supplier '{supplier_id}' was not found."}), 404

    invoices = list(db.supplier_invoices.find({"supplier_id": supplier_id}, {"_id": 0}))
    payments = list(db.supplier_payments.find({"supplier_id": supplier_id}, {"_id": 0}))
    credits = list(db.supplier_credits.find({"supplier_id": supplier_id}, {"_id": 0}))

    total_invoiced = 0.0
    total_paid = 0.0
    total_credited = sum(float(c.get("credit_amount", 0.0)) for c in credits)
    unpaid_count = 0
    partially_paid_count = 0
    overdue_count = 0
    paid_count = 0

    for inv in invoices:
        tot = float(inv.get("total_amount", 0.0))
        pd = float(inv.get("paid_amount", 0.0))
        cred = float(inv.get("credit_amount", 0.0))
        total_invoiced += tot
        total_paid += pd

        st = compute_invoice_payment_status(tot, pd, inv.get("due_date"), credit_amount=cred)
        if st == "Paid":
            paid_count += 1
        elif st == "Partially Paid":
            partially_paid_count += 1
        elif st == "Overdue":
            overdue_count += 1
        else:
            unpaid_count += 1

    total_outstanding = max(0.0, round(total_invoiced - total_paid - total_credited, 2))

    return jsonify({
        "success": True,
        "supplier_id": supplier_id,
        "supplier_name": supplier.get("supplier_name", ""),
        "total_invoiced_amount": round(total_invoiced, 2),
        "total_paid_amount": round(total_paid, 2),
        "total_credited_amount": round(total_credited, 2),
        "total_outstanding_amount": round(total_outstanding, 2),
        "total_invoices_count": len(invoices),
        "unpaid_invoices_count": unpaid_count,
        "partially_paid_invoices_count": partially_paid_count,
        "overdue_invoices_count": overdue_count,
        "paid_invoices_count": paid_count,
        "total_payments_count": len(payments),
        "total_credits_count": len(credits)
    }), 200


@bp.route("/api/suppliers/<supplier_id>/purchase-history", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_supplier_purchase_history(supplier_id):
    """
    Retrieve comprehensive purchase history for a supplier:
    POs, goods receipts, invoices, payments, and return credits with financial tracking.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_invoice_indexes(db)
    ensure_payment_indexes(db)
    ensure_credit_indexes(db)

    supplier = db.suppliers.find_one({"supplier_id": supplier_id}, {"_id": 0})
    if not supplier:
        return jsonify({"error": "Not Found", "message": f"Supplier '{supplier_id}' was not found."}), 404

    pos = list(db.purchase_orders.find({"supplier_id": supplier_id}, {"_id": 0}).sort("order_date", -1))
    grs = list(db.goods_receipts.find({"supplier_id": supplier_id}, {"_id": 0}).sort("receipt_date", -1))
    invoices = list(db.supplier_invoices.find({"supplier_id": supplier_id}, {"_id": 0}).sort("invoice_date", -1))
    payments = list(db.supplier_payments.find({"supplier_id": supplier_id}, {"_id": 0}).sort("payment_date", -1))
    credits = list(db.supplier_credits.find({"supplier_id": supplier_id}, {"_id": 0}).sort("credit_date", -1))

    # Index by purchase order
    grs_by_po = defaultdict(list)
    for g_doc in grs:
        grs_by_po[g_doc.get("purchase_order_id")].append(g_doc)

    invoices_by_po = defaultdict(list)
    for i_doc in invoices:
        invoices_by_po[i_doc.get("purchase_order_id")].append(i_doc)

    credits_by_po = defaultdict(list)
    for c_doc in credits:
        credits_by_po[c_doc.get("purchase_order_id")].append(c_doc)

    payments_by_inv = defaultdict(list)
    for p_doc in payments:
        payments_by_inv[p_doc.get("invoice_id")].append(p_doc)

    history_records = []
    for po in pos:
        p_id = po["purchase_order_id"]
        linked_grs = grs_by_po.get(p_id, [])
        linked_invs = invoices_by_po.get(p_id, [])
        linked_credits = credits_by_po.get(p_id, [])

        po_invoiced_total = sum(float(inv.get("total_amount", 0.0)) for inv in linked_invs)
        po_paid_total = sum(float(inv.get("paid_amount", 0.0)) for inv in linked_invs)
        po_credited_total = sum(float(cr.get("credit_amount", 0.0)) for cr in linked_credits)
        po_outstanding = max(0.0, round(po_invoiced_total - po_paid_total - po_credited_total, 2))

        history_records.append({
            "purchase_order_id": p_id,
            "order_date": po.get("order_date"),
            "po_status": po.get("status"),
            "po_total_amount": po.get("total_amount", 0.0),
            "goods_receipts": [
                {
                    "goods_receipt_id": gr.get("goods_receipt_id"),
                    "receipt_date": gr.get("receipt_date"),
                    "total_received_quantity": gr.get("total_received_quantity", 0)
                }
                for gr in linked_grs
            ],
            "invoices": [
                {
                    "invoice_id": inv.get("invoice_id"),
                    "supplier_invoice_number": inv.get("supplier_invoice_number"),
                    "invoice_date": inv.get("invoice_date"),
                    "due_date": inv.get("due_date"),
                    "total_amount": inv.get("total_amount", 0.0),
                    "paid_amount": inv.get("paid_amount", 0.0),
                    "credit_amount": inv.get("credit_amount", 0.0),
                    "outstanding_amount": inv.get("outstanding_amount", 0.0),
                    "payment_status": inv.get("payment_status"),
                    "payments": payments_by_inv.get(inv.get("invoice_id"), [])
                }
                for inv in linked_invs
            ],
            "credits": [
                {
                    "credit_id": cr.get("credit_id"),
                    "return_id": cr.get("return_id"),
                    "credit_date": cr.get("credit_date"),
                    "credit_amount": cr.get("credit_amount", 0.0),
                    "status": cr.get("status"),
                    "invoice_id": cr.get("invoice_id")
                }
                for cr in linked_credits
            ],
            "total_invoiced": round(po_invoiced_total, 2),
            "total_paid": round(po_paid_total, 2),
            "total_credited": round(po_credited_total, 2),
            "total_outstanding": po_outstanding
        })

    return jsonify({
        "success": True,
        "supplier": supplier,
        "count": len(history_records),
        "history": history_records
    }), 200


@bp.route("/api/supplier-financial-summary", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_global_supplier_financial_summary():
    """
    Get aggregated financial summary across all registered suppliers including returns credit.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_invoice_indexes(db)
    ensure_payment_indexes(db)
    ensure_credit_indexes(db)

    invoices = list(db.supplier_invoices.find({}, {"_id": 0}))
    payments = list(db.supplier_payments.find({}, {"_id": 0}))
    credits = list(db.supplier_credits.find({}, {"_id": 0}))

    total_invoiced = 0.0
    total_paid = 0.0
    total_credited = sum(float(c.get("credit_amount", 0.0)) for c in credits)
    unpaid_count = 0
    partially_paid_count = 0
    overdue_count = 0
    paid_count = 0

    supplier_aggregates = defaultdict(lambda: {
        "invoiced": 0.0,
        "paid": 0.0,
        "credited": 0.0,
        "outstanding": 0.0,
        "invoices_count": 0,
        "credits_count": 0,
        "supplier_name": ""
    })

    for c in credits:
        s_id = c.get("supplier_id")
        supplier_aggregates[s_id]["credited"] += float(c.get("credit_amount", 0.0))
        supplier_aggregates[s_id]["credits_count"] += 1
        if not supplier_aggregates[s_id]["supplier_name"]:
            supplier_aggregates[s_id]["supplier_name"] = c.get("supplier_name", s_id)

    for inv in invoices:
        tot = float(inv.get("total_amount", 0.0))
        pd = float(inv.get("paid_amount", 0.0))
        cred = float(inv.get("credit_amount", 0.0))
        total_invoiced += tot
        total_paid += pd

        s_id = inv.get("supplier_id")
        supplier_aggregates[s_id]["invoiced"] += tot
        supplier_aggregates[s_id]["paid"] += pd
        supplier_aggregates[s_id]["invoices_count"] += 1
        supplier_aggregates[s_id]["supplier_name"] = inv.get("supplier_name", s_id)

        st = compute_invoice_payment_status(tot, pd, inv.get("due_date"), credit_amount=cred)
        if st == "Paid":
            paid_count += 1
        elif st == "Partially Paid":
            partially_paid_count += 1
        elif st == "Overdue":
            overdue_count += 1
        else:
            unpaid_count += 1

    for s_id, data in supplier_aggregates.items():
        data["outstanding"] = max(0.0, round(data["invoiced"] - data["paid"] - data["credited"], 2))

    total_outstanding = max(0.0, round(total_invoiced - total_paid - total_credited, 2))

    suppliers_breakdown = [
        {
            "supplier_id": s_id,
            "supplier_name": data["supplier_name"],
            "total_invoiced": round(data["invoiced"], 2),
            "total_paid": round(data["paid"], 2),
            "total_credited": round(data["credited"], 2),
            "total_outstanding": round(data["outstanding"], 2),
            "invoices_count": data["invoices_count"],
            "credits_count": data["credits_count"]
        }
        for s_id, data in supplier_aggregates.items()
    ]

    return jsonify({
        "success": True,
        "total_invoiced_amount": round(total_invoiced, 2),
        "total_paid_amount": round(total_paid, 2),
        "total_credited_amount": round(total_credited, 2),
        "total_outstanding_amount": round(total_outstanding, 2),
        "total_invoices_count": len(invoices),
        "unpaid_invoices_count": unpaid_count,
        "partially_paid_invoices_count": partially_paid_count,
        "overdue_invoices_count": overdue_count,
        "paid_invoices_count": paid_count,
        "total_payments_count": len(payments),
        "total_credits_count": len(credits),
        "suppliers_breakdown": suppliers_breakdown
    }), 200


@bp.route("/api/supplier-credits", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def list_supplier_credits():
    """
    List all supplier credit records (credit notes / return credits).
    Supports filtering by supplier_id, invoice_id, purchase_order_id, return_id, status.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_credit_indexes(db)

    filter_criteria = {}
    supplier_param = request.args.get("supplier_id", "").strip()
    invoice_param = request.args.get("invoice_id", "").strip()
    po_param = request.args.get("purchase_order_id", "").strip()
    return_param = request.args.get("return_id", "").strip()
    status_param = request.args.get("status", "").strip()

    if supplier_param and supplier_param != "all":
        filter_criteria["supplier_id"] = supplier_param
    if invoice_param:
        filter_criteria["invoice_id"] = invoice_param
    if po_param:
        filter_criteria["purchase_order_id"] = po_param
    if return_param:
        filter_criteria["return_id"] = return_param
    if status_param and status_param != "all":
        filter_criteria["status"] = status_param

    credits = list(db.supplier_credits.find(filter_criteria, {"_id": 0}).sort("credit_date", -1))
    return jsonify({
        "success": True,
        "count": len(credits),
        "credits": credits
    }), 200
