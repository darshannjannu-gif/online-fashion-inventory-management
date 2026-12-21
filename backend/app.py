import os
import re
import time
import math
import secrets
import logging
import datetime
from urllib.parse import unquote
from collections import defaultdict
import pymongo
from flask import Flask, jsonify, request, g
from flask_cors import CORS
from dotenv import load_dotenv
from db import (
    check_database_health,
    get_database,
    ensure_supplier_indexes,
    ensure_po_indexes,
    ensure_gr_indexes,
    ensure_invoice_indexes,
    ensure_payment_indexes,
    ensure_return_indexes,
    ensure_return_audit_indexes,
    ensure_credit_indexes
)
from auth import (
    require_auth,
    generate_access_token,
    verify_password,
    hash_password,
    sanitize_user,
    create_user_account,
    provision_initial_admin,
    change_user_password,
    reset_user_password_by_admin,
    VALID_ROLES,
    VALID_FACILITIES
)
from excess_stock import (
    calculate_excess_stock,
    enrich_inventory_item,
    evaluate_excess_stock_dataset,
    EXCESS_STOCK_MULTIPLIER,
    DEFAULT_FALLBACK_REORDER_LEVEL
)

# Load environment configuration
_env_path = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(_env_path):
    load_dotenv(_env_path)
else:
    load_dotenv()

# Initialize Flask application
app = Flask(__name__)
logger = logging.getLogger("fashion_inventory_app")

# Restrict Cross-Origin Resource Sharing to explicitly allowed origins from environment
_raw_cors_origins = os.getenv(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173"
)
CORS_ALLOWED_ORIGINS = [
    origin.strip() for origin in _raw_cors_origins.split(",") if origin.strip()
]
CORS(app, resources={r"/api/*": {"origins": CORS_ALLOWED_ORIGINS}})

# Track server startup timestamp
SERVER_START_TIME = datetime.datetime.now(datetime.timezone.utc)


def sanitize_doc(doc):
    """Remove MongoDB _id or convert it to string for JSON serialization."""
    if not doc:
        return doc
    if "_id" in doc:
        doc["_id"] = str(doc["_id"])
    return doc


def sanitize_docs(docs):
    """Sanitize list of MongoDB documents."""
    return [sanitize_doc(d) for d in docs]


@app.route("/", methods=["GET"])
def index():
    """Root endpoint providing service metadata."""
    return jsonify({
        "service": "Online Fashion Inventory & Warehouse Management System API",
        "team": "Team 9",
        "version": "1.0.0",
        "status": "operational",
        "endpoints": {
            "health": "/api/health",
            "dashboard_summary": "/api/dashboard/summary",
            "locations": "/api/locations",
            "products": "/api/products",
            "inventory_matrix": "/api/inventory/matrix",
            "stock_requests": "/api/stock-requests",
            "transfers": "/api/transfers",
            "reservations": "/api/reservations",
            "transactions": "/api/transactions",
            "low_stock": "/api/low-stock",
            "suppliers": "/api/suppliers",
            "purchase_orders": "/api/purchase-orders",
            "goods_receipts": "/api/goods-receipts",
            "supplier_invoices": "/api/supplier-invoices",
            "supplier_payments": "/api/supplier-payments",
            "consistency_audit": "/api/consistency/audit",
            "consistency_repair": "/api/consistency/repair",
            "excess_stock": "/api/inventory/excess-stock"
        }
    }), 200


@app.route("/api/health", methods=["GET"])
def health_check():
    """Health check endpoint safely verifying server uptime and MongoDB Atlas connectivity."""
    db_health = check_database_health()
    now = datetime.datetime.now(datetime.timezone.utc)
    uptime_seconds = int((now - SERVER_START_TIME).total_seconds())

    is_db_connected = db_health.get("connected", False)

    response_payload = {
        "status": "healthy" if is_db_connected else "degraded",
        "service": "fashion-inventory-backend",
        "team": "Team 9",
        "timestamp": now.isoformat(),
        "uptime_seconds": uptime_seconds,
        "database": {
            "connected": is_db_connected,
            "target_database": db_health.get("database_name"),
            "connection_status": db_health.get("status"),
            "message": db_health.get("message")
        }
    }
    return jsonify(response_payload), 200


# =====================================================================
# E4 - STAGE 1: AUTHENTICATION & ACCESS CONTROL ENDPOINTS
# =====================================================================

