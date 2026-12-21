"""Dashboard summary, locations, products catalog, and inventory matrix routes."""

import math
import re
import datetime

import pymongo
from flask import Blueprint, g, jsonify, request

from auth import require_auth
from db import get_database
from excess_stock import (
    DEFAULT_FALLBACK_REORDER_LEVEL,
    EXCESS_STOCK_MULTIPLIER,
    calculate_excess_stock,
)
from services.inventory_service import generate_next_transaction_id, sync_low_stock
from utils.helpers import sanitize_doc, sanitize_docs

bp = Blueprint("catalog_routes", __name__)

@bp.route("/api/dashboard/summary", methods=["GET"])
def get_dashboard_summary():
    """
    Get aggregated dashboard statistics from the live database.
    Optionally scoped to a specific location via '?location_id=WH01'.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas"}), 503

    location_id = request.args.get("location_id", "all").strip()

    # 1. Total distinct SKUs in catalog
    total_skus = db.products.count_documents({})

    # 2. Total stock units (filtered by location if selected)
    inv_match = {}
    if location_id and location_id != "all":
        inv_match["location_id"] = location_id

    inv_pipeline = [
        {"$match": inv_match} if inv_match else {"$match": {}},
        {"$group": {"_id": None, "total_units": {"$sum": "$quantity_on_hand"}}}
    ]
    inv_res = list(db.inventory.aggregate(inv_pipeline))
    total_stock_units = inv_res[0]["total_units"] if inv_res else 0

    # 3. Low stock count
    ls_match = {}
    if location_id and location_id != "all":
        ls_match["location_id"] = location_id
    low_stock_count = db.low_stock.count_documents(ls_match)

    # 3b. Excess stock count (E6 derived classification)
    inv_excess_cursor = db.inventory.find(inv_match, {"quantity_on_hand": 1, "reorder_level": 1, "_id": 0})
    excess_stock_count = 0
    for idoc in inv_excess_cursor:
        rl = idoc.get("reorder_level") or DEFAULT_FALLBACK_REORDER_LEVEL
        if rl <= 0:
            rl = DEFAULT_FALLBACK_REORDER_LEVEL
        thresh = math.ceil(rl * EXCESS_STOCK_MULTIPLIER)
        if (idoc.get("quantity_on_hand") or 0) > thresh:
            excess_stock_count += 1

    # 4. Pending stock requests
    req_match = {"status": "Pending"}
    if location_id and location_id != "all":
        req_match["$or"] = [{"from_location_id": location_id}, {"to_location_id": location_id}]
    pending_requests_count = db.stock_requests.count_documents(req_match)

    # 5. Active transfers (Dispatched = in transit)
    trf_match = {"status": "Dispatched"}
    if location_id and location_id != "all":
        trf_match["$or"] = [{"from_location_id": location_id}, {"to_location_id": location_id}]
    active_transfers_count = db.transfers.count_documents(trf_match)

    # 6. Total valuation (quantity_on_hand * price_inr)
    val_pipeline = [
        {"$match": inv_match} if inv_match else {"$match": {}},
        {
            "$lookup": {
                "from": "products",
                "localField": "sku",
                "foreignField": "sku",
                "as": "prod"
            }
        },
        {"$unwind": "$prod"},
        {
            "$group": {
                "_id": None,
                "total_valuation": {
                    "$sum": {"$multiply": ["$quantity_on_hand", "$prod.price_inr"]}
                }
            }
        }
    ]
    val_res = list(db.inventory.aggregate(val_pipeline))
    total_valuation_inr = round(val_res[0]["total_valuation"], 2) if val_res else 0.0

    # 7. Category distribution
    cat_pipeline = [
        {"$match": inv_match} if inv_match else {"$match": {}},
        {
            "$lookup": {
                "from": "products",
                "localField": "sku",
                "foreignField": "sku",
                "as": "prod"
            }
        },
        {"$unwind": "$prod"},
        {
            "$group": {
                "_id": "$prod.category",
                "total_units": {"$sum": "$quantity_on_hand"},
                "sku_set": {"$addToSet": "$sku"}
            }
        },
        {
            "$project": {
                "category": "$_id",
                "total_units": 1,
                "sku_count": {"$size": "$sku_set"},
                "_id": 0
            }
        },
        {"$sort": {"total_units": -1}}
    ]
    category_distribution = list(db.inventory.aggregate(cat_pipeline))

    # 8. Facility stock breakdown
    loc_pipeline = [
        {
            "$group": {
                "_id": "$location_id",
                "location_name": {"$first": "$location_name"},
                "location_type": {"$first": "$location_type"},
                "city": {"$first": "$city"},
                "total_stock": {"$sum": "$quantity_on_hand"},
                "active_skus": {"$sum": {"$cond": [{"$gt": ["$quantity_on_hand", 0]}, 1, 0]}}
            }
        },
        {
            "$project": {
                "location_id": "$_id",
                "location_name": 1,
                "location_type": 1,
                "city": 1,
                "total_stock": 1,
                "active_skus": 1,
                "_id": 0
            }
        },
        {"$sort": {"location_id": 1}}
    ]
    location_utilization = list(db.inventory.aggregate(loc_pipeline))

    # 9. Recent transactions
    tx_match = {}
    if location_id and location_id != "all":
        tx_match["location_id"] = location_id
    recent_transactions = list(
        db.transactions.find(tx_match, {"_id": 0}).sort("timestamp", -1).limit(6)
    )

    # 10. Top low-stock items
    top_low_stock = list(
        db.low_stock.find(ls_match, {"_id": 0}).limit(6)
    )

    return jsonify({
        "selected_location": location_id,
        "metrics": {
            "total_skus": total_skus,
            "total_stock_units": total_stock_units,
            "low_stock_count": low_stock_count,
            "excess_stock_count": excess_stock_count,
            "pending_requests_count": pending_requests_count,
            "active_transfers_count": active_transfers_count,
            "total_valuation_inr": total_valuation_inr
        },
        "category_distribution": category_distribution,
        "location_utilization": location_utilization,
        "recent_transactions": sanitize_docs(recent_transactions),
        "top_low_stock": sanitize_docs(top_low_stock)
    }), 200


@bp.route("/api/locations", methods=["GET"])
def get_locations():
    """Get all facility locations with on-hand stock and active SKU metrics."""
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    loc_pipeline = [
        {
            "$lookup": {
                "from": "inventory",
                "localField": "location_id",
                "foreignField": "location_id",
                "as": "inv"
            }
        },
        {
            "$project": {
                "_id": 0,
                "location_id": 1,
                "location_name": 1,
                "location_type": 1,
                "city": 1,
                "total_stock": {"$sum": "$inv.quantity_on_hand"},
                "active_skus": {
                    "$size": {
                        "$filter": {
                            "input": "$inv",
                            "as": "item",
                            "cond": {"$gt": ["$$item.quantity_on_hand", 0]}
                        }
                    }
                }
            }
        },
        {"$sort": {"location_id": 1}}
    ]
    locations = list(db.locations.aggregate(loc_pipeline))
    return jsonify(locations), 200


@bp.route("/api/products", methods=["GET"])
def get_products():
    """
    Get products from catalog with optional category, search, and location filters.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    category = request.args.get("category")
    search = request.args.get("search", "").strip()
    location_id = request.args.get("location_id", "all").strip()
    limit = int(request.args.get("limit", 150))

    query = {}
    if category and category != "All":
        query["category"] = category
    if search:
        regex = re.compile(re.escape(search), re.IGNORECASE)
        query["$or"] = [
            {"product_name": regex},
            {"sku": regex},
            {"brand": regex},
            {"colour": regex},
            {"category": regex}
        ]

    # Join stock quantities from inventory
    inv_match = {"location_id": location_id} if (location_id and location_id != "all") else {}

    pipeline = [
        {"$match": query},
        {
            "$lookup": {
                "from": "inventory",
                "let": {"prod_sku": "$sku"},
                "pipeline": [
                    {"$match": {"$expr": {"$eq": ["$sku", "$$prod_sku"]}}},
                    {"$match": inv_match} if inv_match else {"$match": {}}
                ],
                "as": "inventory_records"
            }
        },
        {
            "$addFields": {
                "total_stock": {"$sum": "$inventory_records.quantity_on_hand"},
                "reorder_level": {"$ifNull": [{"$first": "$inventory_records.reorder_level"}, 12]}
            }
        },
        {"$project": {"inventory_records": 0, "_id": 0}},
        {"$limit": limit}
    ]

    products = list(db.products.aggregate(pipeline))
    return jsonify(products), 200


