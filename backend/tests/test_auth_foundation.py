import os
import sys
import unittest
import json
import jwt

# Ensure backend root is in Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Enforce isolated test database
os.environ["MONGODB_DB"] = "fashion_inventory_test"

from app import app, get_database
from auth import (
    get_jwt_secret,
    generate_access_token,
    decode_and_verify_token,
    verify_password,
    provision_initial_admin,
    VALID_ROLES,
    VALID_FACILITIES
)


class AuthFoundationTestCase(unittest.TestCase):
    """
    Test suite for E4 - Stage 1: Secure Authentication Foundation:
    - Initial Admin Provisioning (secure setup, prevents overwrite/conflict)
    - Password Hashing (PBKDF2-SHA256 verification and length enforcement)
    - Signed Expiring JWTs (cryptographic signature, claims, expiry, tampering)
    - Role-Based Access Control (@require_auth decorator derivation and enforcement)
    - User Lifecycle & Session Revocation (instant suspension, self-deactivation protection)
    - Strict Fixture Isolation (dedicated test accounts, clean teardown)
    """

    test_usernames = [
        "test_admin_e4",
        "test_store_mgr_e4",
        "test_wh_mgr_e4"
    ]

    @classmethod
    def clean_test_users(cls):
        """Unconditionally clean up all test user accounts created by this test suite."""
        if cls.db is not None:
            cls.db.users.delete_many({
                "$or": [
                    {"username": {"$in": cls.test_usernames}},
                    {"created_by": "Test E4 Runner"}
                ]
            })

    @classmethod
    def setUpClass(cls):
        cls.app = app
        cls.client = app.test_client()
        cls.db = get_database()
        if cls.db is None or cls.db.name != "fashion_inventory_test":
            raise RuntimeError(f"FATAL SAFETY ABORT: Connected to '{cls.db.name if cls.db else None}'. Expected 'fashion_inventory_test'.")
        if cls.db is None:
            raise RuntimeError("Database connection unavailable for running authentication tests.")

        # Stash any pre-existing admin accounts to allow testing initial bootstrap isolation
        cls.stashed_admins = list(cls.db.users.find({"role": "Admin", "username": {"$nin": cls.test_usernames}}))
        if cls.stashed_admins:
            cls.db.users.delete_many({"_id": {"$in": [a["_id"] for a in cls.stashed_admins]}})

        # Pre-clean any leftover test accounts
        cls.clean_test_users()

        # Shared test credentials
        cls.admin_user = "test_admin_e4"
        cls.admin_pass = "AdminAuthPass2026!"
        cls.admin_id = None
        cls.admin_token = None

        cls.mgr_user = "test_store_mgr_e4"
        cls.mgr_pass = "StoreMgrPass2026!"
        cls.mgr_id = None
        cls.mgr_token = None

    @classmethod
    def tearDownClass(cls):
        """Clean up all created test accounts and restore any stashed accounts so the database remains clean."""
        cls.clean_test_users()
        if hasattr(cls, "stashed_admins") and cls.stashed_admins:
            for admin_doc in cls.stashed_admins:
                if not cls.db.users.find_one({"_id": admin_doc["_id"]}):
                    cls.db.users.insert_one(admin_doc)

    def test_01_provision_initial_admin(self):
        """
        E4 Stage 2.1 Security Hardening:
        - Unauthenticated public HTTP POST to /api/auth/provision-admin is strictly rejected with 403 Forbidden.
        - Controlled provisioning function provision_initial_admin() (used by CLI) securely creates initial Admin.
        - Second provisioning attempt returns existing admin without overwriting credentials.
        """
        # Ensure clean state for initial provision test
        self.db.users.delete_many({"role": "Admin", "username": self.admin_user})

        payload = {
            "username": self.admin_user,
            "password": self.admin_pass,
            "full_name": "E4 Test Administrator",
            "email": "e4admin@atelier.ims"
        }

        # 1. Unauthenticated public request without setup token MUST be rejected with 403 Forbidden
        res_unauth = self.client.post("/api/auth/provision-admin", json=payload)
        self.assertEqual(res_unauth.status_code, 403, f"Expected 403 Forbidden for public bootstrap, got {res_unauth.status_code}")
        data_unauth = res_unauth.get_json()
        self.assertEqual(data_unauth.get("error"), "Forbidden")
        self.assertIn("Public initial admin provisioning via HTTP is strictly disabled", data_unauth.get("message", ""))

        # 2. Controlled administrative provisioning via direct CLI function succeeds
        admin_doc, raw_pass = provision_initial_admin(
            db=self.db,
            username=self.admin_user,
            password=self.admin_pass,
            full_name="E4 Test Administrator",
            email="e4admin@atelier.ims"
        )
        self.assertIsNotNone(admin_doc)
        self.assertEqual(admin_doc.get("username"), self.admin_user)
        self.assertEqual(admin_doc.get("role"), "Admin")
        self.assertEqual(admin_doc.get("facility_id"), "all")
        self.assertNotIn("password_hash", admin_doc)
        self.assertNotIn("_id", admin_doc)

        self.__class__.admin_id = admin_doc.get("user_id")

        # Verify password is encrypted with PBKDF2-SHA256 in MongoDB
        db_user = self.db.users.find_one({"username": self.admin_user})
        self.assertIsNotNone(db_user)
        self.assertTrue(db_user.get("password_hash", "").startswith("pbkdf2:sha256:"))
        self.assertTrue(verify_password(self.admin_pass, db_user.get("password_hash")))

        # 3. Second provisioning attempt safely returns existing admin without modifying credentials
        admin_dup, raw_dup = provision_initial_admin(
            db=self.db,
            username=self.admin_user,
            password="AttackerOverwritingPassword123!"
        )
        self.assertIsNotNone(admin_dup)
        self.assertIsNone(raw_dup)
        # Original password remains intact
        db_user_after = self.db.users.find_one({"username": self.admin_user})
        self.assertTrue(verify_password(self.admin_pass, db_user_after.get("password_hash")))

    def test_02_login_valid_credentials(self):
        """
        Verify login endpoint with valid credentials:
        - Returns signed expiring JWT access token.
        - Returns sanitized user profile.
        - Updates last_login timestamp in database.
        """
        res = self.client.post("/api/auth/login", json={
            "username": self.admin_user,
            "password": self.admin_pass
        })
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        self.assertIn("token", data)

        token = data.get("token")
        self.__class__.admin_token = token

        # Verify JWT claims structure
        secret = get_jwt_secret()
        payload = jwt.decode(token, secret, algorithms=["HS256"])
        self.assertEqual(payload.get("username"), self.admin_user)
        self.assertEqual(payload.get("role"), "Admin")
        self.assertEqual(payload.get("facility_id"), "all")
        self.assertIn("exp", payload)
        self.assertIn("iat", payload)
        self.assertIn("jti", payload)
        self.assertGreater(payload["exp"], payload["iat"])

        # Verify last_login updated in both DB and login JSON response
        db_user = self.db.users.find_one({"username": self.admin_user})
        self.assertIsNotNone(db_user.get("last_login"))
        self.assertEqual(data.get("user", {}).get("last_login"), db_user.get("last_login"))

    def test_03_login_invalid_credentials(self):
        """
        Verify login rejects invalid passwords, whitespace-altered passwords, nonexistent usernames, and malformed inputs.
        """
        # Wrong password
        res = self.client.post("/api/auth/login", json={
            "username": self.admin_user,
            "password": "WrongPassword123!"
        })
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.get_json().get("error"), "Unauthorized")

        # Password with extra surrounding whitespace must NOT match (no silent .strip())
        res_ws = self.client.post("/api/auth/login", json={
            "username": self.admin_user,
            "password": f" {self.admin_pass} "
        })
        self.assertEqual(res_ws.status_code, 401)
        self.assertEqual(res_ws.get_json().get("error"), "Unauthorized")

        # Nonexistent username
        res = self.client.post("/api/auth/login", json={
            "username": "non_existent_user_9999",
            "password": self.admin_pass
        })
        self.assertEqual(res.status_code, 401)

        # Missing password
        res = self.client.post("/api/auth/login", json={"username": self.admin_user})
        self.assertEqual(res.status_code, 400)

        # Empty body
        res = self.client.post("/api/auth/login", json={})
        self.assertEqual(res.status_code, 400)

    def test_04_token_tampering_and_expiry(self):
        """
        Verify token validation rejects tampered signatures, expired tokens, and missing headers.
        """
        # 1. Missing Authorization header
        res_no_auth = self.client.get("/api/auth/me")
        self.assertEqual(res_no_auth.status_code, 401)
        self.assertEqual(res_no_auth.get_json().get("error"), "Unauthorized")

        # 2. Tampered token signature
        tampered_token = self.admin_token[:-8] + "00000000"
        res_tampered = self.client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {tampered_token}"}
        )
        self.assertEqual(res_tampered.status_code, 401)
        self.assertIn("Invalid", res_tampered.get_json().get("message", ""))

        # 3. Expired token
        expired_token = generate_access_token(
            {"user_id": self.admin_id, "username": self.admin_user, "role": "Admin", "facility_id": "all"},
            expires_in_hours=-1
        )
        res_expired = self.client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {expired_token}"}
        )
        self.assertEqual(res_expired.status_code, 401)
        self.assertIn("expired", res_expired.get_json().get("message", "").lower())

    def test_05_auth_me_endpoint(self):
        """
        Verify GET /api/auth/me returns caller profile derived from token.
        """
        res = self.client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        user = data.get("user")
        self.assertEqual(user.get("username"), self.admin_user)
        self.assertEqual(user.get("role"), "Admin")
        self.assertNotIn("password_hash", user)

    def test_06_admin_user_management(self):
        """
        Verify Admin can create users and non-admin is forbidden:
        - Admin creates Store Manager user.
        - Admin lists users.
        - Store Manager cannot create users or list users (403 Forbidden).
        """
        # 1. Admin creates Store Manager
        mgr_payload = {
            "username": self.mgr_user,
            "password": self.mgr_pass,
            "role": "Store Manager",
            "facility_id": "ST01",
            "full_name": "Test Store Manager",
            "email": "storemgr@atelier.ims"
        }
        res_create = self.client.post(
            "/api/auth/users",
            json=mgr_payload,
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res_create.status_code, 201)
        mgr_data = res_create.get_json().get("user")
        self.assertEqual(mgr_data.get("username"), self.mgr_user)
        self.assertEqual(mgr_data.get("role"), "Store Manager")
        self.assertEqual(mgr_data.get("facility_id"), "ST01")
        self.__class__.mgr_id = mgr_data.get("user_id")

        # 2. Admin lists users
        res_list = self.client.get(
            "/api/auth/users",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res_list.status_code, 200)
        users = res_list.get_json().get("users", [])
        usernames = [u.get("username") for u in users]
        self.assertIn(self.admin_user, usernames)
        self.assertIn(self.mgr_user, usernames)

        # 3. Store Manager logs in
        res_mgr_login = self.client.post("/api/auth/login", json={
            "username": self.mgr_user,
            "password": self.mgr_pass
        })
        self.assertEqual(res_mgr_login.status_code, 200)
        self.__class__.mgr_token = res_mgr_login.get_json().get("token")

        # 4. Store Manager attempts Admin-only GET /api/auth/users -> 403 Forbidden
        res_mgr_forbidden_list = self.client.get(
            "/api/auth/users",
            headers={"Authorization": f"Bearer {self.mgr_token}"}
        )
        self.assertEqual(res_mgr_forbidden_list.status_code, 403)
        self.assertEqual(res_mgr_forbidden_list.get_json().get("error"), "Forbidden")

        # 5. Store Manager attempts Admin-only POST /api/auth/users -> 403 Forbidden
        res_mgr_forbidden_create = self.client.post(
            "/api/auth/users",
            json={"username": "unauthorized_user", "password": "Password123!", "role": "Store Staff"},
            headers={"Authorization": f"Bearer {self.mgr_token}"}
        )
        self.assertEqual(res_mgr_forbidden_create.status_code, 403)

    def test_07_user_status_deactivation(self):
        """
        Verify account suspension immediately revokes authorization:
        - Admin deactivates Store Manager account.
        - Store Manager cannot access /api/auth/me with existing token (403 Forbidden).
        - Store Manager cannot log in (403 Forbidden).
        - Admin cannot deactivate own account (403 Forbidden).
        """
        # 1. Admin deactivates Store Manager
        res_deact = self.client.patch(
            f"/api/auth/users/{self.mgr_id}/status",
            json={"status": "Suspended"},
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res_deact.status_code, 200)
        self.assertEqual(res_deact.get_json().get("user", {}).get("status"), "Suspended")

        # 2. Existing Store Manager token now fails with 403 Forbidden
        res_deact_me = self.client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {self.mgr_token}"}
        )
        self.assertEqual(res_deact_me.status_code, 403)
        self.assertIn("suspended", res_deact_me.get_json().get("message", "").lower())

        # 3. Store Manager login attempt fails with 403 Forbidden
        res_deact_login = self.client.post("/api/auth/login", json={
            "username": self.mgr_user,
            "password": self.mgr_pass
        })
        self.assertEqual(res_deact_login.status_code, 403)

        # 4. Admin cannot deactivate own account
        res_self_deact = self.client.patch(
            f"/api/auth/users/{self.admin_id}/status",
            json={"status": "Inactive"},
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res_self_deact.status_code, 403)
        self.assertIn("cannot deactivate their own", res_self_deact.get_json().get("message", "").lower())

    def test_08_password_and_payload_validation(self):
        """
        Verify user creation validates password length, role, and uniqueness:
        - Password < 8 characters rejected with 400.
        - Invalid role rejected with 400.
        - Duplicate username rejected with 400.
        """
        # Password too short
        res_short = self.client.post(
            "/api/auth/users",
            json={"username": "valid_user_short", "password": "123", "role": "Store Staff"},
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res_short.status_code, 400)
        self.assertIn("at least 8 characters", res_short.get_json().get("message", ""))

        # Invalid role
        res_bad_role = self.client.post(
            "/api/auth/users",
            json={"username": "valid_user_role", "password": "ValidPassword123!", "role": "SuperUser"},
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res_bad_role.status_code, 400)
        self.assertIn("Invalid role", res_bad_role.get_json().get("message", ""))

        # Duplicate username
        res_dup = self.client.post(
            "/api/auth/users",
            json={"username": self.admin_user, "password": "AnotherPassword123!", "role": "Admin"},
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res_dup.status_code, 400)
        self.assertIn("already registered", res_dup.get_json().get("message", ""))

    def test_09_cli_provisioning_safeguard(self):
        """
        Verify provision_initial_admin() returns existing admin without modifying credentials.
        """
        admin_doc, raw_pass = provision_initial_admin(self.db, username="another_admin")
        self.assertIsNotNone(admin_doc)
        self.assertIsNone(raw_pass)  # No new password generated because admin already exists

    def test_10_change_password_endpoint(self):
        """
        E4 Stage 3: Verify self-service password change (/api/auth/change-password):
        - Rejects missing current_password or new_password (400).
        - Rejects incorrect current_password (401).
        - Rejects new_password shorter than 8 characters (400).
        - Successfully updates password with PBKDF2-SHA256 and enables login with new credentials.
        """
        # 1. Unauthenticated request rejected with 401
        res_no_auth = self.client.post("/api/auth/change-password", json={
            "current_password": self.admin_pass,
            "new_password": "NewStrongPass2026!"
        })
        self.assertEqual(res_no_auth.status_code, 401)

        # 2. Missing current_password rejected with 400
        res_missing = self.client.post(
            "/api/auth/change-password",
            json={"new_password": "NewStrongPass2026!"},
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res_missing.status_code, 400)

        # 3. Wrong current_password rejected with 401
        res_wrong = self.client.post(
            "/api/auth/change-password",
            json={"current_password": "WrongPassword123!", "new_password": "NewStrongPass2026!"},
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res_wrong.status_code, 401)
        self.assertIn("Current password is incorrect", res_wrong.get_json().get("message", ""))

        # 4. Short new_password rejected with 400
        res_short = self.client.post(
            "/api/auth/change-password",
            json={"current_password": self.admin_pass, "new_password": "short"},
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res_short.status_code, 400)

        # 5. Valid password change succeeds
        new_pass = "BrandNewAdminPass2026!"
        res_ok = self.client.post(
            "/api/auth/change-password",
            json={"current_password": self.admin_pass, "new_password": new_pass},
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res_ok.status_code, 200)
        self.assertTrue(res_ok.get_json().get("success"))

        # Verify login succeeds with new password
        res_login_new = self.client.post("/api/auth/login", json={
            "username": self.admin_user,
            "password": new_pass
        })
        self.assertEqual(res_login_new.status_code, 200)

        # Revert password back so other tests remain unaffected
        self.client.post(
            "/api/auth/change-password",
            json={"current_password": new_pass, "new_password": self.admin_pass},
            headers={"Authorization": f"Bearer {res_login_new.get_json()['token']}"}
        )

    def test_11_admin_reset_password_endpoint(self):
        """
        E4 Stage 3: Verify administrative password reset (/api/auth/users/<id>/reset-password):
        - Non-admin caller is forbidden (403).
        - Admin can reset password with custom password or auto-generate secure temporary password.
        - User can log in with newly reset password.
        """
        # 1. Non-admin caller rejected with 403
        res_non_admin = self.client.post(
            f"/api/auth/users/{self.mgr_id}/reset-password",
            json={"new_password": "ResetStorePass2026!"},
            headers={"Authorization": f"Bearer {self.mgr_token}"}
        )
        self.assertEqual(res_non_admin.status_code, 403)

        # 2. Admin resets with auto-generated temporary password
        res_auto = self.client.post(
            f"/api/auth/users/{self.mgr_id}/reset-password",
            json={},
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res_auto.status_code, 200)
        data_auto = res_auto.get_json()
        self.assertTrue(data_auto.get("success"))
        temp_pass = data_auto.get("temporary_password")
        self.assertIsNotNone(temp_pass)
        self.assertGreaterEqual(len(temp_pass), 16)

        # 3. Manager logs in with generated temporary password
        # Ensure account is active first (in case deactivated in previous test)
        self.db.users.update_one({"user_id": self.mgr_id}, {"$set": {"status": "Active"}})
        res_login_temp = self.client.post("/api/auth/login", json={
            "username": self.mgr_user,
            "password": temp_pass
        })
        self.assertEqual(res_login_temp.status_code, 200)

    def test_12_setup_secret_token_provisioning(self):
        """
        E4 Stage 2.1: Verify setup secret token enforcement for initial admin provisioning:
        - If SETUP_SECRET_TOKEN is set in environment, matching X-Setup-Token header is required.
        - Invalid or missing X-Setup-Token returns 403 Forbidden.
        """
        os.environ["SETUP_SECRET_TOKEN"] = "SecretSetupToken987654321!"
        try:
            # 1. Missing header rejected with 403
            res_no_tok = self.client.post("/api/auth/provision-admin", json={
                "username": "probe_admin",
                "password": "ProbePassword123!"
            })
            self.assertEqual(res_no_tok.status_code, 403)

            # 2. Wrong header rejected with 403
            res_wrong_tok = self.client.post(
                "/api/auth/provision-admin",
                json={"username": "probe_admin", "password": "ProbePassword123!"},
                headers={"X-Setup-Token": "WrongSetupToken"}
            )
            self.assertEqual(res_wrong_tok.status_code, 403)
        finally:
            os.environ.pop("SETUP_SECRET_TOKEN", None)


if __name__ == "__main__":
    unittest.main()