@app.route("/api/auth/login", methods=["POST"])
def auth_login():
    """
    Authenticate user credentials and return signed expiring JWT access token.
    Derives identity, role, and facility scope exclusively server-side.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Bad Request", "message": "Expected JSON payload with 'username' and 'password'."}), 400

    username = str(data.get("username", "")).strip().lower()
    raw_password = data.get("password", "")
    password = raw_password if isinstance(raw_password, str) else ""

    if not username or not password:
        return jsonify({"error": "Validation Error", "message": "'username' and 'password' are required."}), 400

    user = db.users.find_one({"username": username})
    if not user:
        return jsonify({"error": "Unauthorized", "message": "Invalid username or password."}), 401

    if not verify_password(password, user.get("password_hash", "")):
        return jsonify({"error": "Unauthorized", "message": "Invalid username or password."}), 401

    if user.get("status") != "Active":
        return jsonify({"error": "Forbidden", "message": "User account is suspended or inactive."}), 403

    # Update last login timestamp and reflect it in the response object
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.users.update_one({"_id": user["_id"]}, {"$set": {"last_login": now_iso}})
    user["last_login"] = now_iso

    token = generate_access_token(user)
    return jsonify({
        "success": True,
        "message": "Login successful.",
        "token": token,
        "user": sanitize_user(user)
    }), 200


@app.route("/api/auth/me", methods=["GET"])
@require_auth()
def auth_me():
    """Return currently authenticated user profile and facility scope."""
    from flask import g
    return jsonify({
        "success": True,
        "user": g.current_user
    }), 200


@app.route("/api/auth/users", methods=["GET"])
@require_auth(allowed_roles=["Admin"])
def auth_list_users():
    """List all registered system users (Admin only)."""
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    users = list(db.users.find({}, {"password_hash": 0, "_id": 0}).sort("created_at", -1))
    return jsonify({
        "success": True,
        "count": len(users),
        "users": users
    }), 200


@app.route("/api/auth/users", methods=["POST"])
@require_auth(allowed_roles=["Admin"])
def auth_create_user():
    """Create a new user account with role and facility scope (Admin only)."""
    from flask import g
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Bad Request", "message": "Expected JSON payload"}), 400

    username = str(data.get("username", "")).strip().lower()
    password = str(data.get("password", "")).strip()
    role = str(data.get("role", "")).strip()
    facility_id = str(data.get("facility_id", "all")).strip()
    full_name = str(data.get("full_name", "")).strip()
    email = str(data.get("email", "")).strip()

    if not username or not password or not role:
        return jsonify({"error": "Validation Error", "message": "'username', 'password', and 'role' are required."}), 400

    try:
        new_user = create_user_account(
            db=db,
            username=username,
            plain_password=password,
            role=role,
            full_name=full_name,
            email=email,
            facility_id=facility_id,
            created_by=g.current_user.get("username", "Admin")
        )
        return jsonify({
            "success": True,
            "message": f"User account '{username}' successfully created.",
            "user": new_user
        }), 201
    except ValueError as val_err:
        return jsonify({"error": "Validation Error", "message": str(val_err)}), 400


@app.route("/api/auth/users/<user_id>/status", methods=["PATCH"])
@require_auth(allowed_roles=["Admin"])
def auth_update_user_status(user_id):
    """Activate or deactivate a user account (Admin only)."""
    from flask import g
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    data = request.get_json(silent=True) or {}
    new_status = str(data.get("status", "")).strip()
    if new_status not in ["Active", "Inactive", "Suspended"]:
        return jsonify({"error": "Validation Error", "message": "Status must be 'Active', 'Inactive', or 'Suspended'."}), 400

    target_user = db.users.find_one({"user_id": user_id})
    if not target_user:
        return jsonify({"error": "Not Found", "message": f"User '{user_id}' not found."}), 404

    # Prevent self-deactivation
    if g.current_user.get("user_id") == user_id and new_status != "Active":
        return jsonify({"error": "Forbidden", "message": "Administrators cannot deactivate their own account."}), 403

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.users.update_one(
        {"user_id": user_id},
        {"$set": {"status": new_status, "updated_at": now_iso, "updated_by": g.current_user.get("username")}}
    )

    updated = db.users.find_one({"user_id": user_id}, {"password_hash": 0, "_id": 0})
    return jsonify({
        "success": True,
        "message": f"User '{user_id}' status updated to '{new_status}'.",
        "user": updated
    }), 200


@app.route("/api/auth/provision-admin", methods=["POST"])
def auth_provision_initial_admin():
    """
    E4 Stage 2.1 Security Hardening:
    Public unauthenticated first-admin bootstrap is strictly disabled to prevent
    unauthorized network takeover of the administrative account.
    Initial administrator provisioning must be performed directly on the server
    console via the secure CLI tool (`provision_admin.py`), or require a verified
    setup token configured in the server environment (SETUP_SECRET_TOKEN).
    """
    setup_secret = os.getenv("SETUP_SECRET_TOKEN", "").strip()
    provided_token = request.headers.get("X-Setup-Token", "").strip()

    # Reject if setup_secret is unset or if provided token does not match
    if not setup_secret or not secrets.compare_digest(provided_token, setup_secret):
        return jsonify({
            "error": "Forbidden",
            "message": "Public initial admin provisioning via HTTP is strictly disabled. "
                       "Initial administrator accounts must be provisioned through the secure server CLI tool (provision_admin.py)."
        }), 403

    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    # Check if an active Admin already exists
    existing = db.users.find_one({"role": "Admin", "status": "Active"})
    if existing:
        return jsonify({
            "error": "Conflict",
            "message": "An administrator account is already provisioned in the system."
        }), 409

    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "admin")).strip().lower() or "admin"
    password = str(data.get("password", "")).strip() or None
    full_name = str(data.get("full_name", "Team 9 Administrator")).strip()
    email = str(data.get("email", "admin@atelier.ims")).strip()

    try:
        admin_doc, raw_pass = provision_initial_admin(
            db=db,
            username=username,
            password=password,
            full_name=full_name,
            email=email
        )
        resp = {
            "success": True,
            "message": "Initial administrator account successfully provisioned.",
            "user": admin_doc
        }
        if raw_pass:
            resp["temporary_password"] = raw_pass
        return jsonify(resp), 201
    except ValueError as err:
        return jsonify({"error": "Validation Error", "message": str(err)}), 400


@app.route("/api/auth/change-password", methods=["POST"])
@require_auth()
def auth_change_password():
    """
    E4 Stage 3: Self-service password change for currently authenticated user.
    Requires current password verification and enforces minimum 8 characters.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    data = request.get_json(silent=True) or {}
    current_pass = str(data.get("current_password", "")).strip()
    new_pass = str(data.get("new_password", "")).strip()

    if not current_pass or not new_pass:
        return jsonify({
            "error": "Validation Error",
            "message": "Both 'current_password' and 'new_password' are required."
        }), 400

    user_id = g.current_user.get("user_id")
    try:
        updated_user = change_user_password(
            db=db,
            user_id=user_id,
            current_password=current_pass,
            new_password=new_pass
        )
        return jsonify({
            "success": True,
            "message": "Password changed successfully.",
            "user": updated_user
        }), 200
    except PermissionError as p_err:
        return jsonify({"error": "Unauthorized", "message": str(p_err)}), 401
    except ValueError as v_err:
        return jsonify({"error": "Validation Error", "message": str(v_err)}), 400


@app.route("/api/auth/users/<user_id>/reset-password", methods=["POST"])
@require_auth(allowed_roles=["Admin"])
def auth_admin_reset_password(user_id):
    """
    E4 Stage 3: Administrative password reset (Admin only).
    Allows Admin to reset any user's password with custom or auto-generated secure token.
    """
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    data = request.get_json(silent=True) or {}
    new_pass = str(data.get("new_password", "")).strip() or None

    try:
        updated_user, temp_pass = reset_user_password_by_admin(
            db=db,
            user_id=user_id,
            new_password=new_pass,
            reset_by=g.current_user.get("username", "Admin")
        )
        resp = {
            "success": True,
            "message": f"Password for user '{user_id}' has been reset successfully.",
            "user": updated_user
        }
        if temp_pass:
            resp["temporary_password"] = temp_pass
        return jsonify(resp), 200
    except ValueError as err:
        return jsonify({"error": "Validation Error", "message": str(err)}), 400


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


def generate_next_supplier_id(db) -> str:
    """Generate sequential SUP0001 identifier."""
    latest = db.suppliers.find_one(
        {"supplier_id": {"$regex": r"^SUP\d{4,}$"}},
        sort=[("supplier_id", -1)]
    )
    if not latest or "supplier_id" not in latest:
        return "SUP0001"
    try:
        num = int(str(latest["supplier_id"])[3:]) + 1
        return f"SUP{num:04d}"
    except (ValueError, IndexError):
        return "SUP0001"


