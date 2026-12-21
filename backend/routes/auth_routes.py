"""Authentication and user management routes (E4)."""

import datetime
import os
import secrets

from flask import Blueprint, g, jsonify, request

from auth import (
    change_user_password,
    create_user_account,
    generate_access_token,
    provision_initial_admin,
    require_auth,
    reset_user_password_by_admin,
    sanitize_user,
    verify_password,
)
from db import get_database

bp = Blueprint("auth_routes", __name__)

# =====================================================================
# E4 - STAGE 1: AUTHENTICATION & ACCESS CONTROL ENDPOINTS
# =====================================================================

@bp.route("/api/auth/login", methods=["POST"])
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
    password = str(data.get("password", "")).strip()

    if not username or not password:
        return jsonify({"error": "Validation Error", "message": "'username' and 'password' are required."}), 400

    user = db.users.find_one({"username": username})
    if not user:
        return jsonify({"error": "Unauthorized", "message": "Invalid username or password."}), 401

    if not verify_password(password, user.get("password_hash", "")):
        return jsonify({"error": "Unauthorized", "message": "Invalid username or password."}), 401

    if user.get("status") != "Active":
        return jsonify({"error": "Forbidden", "message": "User account is suspended or inactive."}), 403

    # Update last login timestamp
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    db.users.update_one({"_id": user["_id"]}, {"$set": {"last_login": now_iso}})

    token = generate_access_token(user)
    return jsonify({
        "success": True,
        "message": "Login successful.",
        "token": token,
        "user": sanitize_user(user)
    }), 200


@bp.route("/api/auth/me", methods=["GET"])
@require_auth()
def auth_me():
    """Return currently authenticated user profile and facility scope."""
    from flask import g
    return jsonify({
        "success": True,
        "user": g.current_user
    }), 200


@bp.route("/api/auth/users", methods=["GET"])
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


@bp.route("/api/auth/users", methods=["POST"])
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


@bp.route("/api/auth/users/<user_id>/status", methods=["PATCH"])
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


@bp.route("/api/auth/provision-admin", methods=["POST"])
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


@bp.route("/api/auth/change-password", methods=["POST"])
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


@bp.route("/api/auth/users/<user_id>/reset-password", methods=["POST"])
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
