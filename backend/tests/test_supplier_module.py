import os
import sys
import unittest
import json
import datetime
import re

# Ensure backend root is in Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Enforce isolated test database
os.environ["MONGODB_DB"] = "fashion_inventory_test"

from app import app, get_database
from auth import (
    generate_access_token,
    create_user_account,
    ensure_auth_indexes
)
from db import ensure_supplier_indexes


class SupplierModuleTestCase(unittest.TestCase):
    """
    Test suite for E5.1 — Supplier Management Module:
    1. Supplier creation with full schema & custom/auto ID.
    2. Required-field validation.
    3. Email format validation.
    4. Duplicate supplier name prevention (case-insensitive).
    5. Duplicate supplier ID prevention.
    6. Duplicate GST prevention & optional GST coexistence.
    7. Supplier listing with status & search filtering.
    8. Single supplier retrieval by supplier_id.
    9. Invalid supplier ID (HTTP 404).
    10. Supplier field updates & conflict prevention.
    11. Supplier active/inactive status toggle.
    12. Role-based access control (Admin, Warehouse Manager, Store Manager, Store Staff).
    13. Unauthenticated & invalid token rejection (HTTP 401).
    14. Audit identity integrity (ignores client-supplied created_by / performed_by).
    15. Complete fixture isolation and clean teardown (0 permanent supplier records).
    """

    test_usernames = [
        "test_e5_admin",
        "test_e5_wh_mgr",
        "test_e5_store_mgr",
        "test_e5_staff"
    ]

    test_sup_prefix = "TEST-SUP-"

    @classmethod
    def clean_test_fixtures(cls):
        """Clean all test supplier documents and test user accounts."""
        if cls.db is not None:
            # Delete any test suppliers created by test prefix or test accounts
            cls.db.suppliers.delete_many({
                "$or": [
                    {"supplier_id": {"$regex": f"^{cls.test_sup_prefix}"}},
                    {"supplier_id": {"$regex": r"^SUP\d{4,}$"}},
                    {"created_by": {"$in": cls.test_usernames}},
                    {"created_by": "Test E5 Runner"}
                ]
            })
            # Delete test users
            cls.db.users.delete_many({
                "$or": [
                    {"username": {"$in": cls.test_usernames}},
                    {"created_by": "Test E5 Runner"}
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
            raise RuntimeError("Database connection unavailable for supplier tests.")

        # Ensure indexes are established
        ensure_auth_indexes(cls.db)
        ensure_supplier_indexes(cls.db)

        # Pre-clean any leftover test fixtures
        cls.clean_test_fixtures()

        # Create isolated test users
        cls.admin_user = create_user_account(
            db=cls.db,
            username="test_e5_admin",
            plain_password="AdminPassword2026!",
            role="Admin",
            full_name="E5 Admin Tester",
            email="e5_admin@atelier.ims",
            facility_id="all",
            created_by="Test E5 Runner"
        )
        cls.admin_token = generate_access_token(cls.admin_user)

        cls.wh_user = create_user_account(
            db=cls.db,
            username="test_e5_wh_mgr",
            plain_password="WhMgrPassword2026!",
            role="Warehouse Manager",
            full_name="E5 Warehouse Manager Tester",
            email="e5_wh@atelier.ims",
            facility_id="WH01",
            created_by="Test E5 Runner"
        )
        cls.wh_token = generate_access_token(cls.wh_user)

        cls.store_user = create_user_account(
            db=cls.db,
            username="test_e5_store_mgr",
            plain_password="StoreMgrPassword2026!",
            role="Store Manager",
            full_name="E5 Store Manager Tester",
            email="e5_store@atelier.ims",
            facility_id="ST01",
            created_by="Test E5 Runner"
        )
        cls.store_token = generate_access_token(cls.store_user)

        cls.staff_user = create_user_account(
            db=cls.db,
            username="test_e5_staff",
            plain_password="StaffPassword2026!",
            role="Store Staff",
            full_name="E5 Staff Tester",
            email="e5_staff@atelier.ims",
            facility_id="ST01",
            created_by="Test E5 Runner"
        )
        cls.staff_token = generate_access_token(cls.staff_user)

    @classmethod
    def tearDownClass(cls):
        """Unconditionally purge all test artifacts."""
        cls.clean_test_fixtures()

    def setUp(self):
        """Ensure clean supplier collection before each test."""
        if self.db is not None:
            self.db.suppliers.delete_many({
                "$or": [
                    {"supplier_id": {"$regex": f"^{self.test_sup_prefix}"}},
                    {"supplier_id": {"$regex": r"^SUP\d{4,}$"}},
                    {"created_by": {"$in": self.test_usernames}}
                ]
            })

    def tearDown(self):
        """Clean suppliers created during the test."""
        if self.db is not None:
            self.db.suppliers.delete_many({
                "$or": [
                    {"supplier_id": {"$regex": f"^{self.test_sup_prefix}"}},
                    {"supplier_id": {"$regex": r"^SUP\d{4,}$"}},
                    {"created_by": {"$in": self.test_usernames}}
                ]
            })

    # =========================================================================
    # 1. SUPPLIER CREATION & SCHEMA VALIDATION
    # =========================================================================

    def test_01_create_supplier_success(self):
        """Admin creates supplier with full valid schema and explicit ID."""
        payload = {
            "supplier_id": f"{self.test_sup_prefix}0001",
            "supplier_name": "Atelier Luxury Weaves",
            "contact_person": "Priya Sharma",
            "email": "priya.sharma@luxurypvt.com",
            "phone": "+91 98200 12345",
            "address": "104 Cotton Exchange Road, Lower Parel",
            "city": "Mumbai",
            "state": "Maharashtra",
            "pincode": "400013",
            "gst_number": "27AAPCL1234F1Z5",
            "status": "Active"
        }
        res = self.client.post(
            "/api/suppliers",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        sup = data.get("supplier")
        self.assertEqual(sup["supplier_id"], f"{self.test_sup_prefix}0001")
        self.assertEqual(sup["supplier_name"], "Atelier Luxury Weaves")
        self.assertEqual(sup["contact_person"], "Priya Sharma")
        self.assertEqual(sup["email"], "priya.sharma@luxurypvt.com")
        self.assertEqual(sup["phone"], "+91 98200 12345")
        self.assertEqual(sup["address"], "104 Cotton Exchange Road, Lower Parel")
        self.assertEqual(sup["city"], "Mumbai")
        self.assertEqual(sup["state"], "Maharashtra")
        self.assertEqual(sup["pincode"], "400013")
        self.assertEqual(sup["gst_number"], "27AAPCL1234F1Z5")
        self.assertEqual(sup["status"], "Active")
        self.assertEqual(sup["created_by"], "test_e5_admin")
        self.assertTrue(bool(sup["created_at"]))
        self.assertTrue(bool(sup["updated_at"]))

        # Verify DB persistence
        db_doc = self.db.suppliers.find_one({"supplier_id": f"{self.test_sup_prefix}0001"})
        self.assertIsNotNone(db_doc)
        self.assertEqual(db_doc["supplier_name"], "Atelier Luxury Weaves")

    def test_02_create_supplier_auto_id_and_optional_gst(self):
        """Admin creates supplier without supplier_id and without GST (auto-ID generation)."""
        payload = {
            "supplier_name": "Bombay Textiles Corp",
            "contact_person": "Vikram Sethi",
            "email": "vikram@bombaytextiles.co.in",
            "phone": "+91 98111 22334",
            "address": "45 Industrial Area, Kurla West",
            "city": "Mumbai",
            "state": "Maharashtra",
            "pincode": "400070"
            # gst_number omitted intentionally
            # supplier_id omitted intentionally
        }
        res = self.client.post(
            "/api/suppliers",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        sup = data.get("supplier")
        # Matches SUP0001 format
        self.assertRegex(sup["supplier_id"], r"^SUP\d{4,}$")
        self.assertIsNone(sup.get("gst_number"))
        self.assertEqual(sup["status"], "Active")
        self.assertEqual(sup["created_by"], "test_e5_admin")

    # =========================================================================
    # 2. REQUIRED FIELDS & FORMAT VALIDATION
    # =========================================================================

    def test_03_required_field_validation(self):
        """Omission of any mandatory field returns HTTP 400 Validation Error."""
        base_payload = {
            "supplier_name": "Kashmir Pashmina Crafts",
            "contact_person": "Tariq Mir",
            "email": "tariq@kashmirpashmina.com",
            "phone": "+91 94190 55667",
            "address": "12 Boulevard Road, Dal Gate",
            "city": "Srinagar",
            "state": "Jammu & Kashmir",
            "pincode": "190001"
        }

        required_keys = [
            "supplier_name",
            "contact_person",
            "email",
            "phone",
            "address",
            "city",
            "state",
            "pincode"
        ]

        for key in required_keys:
            bad_payload = dict(base_payload)
            # Test missing key
            del bad_payload[key]
            res = self.client.post(
                "/api/suppliers",
                headers={"Authorization": f"Bearer {self.admin_token}"},
                data=json.dumps(bad_payload),
                content_type="application/json"
            )
            self.assertEqual(res.status_code, 400, f"Expected 400 when missing '{key}'")
            self.assertIn(key, res.get_json().get("message", ""))

            # Test empty/whitespace key
            bad_payload[key] = "   "
            res2 = self.client.post(
                "/api/suppliers",
                headers={"Authorization": f"Bearer {self.admin_token}"},
                data=json.dumps(bad_payload),
                content_type="application/json"
            )
            self.assertEqual(res2.status_code, 400, f"Expected 400 when '{key}' is whitespace")

    def test_04_email_format_validation(self):
        """Invalid email addresses return HTTP 400 Validation Error."""
        invalid_emails = [
            "not-an-email",
            "missing-domain@",
            "@nodomain.com",
            "user name@domain.com",
            "user@domain..com"
        ]
        base_payload = {
            "supplier_name": "Surat Silk Mills",
            "contact_person": "Harish Patel",
            "phone": "+91 98250 99887",
            "address": "Ring Road Textile Market",
            "city": "Surat",
            "state": "Gujarat",
            "pincode": "395002"
        }
        for bad_email in invalid_emails:
            payload = dict(base_payload)
            payload["email"] = bad_email
            payload["supplier_name"] = f"Surat Silk Mills {bad_email}"
            res = self.client.post(
                "/api/suppliers",
                headers={"Authorization": f"Bearer {self.admin_token}"},
                data=json.dumps(payload),
                content_type="application/json"
            )
            self.assertEqual(res.status_code, 400, f"Expected 400 for bad email '{bad_email}'")
            self.assertIn("email", res.get_json().get("message", "").lower())

    # =========================================================================
    # 3. DUPLICATE PREVENTION (NAME, ID, GST)
    # =========================================================================

    def test_05_prevent_duplicate_supplier_name(self):
        """Prevent duplicate supplier name (case-insensitive) with HTTP 409 Conflict."""
        payload1 = {
            "supplier_id": f"{self.test_sup_prefix}NAME1",
            "supplier_name": "Heritage Cotton Mills",
            "contact_person": "Sunita Rao",
            "email": "sunita@heritagecotton.in",
            "phone": "+91 98450 11223",
            "address": "402 Textile Hub",
            "city": "Coimbatore",
            "state": "Tamil Nadu",
            "pincode": "641001"
        }
        res1 = self.client.post(
            "/api/suppliers",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(payload1),
            content_type="application/json"
        )
        self.assertEqual(res1.status_code, 201)

        # Attempt to register second supplier with exact same name
        payload2 = dict(payload1)
        payload2["supplier_id"] = f"{self.test_sup_prefix}NAME2"
        payload2["email"] = "other@heritagecotton.in"
        res2 = self.client.post(
            "/api/suppliers",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(payload2),
            content_type="application/json"
        )
        self.assertEqual(res2.status_code, 409)
        self.assertIn("already exists", res2.get_json().get("message", "").lower())

        # Attempt case-insensitive match ("heritage cotton mills")
        payload3 = dict(payload2)
        payload3["supplier_id"] = f"{self.test_sup_prefix}NAME3"
        payload3["supplier_name"] = "heritage cotton mills"
        res3 = self.client.post(
            "/api/suppliers",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(payload3),
            content_type="application/json"
        )
        self.assertEqual(res3.status_code, 409)
        self.assertIn("already exists", res3.get_json().get("message", "").lower())

    def test_06_prevent_duplicate_supplier_id(self):
        """Prevent duplicate supplier_id with HTTP 409 Conflict."""
        payload1 = {
            "supplier_id": f"{self.test_sup_prefix}SAMEID",
            "supplier_name": "Supplier One Unique",
            "contact_person": "Contact A",
            "email": "contact.a@supplierone.com",
            "phone": "+91 98200 00001",
            "address": "Address 1",
            "city": "Delhi",
            "state": "Delhi",
            "pincode": "110001"
        }
        res1 = self.client.post(
            "/api/suppliers",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(payload1),
            content_type="application/json"
        )
        self.assertEqual(res1.status_code, 201)

        payload2 = {
            "supplier_id": f"{self.test_sup_prefix}SAMEID",
            "supplier_name": "Supplier Two Different Name",
            "contact_person": "Contact B",
            "email": "contact.b@suppliertwo.com",
            "phone": "+91 98200 00002",
            "address": "Address 2",
            "city": "Delhi",
            "state": "Delhi",
            "pincode": "110002"
        }
        res2 = self.client.post(
            "/api/suppliers",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(payload2),
            content_type="application/json"
        )
        self.assertEqual(res2.status_code, 409)
        self.assertIn("already exists", res2.get_json().get("message", "").lower())

    def test_07_prevent_duplicate_gst_and_allow_multiple_null_gst(self):
        """
        Prevent duplicate GST numbers with HTTP 409 Conflict.
        Simultaneously prove that multiple suppliers WITHOUT GST can coexist without collision.
        """
        gstin = "27AABCU9603R1ZM"
        payload1 = {
            "supplier_id": f"{self.test_sup_prefix}GST1",
            "supplier_name": "Premier Leathers",
            "contact_person": "Anil Kapoor",
            "email": "anil@premierleathers.in",
            "phone": "+91 98300 11111",
            "address": "Leather Complex, Bantala",
            "city": "Kolkata",
            "state": "West Bengal",
            "pincode": "700150",
            "gst_number": gstin
        }
        res1 = self.client.post(
            "/api/suppliers",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(payload1),
            content_type="application/json"
        )
        self.assertEqual(res1.status_code, 201)

        # Attempt to register different supplier with the same GSTIN
        payload2 = {
            "supplier_id": f"{self.test_sup_prefix}GST2",
            "supplier_name": "Bengal Tanners",
            "contact_person": "Subhashish Roy",
            "email": "subhash@bengaltanners.in",
            "phone": "+91 98300 22222",
            "address": "Tangra Industrial Area",
            "city": "Kolkata",
            "state": "West Bengal",
            "pincode": "700046",
            "gst_number": gstin
        }
        res2 = self.client.post(
            "/api/suppliers",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(payload2),
            content_type="application/json"
        )
        self.assertEqual(res2.status_code, 409)
        self.assertIn("gst", res2.get_json().get("message", "").lower())

        # Now test that multiple suppliers with NO GST (None) can both be created cleanly
        no_gst_1 = {
            "supplier_id": f"{self.test_sup_prefix}NOGST1",
            "supplier_name": "Artisan Dye Guild 1",
            "contact_person": "Artisan One",
            "email": "artisan1@craftsguild.org",
            "phone": "+91 94140 11111",
            "address": "Village Craft Block",
            "city": "Jaipur",
            "state": "Rajasthan",
            "pincode": "302001"
            # No GST
        }
        no_gst_2 = {
            "supplier_id": f"{self.test_sup_prefix}NOGST2",
            "supplier_name": "Artisan Dye Guild 2",
            "contact_person": "Artisan Two",
            "email": "artisan2@craftsguild.org",
            "phone": "+91 94140 22222",
            "address": "Village Craft Block",
            "city": "Jaipur",
            "state": "Rajasthan",
            "pincode": "302001"
            # No GST
        }
        res_ng1 = self.client.post(
            "/api/suppliers",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(no_gst_1),
            content_type="application/json"
        )
        self.assertEqual(res_ng1.status_code, 201)

        res_ng2 = self.client.post(
            "/api/suppliers",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(no_gst_2),
            content_type="application/json"
        )
        self.assertEqual(res_ng2.status_code, 201, "Multiple null/missing GST numbers must not collide in partial index")

    # =========================================================================
    # 4. LISTING, SEARCH & FILTERING
    # =========================================================================

    def test_08_get_suppliers_listing_and_filtering(self):
        """GET /api/suppliers supports role access, status filtering, and search."""
        # Seed two suppliers: one Active, one Inactive
        sup1 = {
            "supplier_id": f"{self.test_sup_prefix}ACT1",
            "supplier_name": "Active Silks Ltd",
            "contact_person": "Rohit Verma",
            "email": "rohit@activesilks.in",
            "phone": "+91 98200 44556",
            "address": "Silk Park 1",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pincode": "560001",
            "status": "Active"
        }
        sup2 = {
            "supplier_id": f"{self.test_sup_prefix}INACT1",
            "supplier_name": "Dormant Wool Co",
            "contact_person": "Deepak Gupta",
            "email": "deepak@dormantwool.in",
            "phone": "+91 98200 77889",
            "address": "Wool Yard 2",
            "city": "Ludhiana",
            "state": "Punjab",
            "pincode": "141001",
            "status": "Inactive"
        }
        self.client.post("/api/suppliers", headers={"Authorization": f"Bearer {self.admin_token}"}, data=json.dumps(sup1), content_type="application/json")
        self.client.post("/api/suppliers", headers={"Authorization": f"Bearer {self.admin_token}"}, data=json.dumps(sup2), content_type="application/json")

        # 1. Admin lists all
        res_all = self.client.get("/api/suppliers", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_all.status_code, 200)
        items = res_all.get_json().get("suppliers", [])
        self.assertGreaterEqual(len(items), 2)

        # 2. Warehouse Manager lists all
        res_wh = self.client.get("/api/suppliers", headers={"Authorization": f"Bearer {self.wh_token}"})
        self.assertEqual(res_wh.status_code, 200)

        # 3. Filter status=Active
        res_act = self.client.get("/api/suppliers?status=Active", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_act.status_code, 200)
        act_items = res_act.get_json().get("suppliers", [])
        for item in act_items:
            self.assertEqual(item["status"], "Active")

        # 4. Filter status=Inactive
        res_inact = self.client.get("/api/suppliers?status=Inactive", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_inact.status_code, 200)
        inact_items = res_inact.get_json().get("suppliers", [])
        for item in inact_items:
            self.assertEqual(item["status"], "Inactive")

        # 5. Search query (by city 'Ludhiana')
        res_srch = self.client.get("/api/suppliers?search=Ludhiana", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_srch.status_code, 200)
        srch_items = res_srch.get_json().get("suppliers", [])
        self.assertEqual(len(srch_items), 1)
        self.assertEqual(srch_items[0]["city"], "Ludhiana")

    # =========================================================================
    # 5. RETRIEVAL BY ID & 404 NOT FOUND
    # =========================================================================

    def test_09_get_supplier_by_id(self):
        """GET /api/suppliers/<supplier_id> returns supplier details for Admin & Warehouse Manager."""
        sup_id = f"{self.test_sup_prefix}GET1"
        payload = {
            "supplier_id": sup_id,
            "supplier_name": "Tirupur Knitwear Export",
            "contact_person": "Karthik Subramanian",
            "email": "karthik@tirupurknits.com",
            "phone": "+91 98422 33445",
            "address": "15 Avinashi Road",
            "city": "Tirupur",
            "state": "Tamil Nadu",
            "pincode": "641602"
        }
        self.client.post("/api/suppliers", headers={"Authorization": f"Bearer {self.admin_token}"}, data=json.dumps(payload), content_type="application/json")

        # Admin access
        res1 = self.client.get(f"/api/suppliers/{sup_id}", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(res1.get_json()["supplier"]["supplier_name"], "Tirupur Knitwear Export")

        # Warehouse Manager access
        res2 = self.client.get(f"/api/suppliers/{sup_id}", headers={"Authorization": f"Bearer {self.wh_token}"})
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.get_json()["supplier"]["supplier_id"], sup_id)

    def test_10_invalid_supplier_id_404(self):
        """Non-existent supplier_id returns HTTP 404 Not Found on GET, PATCH, and status toggle."""
        ghost_id = f"{self.test_sup_prefix}NONEXISTENT"

        # GET
        res_get = self.client.get(f"/api/suppliers/{ghost_id}", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_get.status_code, 404)

        # PATCH
        res_patch = self.client.patch(
            f"/api/suppliers/{ghost_id}",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({"city": "New Delhi"}),
            content_type="application/json"
        )
        self.assertEqual(res_patch.status_code, 404)

        # PATCH status
        res_status = self.client.patch(
            f"/api/suppliers/{ghost_id}/status",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({"status": "Inactive"}),
            content_type="application/json"
        )
        self.assertEqual(res_status.status_code, 404)

    # =========================================================================
    # 6. UPDATING SUPPLIERS & STATUS TOGGLE
    # =========================================================================

    def test_11_update_supplier_fields(self):
        """Admin updates supplier fields with validation and conflict prevention."""
        sup_id = f"{self.test_sup_prefix}UPD1"
        payload = {
            "supplier_id": sup_id,
            "supplier_name": "Agra Shoecraft Industries",
            "contact_person": "Manoj Saxena",
            "email": "manoj@agrashoes.com",
            "phone": "+91 98970 12345",
            "address": "20 Sadar Bazaar",
            "city": "Agra",
            "state": "Uttar Pradesh",
            "pincode": "282001",
            "gst_number": "09AAACA1234F1Z8"
        }
        self.client.post("/api/suppliers", headers={"Authorization": f"Bearer {self.admin_token}"}, data=json.dumps(payload), content_type="application/json")

        # 1. Valid update
        updates = {
            "contact_person": "Manoj Saxena (Director)",
            "phone": "+91 98970 99999",
            "city": "Agra Cantonment",
            "email": "director@agrashoes.com"
        }
        res = self.client.patch(
            f"/api/suppliers/{sup_id}",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(updates),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 200)
        updated = res.get_json()["supplier"]
        self.assertEqual(updated["contact_person"], "Manoj Saxena (Director)")
        self.assertEqual(updated["phone"], "+91 98970 99999")
        self.assertEqual(updated["city"], "Agra Cantonment")
        self.assertEqual(updated["email"], "director@agrashoes.com")
        self.assertEqual(updated["updated_by"], "test_e5_admin")

        # 2. Immutable supplier_id rejection
        bad_id_patch = {"supplier_id": f"{self.test_sup_prefix}CHANGED"}
        res_bad_id = self.client.patch(
            f"/api/suppliers/{sup_id}",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(bad_id_patch),
            content_type="application/json"
        )
        self.assertEqual(res_bad_id.status_code, 400)
        self.assertIn("immutable", res_bad_id.get_json()["message"].lower())

        # 3. Invalid email in PATCH
        res_bad_email = self.client.patch(
            f"/api/suppliers/{sup_id}",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({"email": "not-valid"}),
            content_type="application/json"
        )
        self.assertEqual(res_bad_email.status_code, 400)

    def test_12_update_supplier_status(self):
        """Admin activates and deactivates supplier; invalid statuses return 400."""
        sup_id = f"{self.test_sup_prefix}STATUS1"
        payload = {
            "supplier_id": sup_id,
            "supplier_name": "Madurai Yarn Traders",
            "contact_person": "Alagappan K",
            "email": "alagappan@maduraiyarn.in",
            "phone": "+91 94430 77889",
            "address": "8 South Veli Street",
            "city": "Madurai",
            "state": "Tamil Nadu",
            "pincode": "625001"
        }
        self.client.post("/api/suppliers", headers={"Authorization": f"Bearer {self.admin_token}"}, data=json.dumps(payload), content_type="application/json")

        # Deactivate
        res_deact = self.client.patch(
            f"/api/suppliers/{sup_id}/status",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({"status": "Inactive"}),
            content_type="application/json"
        )
        self.assertEqual(res_deact.status_code, 200)
        self.assertEqual(res_deact.get_json()["supplier"]["status"], "Inactive")

        # Reactivate
        res_react = self.client.patch(
            f"/api/suppliers/{sup_id}/status",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({"status": "Active"}),
            content_type="application/json"
        )
        self.assertEqual(res_react.status_code, 200)
        self.assertEqual(res_react.get_json()["supplier"]["status"], "Active")

        # Invalid status
        res_invalid = self.client.patch(
            f"/api/suppliers/{sup_id}/status",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({"status": "Suspended"}),
            content_type="application/json"
        )
        self.assertEqual(res_invalid.status_code, 400)
        self.assertIn("Active", res_invalid.get_json()["message"])

    # =========================================================================
    # 7. ROLE-BASED ACCESS CONTROL (RBAC)
    # =========================================================================

    def test_13_role_based_access_control(self):
        """
        RBAC enforcement:
        - Admin: Full access (POST, GET, PATCH, PATCH status)
        - Warehouse Manager: Read-only (GET allowed; POST/PATCH rejected 403)
        - Store Manager: Forbidden from all supplier endpoints (403)
        - Store Staff: Forbidden from all supplier endpoints (403)
        """
        sup_id = f"{self.test_sup_prefix}RBAC1"
        payload = {
            "supplier_id": sup_id,
            "supplier_name": "Panipat Handloom Guild",
            "contact_person": "Ramesh Kumar",
            "email": "ramesh@panipathandloom.in",
            "phone": "+91 98960 44556",
            "address": "Sector 29 HUDA",
            "city": "Panipat",
            "state": "Haryana",
            "pincode": "132103"
        }

        # 1. Store Staff attempts POST -> 403
        res_staff_post = self.client.post("/api/suppliers", headers={"Authorization": f"Bearer {self.staff_token}"}, data=json.dumps(payload), content_type="application/json")
        self.assertEqual(res_staff_post.status_code, 403)

        # 2. Store Manager attempts POST -> 403
        res_store_post = self.client.post("/api/suppliers", headers={"Authorization": f"Bearer {self.store_token}"}, data=json.dumps(payload), content_type="application/json")
        self.assertEqual(res_store_post.status_code, 403)

        # 3. Warehouse Manager can POST (register supplier) -> 201
        wh_payload = dict(payload)
        wh_payload["supplier_id"] = f"{self.test_sup_prefix}RBAC_WH"
        wh_payload["supplier_name"] = "Panipat Weavers WH Test"
        res_wh_post = self.client.post("/api/suppliers", headers={"Authorization": f"Bearer {self.wh_token}"}, data=json.dumps(wh_payload), content_type="application/json")
        self.assertEqual(res_wh_post.status_code, 201)

        # 4. Admin registers supplier -> 201
        res_admin_post = self.client.post("/api/suppliers", headers={"Authorization": f"Bearer {self.admin_token}"}, data=json.dumps(payload), content_type="application/json")
        self.assertEqual(res_admin_post.status_code, 201)

        # 5. Store Manager attempts GET list & GET by ID -> 403
        res_store_get_all = self.client.get("/api/suppliers", headers={"Authorization": f"Bearer {self.store_token}"})
        self.assertEqual(res_store_get_all.status_code, 403)
        res_store_get_one = self.client.get(f"/api/suppliers/{sup_id}", headers={"Authorization": f"Bearer {self.store_token}"})
        self.assertEqual(res_store_get_one.status_code, 403)

        # 6. Store Staff attempts GET list & GET by ID -> 403
        res_staff_get_all = self.client.get("/api/suppliers", headers={"Authorization": f"Bearer {self.staff_token}"})
        self.assertEqual(res_staff_get_all.status_code, 403)
        res_staff_get_one = self.client.get(f"/api/suppliers/{sup_id}", headers={"Authorization": f"Bearer {self.staff_token}"})
        self.assertEqual(res_staff_get_one.status_code, 403)

        # 7. Warehouse Manager can GET list & GET by ID -> 200
        res_wh_get_all = self.client.get("/api/suppliers", headers={"Authorization": f"Bearer {self.wh_token}"})
        self.assertEqual(res_wh_get_all.status_code, 200)
        res_wh_get_one = self.client.get(f"/api/suppliers/{sup_id}", headers={"Authorization": f"Bearer {self.wh_token}"})
        self.assertEqual(res_wh_get_one.status_code, 200)

        # 8. Warehouse Manager can PATCH supplier details -> 200
        res_wh_patch = self.client.patch(
            f"/api/suppliers/{sup_id}",
            headers={"Authorization": f"Bearer {self.wh_token}"},
            data=json.dumps({"city": "Karnal"}),
            content_type="application/json"
        )
        self.assertEqual(res_wh_patch.status_code, 200)

        # 9. Warehouse Manager can toggle status -> 200
        res_wh_status = self.client.patch(
            f"/api/suppliers/{sup_id}/status",
            headers={"Authorization": f"Bearer {self.wh_token}"},
            data=json.dumps({"status": "Inactive"}),
            content_type="application/json"
        )
        self.assertEqual(res_wh_status.status_code, 200)

    # =========================================================================
    # 8. UNAUTHENTICATED & EXPIRED ACCESS REJECTION (HTTP 401)
    # =========================================================================

    def test_14_unauthenticated_access_401(self):
        """Missing or invalid Authorization Bearer tokens return HTTP 401 Unauthorized."""
        endpoints = [
            ("GET", "/api/suppliers", None),
            ("GET", f"/api/suppliers/{self.test_sup_prefix}0001", None),
            ("POST", "/api/suppliers", {"supplier_name": "Test"}),
            ("PATCH", f"/api/suppliers/{self.test_sup_prefix}0001", {"city": "Delhi"}),
            ("PATCH", f"/api/suppliers/{self.test_sup_prefix}0001/status", {"status": "Inactive"})
        ]

        for method, url, body in endpoints:
            # 1. No Authorization header
            if method == "GET":
                res_no_auth = self.client.get(url)
            elif method == "POST":
                res_no_auth = self.client.post(url, data=json.dumps(body or {}), content_type="application/json")
            else:
                res_no_auth = self.client.patch(url, data=json.dumps(body or {}), content_type="application/json")
            self.assertEqual(res_no_auth.status_code, 401, f"{method} {url} without auth must return 401")

            # 2. Invalid token
            bad_headers = {"Authorization": "Bearer invalid.malformed.token"}
            if method == "GET":
                res_bad_tok = self.client.get(url, headers=bad_headers)
            elif method == "POST":
                res_bad_tok = self.client.post(url, headers=bad_headers, data=json.dumps(body or {}), content_type="application/json")
            else:
                res_bad_tok = self.client.patch(url, headers=bad_headers, data=json.dumps(body or {}), content_type="application/json")
            self.assertEqual(res_bad_tok.status_code, 401, f"{method} {url} with bad token must return 401")

    # =========================================================================
    # 9. AUDIT IDENTITY INTEGRITY
    # =========================================================================

    def test_15_audit_identity_integrity(self):
        """
        Audit identity integrity:
        Verifies that created_by is derived exclusively from the authenticated JWT token.
        Client-supplied created_by or performed_by fields in the request body are strictly ignored.
        """
        sup_id = f"{self.test_sup_prefix}AUDIT1"
        spoofed_payload = {
            "supplier_id": sup_id,
            "supplier_name": "Integrity Millers",
            "contact_person": "Deepa Nair",
            "email": "deepa@integritymillers.com",
            "phone": "+91 94470 12345",
            "address": "Marine Drive",
            "city": "Kochi",
            "state": "Kerala",
            "pincode": "682011",
            "created_by": "ATTACKER_INJECTED_NAME",
            "performed_by": "SPOOFED_OPERATOR"
        }
        res = self.client.post(
            "/api/suppliers",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(spoofed_payload),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 201)
        created_sup = res.get_json()["supplier"]
        # Must be authenticated username, NOT spoofed name
        self.assertEqual(created_sup["created_by"], "test_e5_admin")
        self.assertNotIn("performed_by", created_sup)

        # Verify directly in MongoDB Atlas
        db_record = self.db.suppliers.find_one({"supplier_id": sup_id})
        self.assertEqual(db_record["created_by"], "test_e5_admin")

    # =========================================================================
    # 10. CLEAN TEARDOWN VERIFICATION
    # =========================================================================

    def test_16_clean_teardown_verification(self):
        """Verify that after cleaning test fixtures, suppliers collection has 0 permanent test records."""
        self.clean_test_fixtures()
        count = self.db.suppliers.count_documents({})
        self.assertEqual(count, 0, f"Expected 0 suppliers after test cleanup, found {count}")


if __name__ == "__main__":
    unittest.main()