@app.route("/api/suppliers", methods=["GET"])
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


@app.route("/api/suppliers/<supplier_id>", methods=["GET"])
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


@app.route("/api/suppliers", methods=["POST"])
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


@app.route("/api/suppliers/<supplier_id>", methods=["PATCH"])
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


@app.route("/api/suppliers/<supplier_id>/status", methods=["PATCH"])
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


def generate_next_po_id(db) -> str:
    """Generate sequential PO0001 identifier."""
    latest = db.purchase_orders.find_one(
        {"purchase_order_id": {"$regex": r"^PO\d{4,}$"}},
        sort=[("purchase_order_id", -1)]
    )
    if not latest or "purchase_order_id" not in latest:
        return "PO0001"
    try:
        num = int(str(latest["purchase_order_id"])[2:]) + 1
        return f"PO{num:04d}"
    except (ValueError, IndexError):
        return "PO0001"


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


@app.route("/api/purchase-orders", methods=["GET"])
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


@app.route("/api/purchase-orders/<purchase_order_id>", methods=["GET"])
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


@app.route("/api/purchase-orders", methods=["POST"])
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
    except pymongo.errors.DuplicateKeyError:
        logger.warning("Duplicate purchase order ID attempted: %s", po_doc.get("purchase_order_id"))
        return jsonify({"error": "Conflict", "message": "A purchase order with this ID already exists."}), 409

    po_doc.pop("_id", None)
    return jsonify({
        "success": True,
        "message": f"Purchase order '{final_po_id}' successfully created as Draft.",
        "purchase_order": po_doc
    }), 201


@app.route("/api/purchase-orders/<purchase_order_id>", methods=["PATCH"])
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


@app.route("/api/purchase-orders/<purchase_order_id>/submit", methods=["POST"])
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


@app.route("/api/purchase-orders/<purchase_order_id>/approve", methods=["POST"])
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


@app.route("/api/purchase-orders/<purchase_order_id>/reject", methods=["POST"])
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


@app.route("/api/purchase-orders/<purchase_order_id>/cancel", methods=["POST"])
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


# =====================================================================
# E5.3: GOODS RECEIPT & INWARD STOCK MANAGEMENT MODULE
# =====================================================================

def generate_next_gr_id(db, session=None) -> str:
    """Generate sequential GR0001 identifier."""
    latest = db.goods_receipts.find_one(
        {"goods_receipt_id": {"$regex": r"^GR\d{4,}$"}},
        sort=[("goods_receipt_id", -1)],
        session=session
    )
    if not latest or "goods_receipt_id" not in latest:
        return "GR0001"
    try:
        num = int(str(latest["goods_receipt_id"])[2:]) + 1
        return f"GR{num:04d}"
    except (ValueError, IndexError):
        return "GR0001"


@app.route("/api/goods-receipts/eligible-pos", methods=["GET"])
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


@app.route("/api/goods-receipts", methods=["GET"])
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


@app.route("/api/goods-receipts/<receipt_id>", methods=["GET"])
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


@app.route("/api/goods-receipts", methods=["POST"])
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


# =====================================================================
# E5.4: SUPPLIER INVOICE, PAYMENT & PURCHASE TRACKING MODULE
# =====================================================================

def generate_next_invoice_id(db, session=None) -> str:
    """Generate sequential INV0001 identifier."""
    latest = db.supplier_invoices.find_one(
        {"invoice_id": {"$regex": r"^INV\d{4,}$"}},
        sort=[("invoice_id", -1)],
        session=session
    )
    if not latest or "invoice_id" not in latest:
        return "INV0001"
    try:
        num = int(str(latest["invoice_id"])[3:]) + 1
        return f"INV{num:04d}"
    except (ValueError, IndexError):
        return "INV0001"


def generate_next_payment_id(db, session=None) -> str:
    """Generate sequential PAY0001 identifier."""
    latest = db.supplier_payments.find_one(
        {"payment_id": {"$regex": r"^PAY\d{4,}$"}},
        sort=[("payment_id", -1)],
        session=session
    )
    if not latest or "payment_id" not in latest:
        return "PAY0001"
    try:
        num = int(str(latest["payment_id"])[3:]) + 1
        return f"PAY{num:04d}"
    except (ValueError, IndexError):
        return "PAY0001"


def generate_next_credit_id(db, session=None) -> str:
    """Generate sequential CRD0001 identifier."""
    latest = db.supplier_credits.find_one(
        {"credit_id": {"$regex": r"^CRD\d{4,}$"}},
        sort=[("credit_id", -1)],
        session=session
    )
    if not latest or "credit_id" not in latest:
        return "CRD0001"
    try:
        num = int(str(latest["credit_id"])[3:]) + 1
        return f"CRD{num:04d}"
    except (ValueError, IndexError):
        return "CRD0001"


def compute_invoice_payment_status(total_amount: float, paid_amount: float, due_date_str: str, credit_amount: float = 0.0) -> str:
    """
    Compute invoice payment status according to E5.4 and return credit rules:
    - Paid: outstanding balance equals zero (or <= 0.005)
    - Partially Paid: (paid + credit) > 0, balance remains, and not overdue
    - Unpaid: (paid + credit) == 0, and not overdue
    - Overdue: balance remains and due date has passed
    """
    outstanding = round(float(total_amount) - float(paid_amount) - float(credit_amount), 2)
    if outstanding <= 0.005:
        return "Paid"

    is_overdue = False
    if due_date_str:
        try:
            clean_due = str(due_date_str).split("T")[0].strip()
            due_dt = datetime.datetime.strptime(clean_due, "%Y-%m-%d").date()
            today_dt = datetime.datetime.now(datetime.timezone.utc).date()
            if today_dt > due_dt:
                is_overdue = True
        except Exception:
            pass

    if is_overdue:
        return "Overdue"
    if (float(paid_amount) + float(credit_amount)) > 0.005:
        return "Partially Paid"
    return "Unpaid"


@app.route("/api/supplier-invoices/candidates", methods=["GET"])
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


@app.route("/api/supplier-invoices", methods=["GET"])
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


@app.route("/api/supplier-invoices/<invoice_id>", methods=["GET"])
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


@app.route("/api/supplier-invoices", methods=["POST"])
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


@app.route("/api/supplier-payments", methods=["GET"])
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


@app.route("/api/supplier-payments/<payment_id>", methods=["GET"])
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


