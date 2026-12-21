"""Supplier directory management routes (E5.1)."""

import datetime
import re

import pymongo
from flask import Blueprint, g, jsonify, request

from auth import require_auth
from db import ensure_supplier_indexes, get_database
from services.inventory_service import generate_next_supplier_id
from utils.helpers import sanitize_doc

bp = Blueprint("supplier_routes", __name__)

# =====================================================================
# E5.1: SUPPLIER MANAGEMENT MODULE
# =====================================================================

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+$")
REQUIRED_SUPPLIER_FIELDS = [
    "supplier_name",
    "contact_person",
    "email",
    "phone",
    "address",
    "city",
    "state",
    "pincode"
]



@bp.route("/api/suppliers", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def list_suppliers():
    """
    List all registered suppliers with optional search and status filtering.
    Authorized for Admin and Warehouse Manager roles.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_supplier_indexes(db)

    status_filter = request.args.get("status", "").strip()
    search_query = request.args.get("search", "").strip()

    filter_criteria = {}

    if status_filter and status_filter.lower() != "all":
        if status_filter in ["Active", "Inactive"]:
            filter_criteria["status"] = status_filter
        else:
            return jsonify({
                "error": "Validation Error",
                "message": "Status filter must be 'Active', 'Inactive', or 'all'."
            }), 400

    if search_query:
        escaped_query = re.escape(search_query)
        search_regex = {"$regex": escaped_query, "$options": "i"}
        filter_criteria["$or"] = [
            {"supplier_id": search_regex},
            {"supplier_name": search_regex},
            {"contact_person": search_regex},
            {"city": search_regex},
            {"state": search_regex},
            {"gst_number": search_regex}
        ]

    suppliers = list(db.suppliers.find(filter_criteria, {"_id": 0}).sort("supplier_id", 1))

    return jsonify({
        "success": True,
        "count": len(suppliers),
        "suppliers": suppliers
    }), 200


@bp.route("/api/suppliers/<supplier_id>", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def get_supplier_details(supplier_id):
    """
    Retrieve single supplier details by supplier_id.
    Authorized for Admin and Warehouse Manager roles.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    supplier = db.suppliers.find_one({"supplier_id": supplier_id}, {"_id": 0})
    if not supplier:
        return jsonify({
            "error": "Not Found",
            "message": f"Supplier with ID '{supplier_id}' was not found."
        }), 404

    return jsonify({
        "success": True,
        "supplier": supplier
    }), 200


@bp.route("/api/suppliers", methods=["POST"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def create_supplier():
    """
    Register a new supplier.
    Authorized for Admin and Warehouse Manager roles.
    Audit identity (`created_by`) is strictly derived from verified JWT.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    ensure_supplier_indexes(db)

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({
            "error": "Bad Request",
            "message": "Expected JSON payload with supplier details."
        }), 400

    # 1. Required field validations
    missing_fields = []
    for field in REQUIRED_SUPPLIER_FIELDS:
        val = str(data.get(field, "")).strip()
        if not val:
            missing_fields.append(field)

    if missing_fields:
        return jsonify({
            "error": "Validation Error",
            "message": f"Missing or empty required fields: {', '.join(missing_fields)}."
        }), 400

    supplier_name = str(data.get("supplier_name", "")).strip()
    contact_person = str(data.get("contact_person", "")).strip()
    email = str(data.get("email", "")).strip()
    phone = str(data.get("phone", "")).strip()
    address = str(data.get("address", "")).strip()
    city = str(data.get("city", "")).strip()
    state = str(data.get("state", "")).strip()
    pincode = str(data.get("pincode", "")).strip()
    gst_number = str(data.get("gst_number", "")).strip().upper() or None
    raw_status = str(data.get("status", "Active")).strip()

    # 2. Email format validation
    if not EMAIL_REGEX.match(email):
        return jsonify({
            "error": "Validation Error",
            "message": f"Invalid email format: '{email}'."
        }), 400

    # 3. Status validation
    if raw_status not in ["Active", "Inactive"]:
        return jsonify({
            "error": "Validation Error",
            "message": "Status must be either 'Active' or 'Inactive'."
        }), 400

    # 4. Prevent duplicate supplier name (case-insensitive)
    existing_name = db.suppliers.find_one({
        "supplier_name": {"$regex": f"^{re.escape(supplier_name)}$", "$options": "i"}
    })
    if existing_name:
        return jsonify({
            "error": "Conflict",
            "message": f"A supplier with name '{supplier_name}' already exists."
        }), 409

    # 5. Prevent duplicate GST number (if provided)
    if gst_number:
        existing_gst = db.suppliers.find_one({"gst_number": gst_number})
        if existing_gst:
            return jsonify({
                "error": "Conflict",
                "message": f"A supplier with GST number '{gst_number}' already exists."
            }), 409

    # 6. Resolve supplier_id (allow explicit identifier for tests/isolation, else auto-generate)
    custom_id = str(data.get("supplier_id", "")).strip()
    if custom_id:
        if db.suppliers.find_one({"supplier_id": custom_id}):
            return jsonify({
                "error": "Conflict",
                "message": f"A supplier with ID '{custom_id}' already exists."
            }), 409
        final_supplier_id = custom_id
    else:
        final_supplier_id = generate_next_supplier_id(db)

    # 7. Strictly derive audit identity from authenticated token
    authenticated_username = g.current_user.get("username", "Admin")
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    supplier_doc = {
        "supplier_id": final_supplier_id,
        "supplier_name": supplier_name,
        "contact_person": contact_person,
        "email": email,
        "phone": phone,
        "address": address,
        "city": city,
        "state": state,
        "pincode": pincode,
        "gst_number": gst_number,
        "status": raw_status,
        "created_at": now_iso,
        "updated_at": now_iso,
        "created_by": authenticated_username
    }

    try:
        db.suppliers.insert_one(supplier_doc)
    except pymongo.errors.DuplicateKeyError as dup_err:
        return jsonify({
            "error": "Conflict",
            "message": f"Duplicate key violation: {str(dup_err)}"
        }), 409

    supplier_doc.pop("_id", None)
    return jsonify({
        "success": True,
        "message": f"Supplier '{supplier_name}' registered successfully with ID '{final_supplier_id}'.",
        "supplier": supplier_doc
    }), 201


@bp.route("/api/suppliers/<supplier_id>", methods=["PATCH"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def update_supplier(supplier_id):
    """
    Update supplier information.
    Authorized for Admin and Warehouse Manager roles.
    Immutable fields (`supplier_id`, `created_at`, `created_by`) cannot be altered.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    supplier = db.suppliers.find_one({"supplier_id": supplier_id})
    if not supplier:
        return jsonify({
            "error": "Not Found",
            "message": f"Supplier with ID '{supplier_id}' was not found."
        }), 404

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({
            "error": "Bad Request",
            "message": "Expected JSON payload with update fields."
        }), 400

    # Explicitly disallow changing supplier_id
    if "supplier_id" in data and str(data["supplier_id"]).strip() != supplier_id:
        return jsonify({
            "error": "Validation Error",
            "message": "The 'supplier_id' field is immutable and cannot be modified."
        }), 400

    update_fields = {}

    # Validate and handle supplier_name
    if "supplier_name" in data:
        new_name = str(data["supplier_name"]).strip()
        if not new_name:
            return jsonify({"error": "Validation Error", "message": "'supplier_name' cannot be empty."}), 400
        existing_name = db.suppliers.find_one({
            "supplier_name": {"$regex": f"^{re.escape(new_name)}$", "$options": "i"},
            "supplier_id": {"$ne": supplier_id}
        })
        if existing_name:
            return jsonify({
                "error": "Conflict",
                "message": f"A supplier with name '{new_name}' already exists."
            }), 409
        update_fields["supplier_name"] = new_name

    # Validate and handle email
    if "email" in data:
        new_email = str(data["email"]).strip()
        if not new_email or not EMAIL_REGEX.match(new_email):
            return jsonify({"error": "Validation Error", "message": f"Invalid email format: '{new_email}'."}), 400
        update_fields["email"] = new_email

    # Validate and handle gst_number
    if "gst_number" in data:
        new_gst = str(data["gst_number"]).strip().upper() if data["gst_number"] is not None else ""
        new_gst_val = new_gst if new_gst else None
        if new_gst_val:
            existing_gst = db.suppliers.find_one({
                "gst_number": new_gst_val,
                "supplier_id": {"$ne": supplier_id}
            })
            if existing_gst:
                return jsonify({
                    "error": "Conflict",
                    "message": f"A supplier with GST number '{new_gst_val}' already exists."
                }), 409
        update_fields["gst_number"] = new_gst_val

    # Validate other text fields
    for field in ["contact_person", "phone", "address", "city", "state", "pincode"]:
        if field in data:
            val = str(data[field]).strip()
            if not val:
                return jsonify({"error": "Validation Error", "message": f"'{field}' cannot be empty."}), 400
            update_fields[field] = val

    if not update_fields:
        return jsonify({
            "error": "Validation Error",
            "message": "No valid updatable fields provided in request."
        }), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    update_fields["updated_at"] = now_iso
    update_fields["updated_by"] = g.current_user.get("username", "Admin")

    try:
        db.suppliers.update_one({"supplier_id": supplier_id}, {"$set": update_fields})
    except pymongo.errors.DuplicateKeyError as dup_err:
        return jsonify({
            "error": "Conflict",
            "message": f"Duplicate key violation: {str(dup_err)}"
        }), 409

    updated_doc = db.suppliers.find_one({"supplier_id": supplier_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Supplier '{supplier_id}' updated successfully.",
        "supplier": updated_doc
    }), 200


@bp.route("/api/suppliers/<supplier_id>/status", methods=["PATCH"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager"])
def update_supplier_status(supplier_id):
    """
    Activate or deactivate a supplier.
    Authorized for Admin and Warehouse Manager roles.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable", "message": "Could not connect to MongoDB Atlas."}), 503

    supplier = db.suppliers.find_one({"supplier_id": supplier_id})
    if not supplier:
        return jsonify({
            "error": "Not Found",
            "message": f"Supplier with ID '{supplier_id}' was not found."
        }), 404

    data = request.get_json(silent=True) or {}
    new_status = str(data.get("status", "")).strip()

    if new_status not in ["Active", "Inactive"]:
        return jsonify({
            "error": "Validation Error",
            "message": "Status must be either 'Active' or 'Inactive'."
        }), 400

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.suppliers.update_one(
        {"supplier_id": supplier_id},
        {"$set": {
            "status": new_status,
            "updated_at": now_iso,
            "updated_by": g.current_user.get("username", "Admin")
        }}
    )

    updated_doc = db.suppliers.find_one({"supplier_id": supplier_id}, {"_id": 0})
    return jsonify({
        "success": True,
        "message": f"Supplier '{supplier_id}' status updated to '{new_status}'.",
        "supplier": updated_doc
    }), 200