@bp.route("/api/products", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def create_product():
    """
    E1 / FR-02 & FR-04: Register a new SKU / product in catalog and initialize inventory records.
    Validates:
      - SKU unique identifier (auto-generates if not supplied based on brand, category, colour, size).
      - Product name, category, brand, colour, size, price_inr.
      - Optional initial stock (if > 0, assigns to initial_location_id, default 'WH01', and logs transaction).
      - Initializes inventory records across locations with safe zero or initial stock.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas"}), 503

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Bad Request", "message": "Expected JSON payload"}), 400

    caller = g.current_user
    performed_by = caller.get("username", "System")

    product_name = str(data.get("product_name") or data.get("name") or "").strip()
    category = str(data.get("category", "")).strip()
    brand = str(data.get("brand", "Atelier")).strip()
    colour = str(data.get("colour") or data.get("colorName") or "").strip()
    size = str(data.get("size", "")).strip()

    if not product_name:
        return jsonify({"error": "Validation Error", "message": "Product name is required"}), 400
    if not category:
        return jsonify({"error": "Validation Error", "message": "Category is required"}), 400
    if not colour:
        colour = "Standard"
    if not size:
        size = "M"

    try:
        price_inr = float(data.get("price_inr") or data.get("retailPrice") or 0.0)
        if price_inr < 0:
            return jsonify({"error": "Validation Error", "message": "Price cannot be negative"}), 400
    except (ValueError, TypeError):
        return jsonify({"error": "Validation Error", "message": "price_inr must be a valid number"}), 400

    reorder_level = int(data.get("reorder_level") or data.get("minSafetyStock") or 12)
    initial_stock = int(data.get("initial_stock") or data.get("initialStock") or 0)
    if initial_stock < 0:
        return jsonify({"error": "Validation Error", "message": "Initial stock cannot be negative"}), 400

    initial_location_id = str(data.get("initial_location_id") or data.get("initialLocation") or "WH01").strip()

    # SKU generation or normalization per FR-02
    sku = str(data.get("sku", "")).strip().upper()
    if not sku:
        b_code = re.sub(r'[^A-Z0-9]', '', brand.upper())[:3].ljust(3, 'X')
        c_code = re.sub(r'[^A-Z0-9]', '', category.upper())[:3].ljust(3, 'X')
        col_code = re.sub(r'[^A-Z0-9]', '', colour.upper())[:3].ljust(3, 'X')
        s_code = re.sub(r'[^A-Z0-9]', '', size.upper())
        cat_count = db.products.count_documents({"category": category})
        sku = f"{b_code}-{cat_count+1:03d}-{col_code}-{s_code}"

    # Check SKU uniqueness
    existing_product = db.products.find_one({"sku": sku})
    if existing_product:
        return jsonify({
            "error": "Conflict",
            "message": f"Product with SKU '{sku}' already exists in catalog."
        }), 409

    total_prods = db.products.count_documents({})
    product_id = f"P{total_prods + 1:04d}"
    variant_id = f"V{total_prods + 1:04d}"
    style_code = str(data.get("style_code") or product_id).strip()

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    new_prod_doc = {
        "sku": sku,
        "product_id": product_id,
        "variant_id": variant_id,
        "product_name": product_name,
        "category": category,
        "brand": brand,
        "style_code": style_code,
        "colour": colour,
        "size": size,
        "price_inr": price_inr,
        "reorder_level": reorder_level,
        "created_at": now_iso
    }

    db.products.insert_one(new_prod_doc)

    # Initialize inventory allocations across all active locations
    locations = list(db.locations.find({}, {"_id": 0, "location_id": 1, "location_name": 1, "type": 1, "city": 1}))
    if not locations:
        locations = [{"location_id": "WH01", "location_name": "Central Warehouse", "type": "Warehouse", "city": "Bangalore"}]

    created_allocations = []
    for loc in locations:
        lid = loc["location_id"]
        lname = loc.get("location_name", lid)
        qoh = initial_stock if lid == initial_location_id else 0

        inv_count = db.inventory.count_documents({})
        inv_id = f"INV{inv_count + 1:06d}"

        inv_doc = {
            "inventory_id": inv_id,
            "sku": sku,
            "variant_id": variant_id,
            "location_id": lid,
            "location_name": lname,
            "quantity_on_hand": qoh,
            "reserved_quantity": 0,
            "reorder_level": reorder_level,
            "location_type": loc.get("type", "Store" if "ST" in lid else "Warehouse"),
            "city": loc.get("city", "Bangalore"),
            "last_updated": now_iso
        }
        db.inventory.insert_one(inv_doc)
        inv_doc.pop("_id", None)
        created_allocations.append(inv_doc)

        if qoh <= reorder_level:
            db.low_stock.update_one(
                {"sku": sku, "location_id": lid},
                {
                    "$set": {
                        "sku": sku,
                        "variant_id": variant_id,
                        "location_id": lid,
                        "location_name": lname,
                        "quantity_on_hand": qoh,
                        "reserved_quantity": 0,
                        "reorder_level": reorder_level,
                        "stock_status": "OUT_OF_STOCK" if qoh == 0 else "LOW_STOCK",
                        "last_updated": now_iso
                    }
                },
                upsert=True
            )

    if initial_stock > 0:
        txn_id = generate_next_transaction_id(db)
        audit_record = {
            "transaction_id": txn_id,
            "timestamp": now_iso,
            "sku": sku,
            "variant_id": variant_id,
            "location_id": initial_location_id,
            "location_name": next((l.get("location_name") for l in locations if l["location_id"] == initial_location_id), initial_location_id),
            "transaction_type": "Initial Stock",
            "quantity_change": initial_stock,
            "reference_id": f"INIT-{sku}",
            "performed_by": performed_by,
            "reason": "Initial SKU stock allocation upon product registration"
        }
        db.transactions.insert_one(audit_record)

    new_prod_doc.pop("_id", None)
    return jsonify({
        "success": True,
        "message": f"Product '{product_name}' (SKU: {sku}) registered successfully.",
        "product": new_prod_doc,
        "allocations": created_allocations
    }), 201


@bp.route("/api/inventory/matrix", methods=["GET"])
def get_inventory_matrix():
    """
    Get multi-facility inventory matrix: rows are SKUs with columns for each facility location.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    search = request.args.get("search", "").strip()
    category = request.args.get("category", "").strip()
    limit = int(request.args.get("limit", 100))

    prod_match = {}
    if category and category != "All":
        prod_match["category"] = category
    if search:
        regex = re.compile(re.escape(search), re.IGNORECASE)
        prod_match["$or"] = [
            {"product_name": regex},
            {"sku": regex},
            {"brand": regex},
            {"colour": regex}
        ]

    pipeline = [
        {"$match": prod_match} if prod_match else {"$match": {}},
        {
            "$lookup": {
                "from": "inventory",
                "localField": "sku",
                "foreignField": "sku",
                "as": "allocations"
            }
        },
        {
            "$project": {
                "_id": 0,
                "sku": 1,
                "variant_id": 1,
                "product_name": 1,
                "category": 1,
                "brand": 1,
                "size": 1,
                "colour": 1,
                "price_inr": 1,
                "allocations": {
                    "$map": {
                        "input": "$allocations",
                        "as": "a",
                        "in": {
                            "location_id": "$$a.location_id",
                            "location_name": "$$a.location_name",
                            "quantity": "$$a.quantity_on_hand",
                            "reserved": "$$a.reserved_quantity",
                            "available": {"$subtract": ["$$a.quantity_on_hand", "$$a.reserved_quantity"]},
                            "reorder_level": "$$a.reorder_level"
                        }
                    }
                },
                "total_stock": {"$sum": "$allocations.quantity_on_hand"},
                "min_reorder_level": {"$min": "$allocations.reorder_level"}
            }
        },
        {"$limit": limit}
    ]

    matrix = list(db.products.aggregate(pipeline))
    return jsonify(matrix), 200