@app.route("/api/supplier-payments", methods=["POST"])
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
            logger.exception("Failed to record supplier payment for invoice %s", invoice_id)
            return jsonify({"error": "Transaction Error", "message": "Failed to record payment due to a database error."}), 500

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


@app.route("/api/suppliers/<supplier_id>/financial-summary", methods=["GET"])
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


@app.route("/api/suppliers/<supplier_id>/purchase-history", methods=["GET"])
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


@app.route("/api/supplier-financial-summary", methods=["GET"])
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


@app.route("/api/supplier-credits", methods=["GET"])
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


# =====================================================================
# E5.5.1: SUPPLIER RETURNS MANAGEMENT MODULE (DATABASE & API FOUNDATION)
# =====================================================================

def generate_next_return_id(db, session=None) -> str:
    """Generate sequential RET0001 identifier."""
    latest = db.supplier_returns.find_one(
        {"return_id": {"$regex": r"^RET\d{4,}$"}},
        sort=[("return_id", -1)],
        session=session
    )
    if not latest or "return_id" not in latest:
        return "RET0001"
    try:
        num = int(str(latest["return_id"])[3:]) + 1
        return f"RET{num:04d}"
    except (ValueError, IndexError):
        return "RET0001"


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


def parse_date_param(val: str, is_end: bool = False) -> Optional[str]:
    """
    Validate and normalize date filter string (YYYY-MM-DD or ISO 8601).
    Returns normalized ISO string or raises ValueError.
    """
    if not val:
        return None
    val = val.strip()
    if len(val) == 10:
        try:
            datetime.datetime.strptime(val, "%Y-%m-%d")
            return f"{val}T23:59:59Z" if is_end else f"{val}T00:00:00Z"
        except ValueError:
            raise ValueError(f"Invalid date format '{val}'. Expected YYYY-MM-DD.")
    try:
        iso_clean = val.replace("Z", "+00:00")
        datetime.datetime.fromisoformat(iso_clean)
        return val
    except ValueError:
        raise ValueError(f"Invalid ISO datetime format '{val}'.")


def generate_next_return_audit_id(db, session=None) -> str:
    """Generate sequential AUD-RET-00001 identifier."""
    latest = db.supplier_return_audits.find_one(
        {"audit_id": {"$regex": r"^AUD-RET-\d{5,}$"}},
        sort=[("audit_id", -1)],
        session=session
    )
    if not latest or "audit_id" not in latest:
        return "AUD-RET-00001"
    try:
        num = int(str(latest["audit_id"])[8:]) + 1
        return f"AUD-RET-{num:05d}"
    except (ValueError, IndexError):
        return "AUD-RET-00001"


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



@app.route("/api/supplier-returns", methods=["GET"])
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


@app.route("/api/supplier-returns/audit-events", methods=["GET"])
@app.route("/api/supplier-returns/history", methods=["GET"])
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


@app.route("/api/supplier-returns/reports/summary", methods=["GET"])
@app.route("/api/supplier-returns/summary", methods=["GET"])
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


@app.route("/api/supplier-returns/<return_id>", methods=["GET"])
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


@app.route("/api/supplier-returns/<return_id>/history", methods=["GET"])
@app.route("/api/supplier-returns/<return_id>/audit-history", methods=["GET"])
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


@app.route("/api/supplier-returns/<return_id>/tracking", methods=["GET"])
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



@app.route("/api/supplier-returns", methods=["POST"])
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


@app.route("/api/supplier-returns/<return_id>", methods=["PATCH"])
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


@app.route("/api/supplier-returns/<return_id>/submit", methods=["POST"])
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


@app.route("/api/supplier-returns/<return_id>/approve", methods=["POST"])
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


@app.route("/api/supplier-returns/<return_id>/reject", methods=["POST"])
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


@app.route("/api/supplier-returns/<return_id>/cancel", methods=["POST"])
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


