import os
import datetime
import secrets
import logging
from functools import wraps
from typing import Dict, Any, Optional, List, Tuple

import jwt
from flask import request, jsonify, g
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv

from db import get_database

_env_path = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(_env_path):
    load_dotenv(_env_path)
else:
    load_dotenv()

logger = logging.getLogger("fashion_inventory_auth")

JWT_ALGORITHM = "HS256"
VALID_ROLES = ["Admin", "Warehouse Manager", "Store Manager", "Store Staff"]
VALID_FACILITIES = ["all", "WH01", "ST01", "ST02", "ST03"]

# Fallback ephemeral secret key generated once per server instance if env is unset
_EPHEMERAL_SECRET: Optional[str] = None


def get_jwt_secret() -> str:
    """
    Retrieve cryptographically secure secret from environment.
    Falls back to a secure process-level ephemeral key if missing in development.
    """
    global _EPHEMERAL_SECRET
    secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if secret:
        return secret

    if _EPHEMERAL_SECRET is None:
        _EPHEMERAL_SECRET = secrets.token_hex(32)
        logger.warning(
            "JWT_SECRET_KEY not found in environment; generated a temporary process-level ephemeral key. "
            "Tokens will invalidate upon process restart. Set JWT_SECRET_KEY in .env for persistent sessions."
        )
    return _EPHEMERAL_SECRET


def get_jwt_expiration_hours() -> int:
    """Retrieve token expiration duration in hours from environment."""
    try:
        return int(os.getenv("JWT_EXPIRATION_HOURS", "24").strip())
    except (ValueError, TypeError):
        return 24