@app.route("/api/supplier-returns/<return_id>/dispatch", methods=["POST"])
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

                    # Deduct quantity_on_hand; reserved_quantity unchanged
                    db.inventory.update_one(
                        {"sku": sku, "location_id": warehouse_id},
                        {
                            "$inc": {"quantity_on_hand": -qty_to_deduct},
                            "$set": {"last_updated": now_iso}
                        },
                        session=session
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
            logger.exception("Failed to dispatch supplier return %s", return_id)
            return jsonify({"error": "Dispatch Error", "message": "Failed to dispatch return due to a database error."}), 500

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

            db.inventory.update_one(
                {"sku": sku, "location_id": warehouse_id},
                {
                    "$inc": {"quantity_on_hand": -qty_to_deduct},
                    "$set": {"last_updated": now_iso}
                }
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


@app.route("/api/dashboard/summary", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager", "Store Staff"])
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


@app.route("/api/locations", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager", "Store Staff"])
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


@app.route("/api/products", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager", "Store Staff"])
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


@app.route("/api/products", methods=["POST"])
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


@app.route("/api/inventory/matrix", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager", "Store Staff"])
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


def generate_next_transaction_id(db, session=None):
    """Generate next sequential TXN ID like TXN001201 with collision resistance."""
    last_txn = db.transactions.find_one(
        {"transaction_id": {"$regex": "^TXN"}},
        sort=[("transaction_id", -1)],
        projection={"transaction_id": 1, "_id": 0},
        session=session
    )
    if last_txn and "transaction_id" in last_txn:
        match = re.search(r"\d+", last_txn["transaction_id"])
        if match:
            next_num = int(match.group()) + 1
            return f"TXN{next_num:06d}"
    count = db.transactions.count_documents({}, session=session)
    return f"TXN{count + 1:06d}"


def generate_next_request_id(db, session=None):
    """Generate next sequential Request ID like REQ0101 with collision resistance."""
    last_req = db.stock_requests.find_one(
        {"request_id": {"$regex": "^REQ"}},
        sort=[("request_id", -1)],
        projection={"request_id": 1, "_id": 0},
        session=session
    )
    if last_req and "request_id" in last_req:
        match = re.search(r"\d+", last_req["request_id"])
        if match:
            next_num = int(match.group()) + 1
            return f"REQ{next_num:04d}"
    count = db.stock_requests.count_documents({}, session=session)
    return f"REQ{count + 1:04d}"


def generate_next_reservation_id(db, session=None):
    """Generate next sequential Reservation ID like RES0054 with collision resistance."""
    last_res = db.reservations.find_one(
        {"reservation_id": {"$regex": "^RES"}},
        sort=[("reservation_id", -1)],
        projection={"reservation_id": 1, "_id": 0},
        session=session
    )
    if last_res and "reservation_id" in last_res:
        match = re.search(r"\d+", last_res["reservation_id"])
        if match:
            next_num = int(match.group()) + 1
            return f"RES{next_num:04d}"
    count = db.reservations.count_documents({}, session=session)
    return f"RES{count + 1:04d}"


def generate_next_transfer_id(db, session=None):
    """Generate next sequential Transfer ID like TRF0034 with collision resistance."""
    last_trf = db.transfers.find_one(
        {"transfer_id": {"$regex": "^TRF"}},
        sort=[("transfer_id", -1)],
        projection={"transfer_id": 1, "_id": 0},
        session=session
    )
    if last_trf and "transfer_id" in last_trf:
        match = re.search(r"\d+", last_trf["transfer_id"])
        if match:
            next_num = int(match.group()) + 1
            return f"TRF{next_num:04d}"
    count = db.transfers.count_documents({}, session=session)
    return f"TRF{count + 1:04d}"


# =====================================================================
# E4 STAGE 2: RBAC & FACILITY SCOPE ENFORCEMENT
# User identity, role, and facility scope are derived strictly from
# verified JWT tokens and active database users via @require_auth.
# Client-supplied headers (e.g. X-User-Role) and payload bodies are
# completely ignored and untrusted for authorization.
# =====================================================================


def sync_low_stock(db, sku, location_id, session=None):
    """Synchronize low_stock collection status with inventory table."""
    inv = db.inventory.find_one({"sku": sku, "location_id": location_id}, session=session)
    if not inv:
        return
    qoh = int(inv.get("quantity_on_hand", 0))
    reorder = int(inv.get("reorder_level", 12))
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if qoh <= reorder:
        stock_status = "OUT_OF_STOCK" if qoh == 0 else "LOW_STOCK"
        db.low_stock.update_one(
            {"sku": sku, "location_id": location_id},
            {
                "$set": {
                    "sku": sku,
                    "variant_id": inv.get("variant_id"),
                    "location_id": location_id,
                    "location_name": inv.get("location_name"),
                    "quantity_on_hand": qoh,
                    "reserved_quantity": int(inv.get("reserved_quantity", 0)),
                    "reorder_level": reorder,
                    "stock_status": stock_status,
                    "last_updated": now_iso
                }
            },
            upsert=True,
            session=session
        )
    else:
        db.low_stock.delete_one({"sku": sku, "location_id": location_id}, session=session)


@app.route("/api/inventory/excess-stock", methods=["GET"])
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


@app.route("/api/inventory", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager", "Store Staff"])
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


@app.route("/api/inventory/adjust", methods=["POST"])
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
            logger.exception("Failed to record audit transaction for adjustment on %s at %s", sku, location_id)
            return jsonify({
                "error": "Audit Log Failure",
                "message": "Failed to record audit transaction; stock modification was rolled back."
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


@app.route("/api/inventory/<path:sku>/<location_id>", methods=["DELETE"])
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


@app.route("/api/stock-requests", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager", "Store Staff"])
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


@app.route("/api/stock-requests/<request_id>", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager", "Store Staff"])
def get_single_stock_request(request_id):
    """Get single stock replenishment request by ID."""
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    req_doc = db.stock_requests.find_one({"request_id": request_id}, {"_id": 0})
    if not req_doc:
        return jsonify({"error": "Not Found", "message": f"Stock request '{request_id}' not found."}), 404
    return jsonify(sanitize_doc(req_doc)), 200


@app.route("/api/stock-requests", methods=["POST"])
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


@app.route("/api/stock-requests/<request_id>/approve", methods=["POST"])
@app.route("/api/stock-requests/approve", methods=["POST"])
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
            logger.exception("Failed to record reservation for stock request %s", req_id)
            return jsonify({"error": "Database Error", "message": "Failed to record reservation; changes were rolled back."}), 500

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
            logger.exception("Failed to log audit transaction for approved stock request %s", req_id)
            return jsonify({"error": "Database Error", "message": "Failed to log audit transaction; changes were rolled back."}), 500

        sync_low_stock(db, sku, from_loc)
        updated_req = db.stock_requests.find_one({"request_id": req_id}, {"_id": 0})
        return jsonify({
            "success": True,
            "message": f"Stock request {req_id} approved and {qty} units reserved at {inv.get('location_name')} (standalone mode).",
            "request": sanitize_doc(updated_req),
            "reservation": sanitize_doc(res_doc),
            "transaction": sanitize_doc(audit_doc)
        }), 200


@app.route("/api/stock-requests/<request_id>/reject", methods=["POST"])
@app.route("/api/stock-requests/reject", methods=["POST"])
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


@app.route("/api/stock-requests/<request_id>/dispatch", methods=["POST"])
@app.route("/api/transfers/dispatch", methods=["POST"])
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
            logger.exception("Failed to record transfer for stock request %s", req_id)
            return jsonify({"error": "Database Error", "message": "Failed to record transfer; changes were rolled back."}), 500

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
            logger.exception("Failed to log audit transaction for dispatched stock request %s", req_id)
            return jsonify({"error": "Database Error", "message": "Failed to log audit transaction; changes were rolled back."}), 500

        sync_low_stock(db, sku, from_loc)
        updated_req = db.stock_requests.find_one({"request_id": req_id}, {"_id": 0})
        return jsonify({
            "success": True,
            "message": f"Stock request {req_id} dispatched under Transfer {trf_id} (standalone mode).",
            "request": sanitize_doc(updated_req),
            "transfer": sanitize_doc(trf_doc),
            "transaction": sanitize_doc(audit_doc)
        }), 200


@app.route("/api/transfers", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager", "Store Staff"])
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


@app.route("/api/transfers/<transfer_id>", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager", "Store Staff"])
def get_single_transfer(transfer_id):
    """Get single transfer manifest by ID."""
    db = get_database()
    if db is None:
        return jsonify({"error": "Database unavailable"}), 503

    trf_doc = db.transfers.find_one({"transfer_id": transfer_id}, {"_id": 0})
    if not trf_doc:
        return jsonify({"error": "Not Found", "message": f"Transfer '{transfer_id}' not found."}), 404
    return jsonify(sanitize_doc(trf_doc)), 200


@app.route("/api/transfers/<transfer_id>/receive", methods=["POST"])
@app.route("/api/transfers/receive", methods=["POST"])
@app.route("/api/stock-requests/<request_id>/receive", methods=["POST"])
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
            logger.exception("Failed to log audit transaction for received transfer %s", trf_doc.get("transfer_id"))
            return jsonify({"error": "Database Error", "message": "Failed to log audit transaction; changes were rolled back."}), 500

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


@app.route("/api/reservations", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager", "Store Staff"])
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


@app.route("/api/transactions", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager", "Store Staff"])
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


@app.route("/api/low-stock", methods=["GET"])
@require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager", "Store Staff"])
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


def validate_inventory_invariants(inv_doc):
    """
    E3 - Validate the core stock invariant:
    quantity_on_hand >= reserved_quantity >= 0.
    Returns a list of violation messages, or empty list if valid.
    """
    violations = []
    if not inv_doc:
        return ["Inventory record is missing"]

    qoh = inv_doc.get("quantity_on_hand", 0)
    reserved = inv_doc.get("reserved_quantity", 0)

    if not isinstance(qoh, (int, float)) or qoh < 0:
        violations.append(f"Negative stock on hand: quantity_on_hand={qoh} < 0")
    if not isinstance(reserved, (int, float)) or reserved < 0:
        violations.append(f"Negative reserved stock: reserved_quantity={reserved} < 0")
    if isinstance(qoh, (int, float)) and isinstance(reserved, (int, float)) and qoh < reserved:
        violations.append(
            f"Over-reserved stock: quantity_on_hand={qoh} < reserved_quantity={reserved} (available={qoh - reserved} < 0)"
        )

    return violations


def run_consistency_audit(db, category_filter=None, limit=500):
    """
    E3 - Core Consistency Audit Engine.
    Executes a comprehensive non-destructive audit across:
      1. Inventory Invariants (quantity_on_hand >= reserved_quantity >= 0)
      2. Reservation vs Inventory Drift (inventory.reserved_quantity == sum(active reservations))
      3. Orphaned Records (reservations/transfers missing parent request or catalog references)
      4. Duplicate Lifecycle Records (multiple active reservations or transfers per request)
      5. Quantity Mismatches (request vs reservation vs transfer quantities)
      6. Lifecycle Status Anomalies (state machine transition inconsistencies)
      7. Referential Integrity (SKUs and facilities missing in catalog/locations)

    Returns structured report without modifying any database records.
    """
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # In-memory bulk lookups for high performance (<1s)
    products = {p["sku"]: p for p in db.products.find({}, {"sku": 1, "name": 1, "_id": 0})}
    locations = {l["location_id"]: l for l in db.locations.find({}, {"location_id": 1, "name": 1, "type": 1, "_id": 0})}
    requests = {r["request_id"]: r for r in db.stock_requests.find({}, {"_id": 0})}
    reservations = list(db.reservations.find({}, {"_id": 0}))
    transfers = list(db.transfers.find({}, {"_id": 0}))
    inventory = list(db.inventory.find({}, {"_id": 0}))

    violations = []

    # 1. Map active reservations by request_id and (sku, warehouse_id)
    active_res_by_sku_loc = defaultdict(int)
    res_by_req = defaultdict(list)
    for r in reservations:
        req_id = r.get("request_id")
        if req_id:
            res_by_req[req_id].append(r)
        if r.get("status") == "Active":
            sku = r.get("sku")
            wh = r.get("warehouse_id")
            if sku and wh:
                active_res_by_sku_loc[(sku, wh)] += int(r.get("reserved_quantity", 0))

    # Map transfers by request_id
    trf_by_req = defaultdict(list)
    for t in transfers:
        req_id = t.get("request_id")
        if req_id:
            trf_by_req[req_id].append(t)

    # 2. Check Inventory Invariants & Reservation Drift
    critical_invariant_count = 0
    reservation_drift_count = 0
    ref_integrity_count = 0

    for inv in inventory:
        sku = inv.get("sku")
        loc_id = inv.get("location_id")
        qoh = int(inv.get("quantity_on_hand", 0))
        curr_res = int(inv.get("reserved_quantity", 0))

        # Invariant check: QOH >= Reserved >= 0
        inv_errors = validate_inventory_invariants(inv)
        if inv_errors:
            critical_invariant_count += len(inv_errors)
            for err in inv_errors:
                violations.append({
                    "id": f"VIOL-INV-{sku}-{loc_id}",
                    "category": "INVENTORY_INVARIANT",
                    "severity": "CRITICAL",
                    "entity_type": "inventory",
                    "entity_id": f"{sku}@{loc_id}",
                    "sku": sku,
                    "location_id": loc_id,
                    "description": f"Stock invariant breached for SKU '{sku}' at '{loc_id}': {err}",
                    "details": {"quantity_on_hand": qoh, "reserved_quantity": curr_res},
                    "repairable": False,
                    "repair_action": None
                })

        # Referential integrity check
        if sku not in products:
            ref_integrity_count += 1
            violations.append({
                "id": f"VIOL-REF-SKU-{sku}-{loc_id}",
                "category": "REFERENTIAL_INTEGRITY",
                "severity": "HIGH",
                "entity_type": "inventory",
                "entity_id": f"{sku}@{loc_id}",
                "sku": sku,
                "location_id": loc_id,
                "description": f"Inventory references SKU '{sku}' which is absent in catalog.",
                "repairable": False,
                "repair_action": None
            })
        if loc_id not in locations:
            ref_integrity_count += 1
            violations.append({
                "id": f"VIOL-REF-LOC-{sku}-{loc_id}",
                "category": "REFERENTIAL_INTEGRITY",
                "severity": "HIGH",
                "entity_type": "inventory",
                "entity_id": f"{sku}@{loc_id}",
                "sku": sku,
                "location_id": loc_id,
                "description": f"Inventory references location '{loc_id}' which is absent in locations table.",
                "repairable": False,
                "repair_action": None
            })

        # Reservation drift check: reserved_quantity == active reservations sum
        active_sum = active_res_by_sku_loc.get((sku, loc_id), 0)
        if curr_res != active_sum:
            reservation_drift_count += 1
            drift_diff = curr_res - active_sum
            violations.append({
                "id": f"VIOL-DRIFT-{sku}-{loc_id}",
                "category": "RESERVATION_DRIFT",
                "severity": "MEDIUM",
                "entity_type": "inventory",
                "entity_id": f"{sku}@{loc_id}",
                "sku": sku,
                "location_id": loc_id,
                "description": f"Reserved stock on inventory record ({curr_res}) drifts from active reservations sum ({active_sum}) by {drift_diff:+d} units.",
                "details": {
                    "inventory_reserved_quantity": curr_res,
                    "active_reservations_sum": active_sum,
                    "drift_delta": drift_diff,
                    "quantity_on_hand": qoh
                },
                "repairable": True,
                "repair_action": "reconcile_reserved_stock"
            })

    # 3. Check Orphaned Records
    orphaned_count = 0
    for r in reservations:
        res_id = r.get("reservation_id")
        req_id = r.get("request_id")
        if req_id not in requests:
            orphaned_count += 1
            violations.append({
                "id": f"VIOL-ORPH-RES-{res_id}",
                "category": "ORPHANED_RECORD",
                "severity": "HIGH",
                "entity_type": "reservation",
                "entity_id": res_id,
                "sku": r.get("sku"),
                "location_id": r.get("warehouse_id"),
                "description": f"Reservation '{res_id}' references non-existent stock request '{req_id}'.",
                "repairable": False,
                "repair_action": None
            })

    for t in transfers:
        trf_id = t.get("transfer_id")
        req_id = t.get("request_id")
        if req_id not in requests:
            orphaned_count += 1
            violations.append({
                "id": f"VIOL-ORPH-TRF-{trf_id}",
                "category": "ORPHANED_RECORD",
                "severity": "HIGH",
                "entity_type": "transfer",
                "entity_id": trf_id,
                "sku": t.get("sku"),
                "location_id": t.get("from_location_id"),
                "description": f"Transfer '{trf_id}' references non-existent stock request '{req_id}'.",
                "repairable": False,
                "repair_action": None
            })

    # 4. Check Duplicate Lifecycle Records
    duplicate_count = 0
    for req_id, rlist in res_by_req.items():
        active_list = [r for r in rlist if r.get("status") == "Active"]
        if len(active_list) > 1:
            duplicate_count += 1
            violations.append({
                "id": f"VIOL-DUP-RES-{req_id}",
                "category": "DUPLICATE_LIFECYCLE",
                "severity": "CRITICAL",
                "entity_type": "stock_request",
                "entity_id": req_id,
                "description": f"Request '{req_id}' has {len(active_list)} duplicate active reservations: {[r.get('reservation_id') for r in active_list]}.",
                "repairable": False,
                "repair_action": None
            })

    for req_id, tlist in trf_by_req.items():
        if len(tlist) > 1:
            duplicate_count += 1
            violations.append({
                "id": f"VIOL-DUP-TRF-{req_id}",
                "category": "DUPLICATE_LIFECYCLE",
                "severity": "CRITICAL",
                "entity_type": "stock_request",
                "entity_id": req_id,
                "description": f"Request '{req_id}' has {len(tlist)} duplicate transfer manifests: {[t.get('transfer_id') for t in tlist]}.",
                "repairable": False,
                "repair_action": None
            })

    # 5. Check Quantity Mismatches
    qty_mismatch_count = 0
    for req_id, req in requests.items():
        req_qty = int(req.get("requested_quantity", 0))
        for r in res_by_req.get(req_id, []):
            res_qty = int(r.get("reserved_quantity", 0))
            if res_qty != req_qty:
                qty_mismatch_count += 1
                violations.append({
                    "id": f"VIOL-QTY-RES-{r.get('reservation_id')}",
                    "category": "QUANTITY_MISMATCH",
                    "severity": "HIGH",
                    "entity_type": "reservation",
                    "entity_id": r.get("reservation_id"),
                    "description": f"Reservation '{r.get('reservation_id')}' quantity ({res_qty}) does not match request '{req_id}' quantity ({req_qty}).",
                    "repairable": False,
                    "repair_action": None
                })
        for t in trf_by_req.get(req_id, []):
            trf_qty = int(t.get("quantity", 0))
            if trf_qty != req_qty:
                qty_mismatch_count += 1
                violations.append({
                    "id": f"VIOL-QTY-TRF-{t.get('transfer_id')}",
                    "category": "QUANTITY_MISMATCH",
                    "severity": "HIGH",
                    "entity_type": "transfer",
                    "entity_id": t.get("transfer_id"),
                    "description": f"Transfer '{t.get('transfer_id')}' quantity ({trf_qty}) does not match request '{req_id}' quantity ({req_qty}).",
                    "repairable": False,
                    "repair_action": None
                })

    # 6. Check Lifecycle Status Anomalies
    lifecycle_anomaly_count = 0
    for req_id, req in requests.items():
        st = req.get("status")
        rlist = res_by_req.get(req_id, [])
        tlist = trf_by_req.get(req_id, [])
        active_res = [r for r in rlist if r.get("status") == "Active"]

        if st == "Pending":
            if active_res:
                lifecycle_anomaly_count += 1
                violations.append({
                    "id": f"VIOL-LIFECYCLE-PEND-RES-{req_id}",
                    "category": "LIFECYCLE_ANOMALY",
                    "severity": "HIGH",
                    "entity_type": "stock_request",
                    "entity_id": req_id,
                    "description": f"Request '{req_id}' is Pending but has active reservation '{active_res[0].get('reservation_id')}'.",
                    "repairable": False,
                    "repair_action": None
                })
            if tlist:
                lifecycle_anomaly_count += 1
                violations.append({
                    "id": f"VIOL-LIFECYCLE-PEND-TRF-{req_id}",
                    "category": "LIFECYCLE_ANOMALY",
                    "severity": "HIGH",
                    "entity_type": "stock_request",
                    "entity_id": req_id,
                    "description": f"Request '{req_id}' is Pending but has transfer manifest '{tlist[0].get('transfer_id')}'.",
                    "repairable": False,
                    "repair_action": None
                })
        elif st == "Approved":
            if not active_res and not tlist:
                lifecycle_anomaly_count += 1
                violations.append({
                    "id": f"VIOL-LIFECYCLE-APP-NORES-{req_id}",
                    "category": "LIFECYCLE_ANOMALY",
                    "severity": "HIGH",
                    "entity_type": "stock_request",
                    "entity_id": req_id,
                    "description": f"Request '{req_id}' is marked Approved but lacks an active reservation document.",
                    "details": {"status": st, "reservations": len(rlist), "transfers": len(tlist)},
                    "repairable": False,
                    "repair_action": None
                })
        elif st in ["Dispatched", "In Transit"]:
            if not tlist:
                lifecycle_anomaly_count += 1
                violations.append({
                    "id": f"VIOL-LIFECYCLE-DISP-NOTRF-{req_id}",
                    "category": "LIFECYCLE_ANOMALY",
                    "severity": "HIGH",
                    "entity_type": "stock_request",
                    "entity_id": req_id,
                    "description": f"Request '{req_id}' is marked Dispatched/In Transit but has no transfer manifest.",
                    "repairable": False,
                    "repair_action": None
                })
        elif st == "Received":
            if not tlist or not any(t.get("status") == "Received" for t in tlist):
                lifecycle_anomaly_count += 1
                violations.append({
                    "id": f"VIOL-LIFECYCLE-REC-NOTRF-{req_id}",
                    "category": "LIFECYCLE_ANOMALY",
                    "severity": "HIGH",
                    "entity_type": "stock_request",
                    "entity_id": req_id,
                    "description": f"Request '{req_id}' is marked Received but has no corresponding Received transfer manifest.",
                    "repairable": False,
                    "repair_action": None
                })
        elif st == "Rejected":
            if active_res:
                lifecycle_anomaly_count += 1
                violations.append({
                    "id": f"VIOL-LIFECYCLE-REJ-ACTIVE-RES-{req_id}",
                    "category": "LIFECYCLE_ANOMALY",
                    "severity": "HIGH",
                    "entity_type": "stock_request",
                    "entity_id": req_id,
                    "description": f"Request '{req_id}' is Rejected but still retains an active reservation '{active_res[0].get('reservation_id')}'.",
                    "repairable": True,
                    "repair_action": "release_stale_reservation"
                })

    for t in transfers:
        trf_id = t.get("transfer_id")
        req_id = t.get("request_id")
        req = requests.get(req_id)
        if req and t.get("status") == "Received" and req.get("status") not in ["Received", "Completed"]:
            lifecycle_anomaly_count += 1
            violations.append({
                "id": f"VIOL-LIFECYCLE-TRF-REC-REQ-NOT-{trf_id}",
                "category": "LIFECYCLE_ANOMALY",
                "severity": "MEDIUM",
                "entity_type": "stock_request",
                "entity_id": req_id,
                "description": f"Transfer '{trf_id}' is Received, but linked request '{req_id}' is '{req.get('status')}'.",
                "repairable": True,
                "repair_action": "sync_request_received"
            })

    total_violations = len(violations)
    repairable_count = sum(1 for v in violations if v.get("repairable"))
    unrepairable_count = total_violations - repairable_count

    # Optional category filter
    filtered_violations = violations
    if category_filter and category_filter != "all":
        cat_upper = category_filter.upper().strip()
        filtered_violations = [v for v in violations if v["category"] == cat_upper]

    limited_violations = filtered_violations[:limit]

    return {
        "status": "healthy" if total_violations == 0 else "violations_detected",
        "timestamp": now_iso,
        "summary": {
            "total_inventory_audited": len(inventory),
            "total_requests_audited": len(requests),
            "total_reservations_audited": len(reservations),
            "total_transfers_audited": len(transfers),
            "total_violations": total_violations,
            "critical_invariant_violations": critical_invariant_count,
            "reservation_drift_count": reservation_drift_count,
            "lifecycle_anomalies": lifecycle_anomaly_count,
            "orphaned_records": orphaned_count,
            "duplicate_lifecycle_records": duplicate_count,
            "quantity_mismatches": qty_mismatch_count,
            "referential_integrity_violations": ref_integrity_count,
            "repairable_violations_count": repairable_count,
            "unrepairable_violations_count": unrepairable_count,
            "is_invariant_clean": critical_invariant_count == 0,
            "is_consistent": total_violations == 0
        },
        "violations_returned": len(limited_violations),
        "violations": limited_violations
    }


@app.route("/api/consistency/audit", methods=["GET", "POST"])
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


@app.route("/api/consistency/repair", methods=["POST"])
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
    is_scoped_manager = caller_role != "Admin" and caller_facility != "all"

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

        if is_scoped_manager and loc_id != caller_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Facility scope mismatch: Manager at '{caller_facility}' cannot repair consistency for facility '{loc_id}'."
            }), 403

        inv = db.inventory.find_one({"sku": sku, "location_id": loc_id})
        if not inv:
            return jsonify({
                "error": "Not Found",
                "message": f"Inventory record for SKU '{sku}' at location '{loc_id}' was not found."
            }), 404

        if is_scoped_manager and inv.get("location_id") != caller_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Facility scope mismatch: Manager at '{caller_facility}' cannot repair consistency for facility '{inv.get('location_id')}'."
            }), 403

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
                logger.exception("Failed to record audit transaction during reconcile repair for %s at %s", sku, loc_id)
                return jsonify({"error": "Database Error", "message": "Failed to record audit transaction; changes were rolled back."}), 500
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

        # Derive authorized facility strictly from the stored request document (never optional client fields)
        source_loc = req_doc.get("from_location_id")
        if is_scoped_manager and source_loc != caller_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Facility scope mismatch: Manager at '{caller_facility}' cannot sync request '{req_id}' belonging to facility '{source_loc}'."
            }), 403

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

        # Derive authorized facility strictly from the stored reservation document (never optional client fields)
        res_wh_id = res_doc.get("warehouse_id")
        if is_scoped_manager and res_wh_id != caller_facility:
            return jsonify({
                "error": "Forbidden",
                "message": f"Facility scope mismatch: Manager at '{caller_facility}' cannot release reservation '{res_doc.get('reservation_id')}' belonging to facility '{res_wh_id}'."
            }), 403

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
                logger.exception("Failed to record audit transaction during reservation release repair for %s at %s", res_doc.get("reservation_id"), wh_id)
                return jsonify({"error": "Database Error", "message": "Failed to record audit transaction; changes were rolled back."}), 500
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


@app.errorhandler(pymongo.errors.PyMongoError)
def handle_mongo_error(error):
    return jsonify({
        "error": "Database Unavailable",
        "message": "Connection to MongoDB Atlas timed out or failed. Please check network connectivity and verify your current IP is whitelisted in MongoDB Atlas Network Access."
    }), 503


@app.errorhandler(404)
def not_found_error(error):
    return jsonify({
        "error": "Not Found",
        "message": "The requested API endpoint does not exist."
    }), 404


@app.errorhandler(500)
def internal_error(error):
    return jsonify({
        "error": "Internal Server Error",
        "message": "An internal server error occurred."
    }), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "False").lower() in ("true", "1", "yes")
    host = os.getenv("HOST", "127.0.0.1")

    print(f"\n==================================================")
    print(f" Team 9 Fashion Inventory Backend (Flask)")
    print(f" Serving on http://{host}:{port}")
    print(f" Health Endpoint: http://{host}:{port}/api/health")
    print(f" Dashboard Summary: http://{host}:{port}/api/dashboard/summary")
    print(f"==================================================\n")

    app.run(host=host, port=port, debug=debug)