def hash_password(plain_password: str) -> str:
    """Securely hash password using PBKDF2 with SHA-256 and automatic salt."""
    if not plain_password or len(plain_password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    return generate_password_hash(plain_password, method="pbkdf2:sha256")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify plain password against hashed password."""
    if not plain_password or not hashed_password:
        return False
    return check_password_hash(hashed_password, plain_password)


def generate_access_token(user: Dict[str, Any], expires_in_hours: Optional[int] = None) -> str:
    """
    Generate signed, expiring JWT token with user identity, role, and facility scope.
    """
    secret = get_jwt_secret()
    duration = expires_in_hours if expires_in_hours is not None else get_jwt_expiration_hours()
    now = datetime.datetime.now(datetime.timezone.utc)
    exp = now + datetime.timedelta(hours=duration)

    payload = {
        "sub": str(user.get("user_id")),
        "username": str(user.get("username")),
        "role": str(user.get("role")),
        "facility_id": str(user.get("facility_id", "all")),
        "full_name": str(user.get("full_name", "")),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": secrets.token_hex(16)
    }

    return jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)


def decode_and_verify_token(token: str) -> Dict[str, Any]:
    """
    Decode and verify signed JWT token signature and expiration.
    Raises jwt.ExpiredSignatureError or jwt.InvalidTokenError on failure.
    """
    secret = get_jwt_secret()
    return jwt.decode(token, secret, algorithms=[JWT_ALGORITHM])


def sanitize_user(user_doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Remove sensitive authentication credentials from user document."""
    if not user_doc:
        return None
    cleaned = dict(user_doc)
    cleaned.pop("_id", None)
    cleaned.pop("password_hash", None)
    return cleaned


def extract_bearer_token(auth_header: Optional[str]) -> Optional[str]:
    """Safely extract Bearer token from Authorization HTTP header."""
    if not auth_header:
        return None
    parts = auth_header.strip().split()
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def require_auth(allowed_roles: Optional[List[str]] = None, require_facility_match: bool = False):
    """
    Strict server-side authentication decorator for Flask routes.
    Derives caller identity, role, and facility scope exclusively from verified JWT token.
    Never trusts client-supplied headers or body fields.
    """
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            auth_header = request.headers.get("Authorization")
            token = extract_bearer_token(auth_header)

            if not token:
                return jsonify({
                    "error": "Unauthorized",
                    "message": "Authentication required. Provide a valid Bearer token in the Authorization header."
                }), 401

            try:
                payload = decode_and_verify_token(token)
            except jwt.ExpiredSignatureError:
                return jsonify({
                    "error": "Unauthorized",
                    "message": "Authentication token has expired. Please log in again."
                }), 401
            except jwt.InvalidTokenError as err:
                logger.warning("Rejected invalid JWT token (%s)", type(err).__name__)
                return jsonify({
                    "error": "Unauthorized",
                    "message": "Invalid authentication token. Please log in again."
                }), 401

            # Fetch active user from database to ensure account is valid and active
            db = get_database()
            if db is None:
                return jsonify({"error": "Database unavailable"}), 503

            user = db.users.find_one({"user_id": payload.get("sub")})
            if not user:
                return jsonify({
                    "error": "Unauthorized",
                    "message": "User session account was not found or has been revoked."
                }), 401

            if user.get("status") != "Active":
                return jsonify({
                    "error": "Forbidden",
                    "message": "User account is suspended or inactive."
                }), 403

            # Verify role permissions
            caller_role = user.get("role")
            if allowed_roles and caller_role not in allowed_roles:
                return jsonify({
                    "error": "Forbidden",
                    "message": f"Access denied: Role '{caller_role}' is not authorized. Allowed roles: {', '.join(allowed_roles)}."
                }), 403

            # Facility scope enforcement (if requested)
            user_facility = user.get("facility_id", "all")
            if require_facility_match and user_facility != "all" and caller_role != "Admin":
                # Check facility in route kwargs or query/payload
                req_facility = (
                    kwargs.get("location_id") or
                    request.args.get("location_id") or
                    (request.is_json and request.get_json(silent=True) or {}).get("location_id") or
                    (request.is_json and request.get_json(silent=True) or {}).get("from_location_id")
                )
                if req_facility and req_facility != user_facility:
                    return jsonify({
                        "error": "Forbidden",
                        "message": f"Facility scope mismatch: Account is restricted to facility '{user_facility}', cannot access '{req_facility}'."
                    }), 403

            # Attach verified user to Flask request context
            g.current_user = sanitize_user(user)
            return fn(*args, **kwargs)

        return wrapper
    return decorator


def generate_next_user_id(db) -> str:
    """Generate sequential USR0001 identifier."""
    latest = db.users.find_one(
        {"user_id": {"$regex": r"^USR\d{4,}$"}},
        sort=[("user_id", -1)]
    )
    if not latest or "user_id" not in latest:
        return "USR0001"
    try:
        num = int(str(latest["user_id"])[3:]) + 1
        return f"USR{num:04d}"
    except ValueError:
        return "USR0001"


def create_user_account(
    db,
    username: str,
    plain_password: str,
    role: str,
    full_name: str = "",
    email: str = "",
    facility_id: str = "all",
    created_by: str = "System"
) -> Dict[str, Any]:
    """
    Create a new user account with hashed credentials and role enforcement.
    """
    username = str(username).strip().lower()
    if not username or len(username) < 3:
        raise ValueError("Username must be at least 3 characters.")

    if role not in VALID_ROLES:
        raise ValueError(f"Invalid role '{role}'. Allowed roles: {', '.join(VALID_ROLES)}.")

    if facility_id not in VALID_FACILITIES:
        raise ValueError(f"Invalid facility ID '{facility_id}'. Allowed facilities: {', '.join(VALID_FACILITIES)}.")

    # Check for duplicate username
    if db.users.find_one({"username": username}):
        raise ValueError(f"Username '{username}' is already registered.")

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    user_id = generate_next_user_id(db)
    pwd_hash = hash_password(plain_password)

    user_doc = {
        "user_id": user_id,
        "username": username,
        "email": email.strip() or f"{username}@atelier.ims",
        "full_name": full_name.strip() or username.title(),
        "role": role,
        "facility_id": facility_id,
        "password_hash": pwd_hash,
        "status": "Active",
        "created_by": created_by,
        "created_at": now_iso,
        "last_login": None
    }

    db.users.insert_one(user_doc)
    return sanitize_user(user_doc)


def provision_initial_admin(
    db,
    username: str = "admin",
    password: Optional[str] = None,
    full_name: str = "Team 9 System Administrator",
    email: str = "admin@atelier.ims"
) -> Tuple[Dict[str, Any], Optional[str]]:
    """
    Secure initial Admin provisioning:
    - If any Admin already exists, returns (existing_admin, None) without overwriting credentials.
    - If no Admin exists, securely creates one. If password is not provided, generates a high-entropy 16-char password.
    """
    existing_admin = db.users.find_one({"role": "Admin", "status": "Active"})
    if existing_admin:
        return sanitize_user(existing_admin), None

    raw_password = password if password else secrets.token_urlsafe(16)
    created_admin = create_user_account(
        db=db,
        username=username,
        plain_password=raw_password,
        role="Admin",
        full_name=full_name,
        email=email,
        facility_id="all",
        created_by="Initial Setup"
    )

    return created_admin, raw_password


def ensure_auth_indexes(db):
    """Ensure unique index on username and user_id in users collection."""
    try:
        db.users.create_index("username", unique=True)
        db.users.create_index("user_id", unique=True)
    except Exception as e:
        logger.warning("Could not create user indexes: %s", e)


def change_user_password(
    db,
    user_id: str,
    current_password: str,
    new_password: str
) -> Dict[str, Any]:
    """
    Self-service password change:
    - Verifies current password matches hash
    - Enforces new password >= 8 characters
    - Updates hash and updated_at timestamp
    """
    user = db.users.find_one({"user_id": user_id})
    if not user:
        raise ValueError("User account not found.")

    if not verify_password(current_password, user.get("password_hash", "")):
        raise PermissionError("Current password is incorrect.")

    if not new_password or len(new_password) < 8:
        raise ValueError("New password must be at least 8 characters long.")

    if current_password == new_password:
        raise ValueError("New password cannot be identical to current password.")

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    new_hash = hash_password(new_password)

    db.users.update_one(
        {"user_id": user_id},
        {"$set": {"password_hash": new_hash, "updated_at": now_iso}}
    )

    updated_user = db.users.find_one({"user_id": user_id})
    return sanitize_user(updated_user)


def reset_user_password_by_admin(
    db,
    user_id: str,
    new_password: Optional[str] = None,
    reset_by: str = "Admin"
) -> Tuple[Dict[str, Any], Optional[str]]:
    """
    Administrator password reset:
    - Allows setting a custom password (>= 8 chars) or generates a secure random 16-char temporary password.
    - Updates hash, updated_at timestamp, and auditing actor.
    """
    user = db.users.find_one({"user_id": user_id})
    if not user:
        raise ValueError(f"User account '{user_id}' not found.")

    raw_password = new_password.strip() if new_password and new_password.strip() else secrets.token_urlsafe(16)
    if len(raw_password) < 8:
        raise ValueError("New password must be at least 8 characters long.")

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    new_hash = hash_password(raw_password)

    db.users.update_one(
        {"user_id": user_id},
        {"$set": {"password_hash": new_hash, "updated_at": now_iso, "updated_by": reset_by}}
    )

    updated_user = db.users.find_one({"user_id": user_id})
    # If password was generated, return it so admin can securely give it to the user
    return sanitize_user(updated_user), (raw_password if (not new_password or not new_password.strip()) else None)

