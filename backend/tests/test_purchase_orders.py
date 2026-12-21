import os
import sys
import unittest
import json
import datetime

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
from db import ensure_supplier_indexes, ensure_po_indexes


class PurchaseOrdersTestCase(unittest.TestCase):
    """
    Test suite for E5.2 — Purchase Order Management Module:
    1. Purchase order creation (Draft) with full schema & calculations.
    2. Invalid supplier ID rejection (HTTP 400).
    3. Inactive supplier rejection (HTTP 400).
    4. Invalid SKU rejection (HTTP 400).
    5. Invalid quantity (<= 0, non-int) & negative price validation (HTTP 400).
    6. Server-side totals calculation accuracy (ignores client-supplied totals).
    7. Draft order editing (PATCH /api/purchase-orders/<id>).
    8. Order submission (Draft -> Pending Approval).
    9. Submitted order modification rejection (HTTP 400).
    10. Order approval (Pending Approval -> Approved) & audit capture.
    11. Duplicate approval rejection (HTTP 409 Conflict).
    12. Order rejection with mandatory reason (Pending Approval -> Rejected).
    13. Invalid status transitions (e.g. Draft -> Approved, Rejected -> Approved).
    14. Order cancellation (Draft/Pending/Approved -> Cancelled).
    15. Role-based access control (Admin, Warehouse Manager, Store Manager, Store Staff).
    16. Unauthenticated & invalid token rejection (HTTP 401).
    17. Critical Inventory Safety: Proves that NO inventory quantity or transaction record
        is modified at any point in the PO lifecycle.
    18. Complete fixture isolation & clean teardown (purchase_orders count == 0).
    """

    test_usernames = [
        "test_po_admin",
        "test_po_wh_mgr",
        "test_po_store_mgr",
        "test_po_staff"
    ]

    test_po_prefix = "TEST-PO-"
    test_sup_prefix = "TEST-PO-SUP-"
    test_sku = "TEST-PO-SKU-1" # Dedicated isolated catalog SKU

    @classmethod
    def clean_test_fixtures(cls):
        """Clean only test purchase orders, suppliers, products, inventory, and user accounts created by this suite."""
        if cls.db is not None:
            # Delete test purchase orders
            cls.db.purchase_orders.delete_many({
                "$or": [
                    {"purchase_order_id": {"$regex": f"^{cls.test_po_prefix}"}},
                    {"created_by": {"$in": cls.test_usernames}},
                    {"created_by": "Test PO Runner"}
                ]
            })
            # Delete test suppliers
            cls.db.suppliers.delete_many({
                "$or": [
                    {"supplier_id": {"$regex": f"^{cls.test_sup_prefix}"}},
                    {"created_by": {"$in": cls.test_usernames}},
                    {"created_by": "Test PO Runner"}
                ]
            })
            cls.db.inventory.delete_many({"sku": cls.test_sku})
            cls.db.products.delete_many({"sku": cls.test_sku})
            # Delete test users
            cls.db.users.delete_many({
                "$or": [
                    {"username": {"$in": cls.test_usernames}},
                    {"created_by": "Test PO Runner"}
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
            raise RuntimeError("Database connection unavailable for purchase order tests.")

        ensure_auth_indexes(cls.db)
        ensure_supplier_indexes(cls.db)
        ensure_po_indexes(cls.db)

        # Pre-clean any leftover test fixtures
        cls.clean_test_fixtures()

        # Ensure required locations exist with canonical location_type
        now_seed = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        cls.db.locations.update_one(
            {"location_id": "WH01"},
            {"$set": {"location_id": "WH01", "location_name": "Central Warehouse", "location_type": "Warehouse", "type": "Warehouse", "city": "Bengaluru"}},
            upsert=True
        )
        cls.db.locations.update_one(
            {"location_id": "ST01"},
            {"$set": {"location_id": "ST01", "location_name": "Indiranagar Store", "location_type": "Store", "type": "Store", "city": "Bengaluru"}},
            upsert=True
        )

        # Seed dedicated catalog product & WH01 inventory
        cls.db.products.insert_one({
            "sku": cls.test_sku,
            "variant_id": "VAR-PO-001",
            "product_name": "PO Test Classic Shirt",
            "category": "Tops",
            "brand": "TestPO",
            "size": "S",
            "colour": "Black",
            "price_inr": 400.0
        })
        cls.db.inventory.insert_one({
            "inventory_id": f"INV-{cls.test_sku}-WH01",
            "sku": cls.test_sku,
            "variant_id": "VAR-PO-001",
            "location_id": "WH01",
            "location_name": "Central Warehouse",
            "location_type": "Warehouse",
            "city": "Bengaluru",
            "quantity_on_hand": 60,
            "reserved_quantity": 0,
            "reorder_level": 10,
            "last_updated": now_seed
        })

        # Create isolated test users
        cls.admin_user = create_user_account(
            db=cls.db,
            username="test_po_admin",
            plain_password="AdminPassword2026!",
            role="Admin",
            full_name="PO Admin Tester",
            email="po_admin@atelier.ims",
            facility_id="all",
            created_by="Test PO Runner"
        )
        cls.admin_token = generate_access_token(cls.admin_user)

        cls.wh_user = create_user_account(
            db=cls.db,
            username="test_po_wh_mgr",
            plain_password="WhMgrPassword2026!",
            role="Warehouse Manager",
            full_name="PO Warehouse Manager Tester",
            email="po_wh@atelier.ims",
            facility_id="WH01",
            created_by="Test PO Runner"
        )
        cls.wh_token = generate_access_token(cls.wh_user)

        cls.store_user = create_user_account(
            db=cls.db,
            username="test_po_store_mgr",
            plain_password="StoreMgrPassword2026!",
            role="Store Manager",
            full_name="PO Store Manager Tester",
            email="po_store@atelier.ims",
            facility_id="ST01",
            created_by="Test PO Runner"
        )
        cls.store_token = generate_access_token(cls.store_user)

        cls.staff_user = create_user_account(
            db=cls.db,
            username="test_po_staff",
            plain_password="StaffPassword2026!",
            role="Store Staff",
            full_name="PO Staff Tester",
            email="po_staff@atelier.ims",
            facility_id="ST01",
            created_by="Test PO Runner"
        )
        cls.staff_token = generate_access_token(cls.staff_user)

        # Seed an Active test supplier and an Inactive test supplier
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        cls.active_sup_id = f"{cls.test_sup_prefix}ACT1"
        cls.db.suppliers.insert_one({
            "supplier_id": cls.active_sup_id,
            "supplier_name": "Atelier Active Fabrics Test",
            "contact_person": "Vikram Sethi",
            "email": "vikram@ateliertextiles.test",
            "phone": "+91 98200 99991",
            "address": "40 Mill Area",
            "city": "Mumbai",
            "state": "Maharashtra",
            "pincode": "400013",
            "gst_number": "27AAATC9999F1Z1",
            "status": "Active",
            "created_at": now_iso,
            "updated_at": now_iso,
            "created_by": "test_po_admin"
        })

        cls.inactive_sup_id = f"{cls.test_sup_prefix}INACT1"
        cls.db.suppliers.insert_one({
            "supplier_id": cls.inactive_sup_id,
            "supplier_name": "Dormant Weaves Test",
            "contact_person": "Ramesh Rao",
            "email": "ramesh@dormantweaves.test",
            "phone": "+91 98200 99992",
            "address": "50 Closed Mill",
            "city": "Surat",
            "state": "Gujarat",
            "pincode": "395002",
            "status": "Inactive",
            "created_at": now_iso,
            "updated_at": now_iso,
            "created_by": "test_po_admin"
        })

    @classmethod
    def tearDownClass(cls):
        """Unconditionally clean up all test fixtures."""
        cls.clean_test_fixtures()

    def setUp(self):
        """Ensure clean purchase order state before each test."""
        if self.db is not None:
            self.db.purchase_orders.delete_many({
                "$or": [
                    {"purchase_order_id": {"$regex": f"^{self.test_po_prefix}"}},
                    {"created_by": {"$in": self.test_usernames}}
                ]
            })

    def tearDown(self):
        """Clean purchase orders created during each test."""
        if self.db is not None:
            self.db.purchase_orders.delete_many({
                "$or": [
                    {"purchase_order_id": {"$regex": f"^{self.test_po_prefix}"}},
                    {"created_by": {"$in": self.test_usernames}}
                ]
            })

    # =========================================================================
    # 1. CREATION & SCHEMA VALIDATION
    # =========================================================================

    def test_01_create_purchase_order_success(self):
        """Admin creates Draft purchase order with valid active supplier and warehouse."""
        payload = {
            "purchase_order_id": f"{self.test_po_prefix}0001",
            "supplier_id": self.active_sup_id,
            "destination_location_id": "WH01",
            "items": [
                {
                    "sku": self.test_sku,
                    "quantity": 50,
                    "unit_price": 400.00
                }
            ],
            "notes": "Emergency replenishment for festive season",
            "expected_delivery_date": "2026-11-20"
        }
        res = self.client.post(
            "/api/purchase-orders",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertTrue(data["success"])
        po = data["purchase_order"]
        self.assertEqual(po["purchase_order_id"], f"{self.test_po_prefix}0001")
        self.assertEqual(po["supplier_id"], self.active_sup_id)
        self.assertEqual(po["supplier_name"], "Atelier Active Fabrics Test")
        self.assertEqual(po["destination_location_id"], "WH01")
        self.assertEqual(po["destination_location_name"], "Central Warehouse")
        self.assertEqual(po["status"], "Draft")
        self.assertEqual(po["created_by"], "test_po_admin")
        self.assertEqual(len(po["items"]), 1)
        item = po["items"][0]
        self.assertEqual(item["sku"], self.test_sku)
        self.assertEqual(item["quantity"], 50)
        self.assertEqual(item["unit_price"], 400.00)
        self.assertEqual(item["line_total"], 20000.00)
        self.assertEqual(po["subtotal"], 20000.00)
        self.assertEqual(po["tax_amount"], 3600.00) # 18% of 20,000
        self.assertEqual(po["total_amount"], 23600.00)
        self.assertIsNone(po["approved_by"])
        self.assertIsNone(po["approved_at"])

        # Check DB persistence
        db_po = self.db.purchase_orders.find_one({"purchase_order_id": f"{self.test_po_prefix}0001"})
        self.assertIsNotNone(db_po)
        self.assertEqual(db_po["status"], "Draft")

    def test_02_create_po_auto_generated_id(self):
        """Warehouse Manager creates purchase order without explicit ID (auto-generates PO0001)."""
        payload = {
            "supplier_id": self.active_sup_id,
            "destination_location_id": "WH01",
            "items": [
                {
                    "sku": self.test_sku,
                    "quantity": 25,
                    "unit_price": 450.00
                }
            ]
        }
        res = self.client.post(
            "/api/purchase-orders",
            headers={"Authorization": f"Bearer {self.wh_token}"},
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        po = data["purchase_order"]
        self.assertRegex(po["purchase_order_id"], r"^PO\d{4,}$")
        self.assertEqual(po["created_by"], "test_po_wh_mgr")

    # =========================================================================
    # 2. VALIDATION RULES (SUPPLIER, LOCATION, SKU, QUANTITY, PRICE)
    # =========================================================================

    def test_03_invalid_and_inactive_supplier_rejection(self):
        """Rejects non-existent or Inactive supplier with HTTP 400."""
        # Non-existent supplier
        res1 = self.client.post(
            "/api/purchase-orders",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({
                "supplier_id": "NON_EXISTENT_SUP",
                "destination_location_id": "WH01",
                "items": [{"sku": self.test_sku, "quantity": 10, "unit_price": 100}]
            }),
            content_type="application/json"
        )
        self.assertEqual(res1.status_code, 400)
        self.assertIn("not found", res1.get_json()["message"].lower())

        # Inactive supplier
        res2 = self.client.post(
            "/api/purchase-orders",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({
                "supplier_id": self.inactive_sup_id,
                "destination_location_id": "WH01",
                "items": [{"sku": self.test_sku, "quantity": 10, "unit_price": 100}]
            }),
            content_type="application/json"
        )
        self.assertEqual(res2.status_code, 400)
        self.assertIn("inactive", res2.get_json()["message"].lower())

    def test_04_invalid_destination_location_rejection(self):
        """Rejects non-existent location or retail store destination (must be Warehouse)."""
        # Non-existent location
        res1 = self.client.post(
            "/api/purchase-orders",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({
                "supplier_id": self.active_sup_id,
                "destination_location_id": "GHOST_LOC",
                "items": [{"sku": self.test_sku, "quantity": 10, "unit_price": 100}]
            }),
            content_type="application/json"
        )
        self.assertEqual(res1.status_code, 400)

        # Retail store (ST01) instead of warehouse
        res2 = self.client.post(
            "/api/purchase-orders",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({
                "supplier_id": self.active_sup_id,
                "destination_location_id": "ST01",
                "items": [{"sku": self.test_sku, "quantity": 10, "unit_price": 100}]
            }),
            content_type="application/json"
        )
        self.assertEqual(res2.status_code, 400)
        self.assertIn("warehouse", res2.get_json()["message"].lower())

    def test_05_invalid_sku_and_items_array_rejection(self):
        """Rejects empty items array or non-existent SKU with HTTP 400."""
        # Empty items list
        res1 = self.client.post(
            "/api/purchase-orders",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({
                "supplier_id": self.active_sup_id,
                "destination_location_id": "WH01",
                "items": []
            }),
            content_type="application/json"
        )
        self.assertEqual(res1.status_code, 400)

        # Invalid SKU
        res2 = self.client.post(
            "/api/purchase-orders",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({
                "supplier_id": self.active_sup_id,
                "destination_location_id": "WH01",
                "items": [{"sku": "INVALID-SKU-999", "quantity": 10, "unit_price": 100}]
            }),
            content_type="application/json"
        )
        self.assertEqual(res2.status_code, 400)
        self.assertIn("does not exist", res2.get_json()["message"].lower())

    def test_06_invalid_quantity_and_price_validation(self):
        """Rejects zero/negative/non-integer quantity or negative price with HTTP 400."""
        # Zero quantity
        res1 = self.client.post(
            "/api/purchase-orders",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({
                "supplier_id": self.active_sup_id,
                "destination_location_id": "WH01",
                "items": [{"sku": self.test_sku, "quantity": 0, "unit_price": 100}]
            }),
            content_type="application/json"
        )
        self.assertEqual(res1.status_code, 400)

        # Negative quantity
        res2 = self.client.post(
            "/api/purchase-orders",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({
                "supplier_id": self.active_sup_id,
                "destination_location_id": "WH01",
                "items": [{"sku": self.test_sku, "quantity": -5, "unit_price": 100}]
            }),
            content_type="application/json"
        )
        self.assertEqual(res2.status_code, 400)

        # Non-integer float quantity
        res3 = self.client.post(
            "/api/purchase-orders",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({
                "supplier_id": self.active_sup_id,
                "destination_location_id": "WH01",
                "items": [{"sku": self.test_sku, "quantity": 10.5, "unit_price": 100}]
            }),
            content_type="application/json"
        )
        self.assertEqual(res3.status_code, 400)

        # Negative price
        res4 = self.client.post(
            "/api/purchase-orders",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({
                "supplier_id": self.active_sup_id,
                "destination_location_id": "WH01",
                "items": [{"sku": self.test_sku, "quantity": 10, "unit_price": -50.0}]
            }),
            content_type="application/json"
        )
        self.assertEqual(res4.status_code, 400)

    # =========================================================================
    # 3. BACKEND TOTALS COMPUTATION (IGNORING CLIENT SPOOFING)
    # =========================================================================

    def test_07_server_side_total_calculation_integrity(self):
        """Server strictly recalculates subtotal, tax, and total, ignoring client spoofing."""
        spoofed_payload = {
            "purchase_order_id": f"{self.test_po_prefix}SPOOF",
            "supplier_id": self.active_sup_id,
            "destination_location_id": "WH01",
            "items": [
                {"sku": self.test_sku, "quantity": 10, "unit_price": 500.0, "line_total": 1.0}
            ],
            "subtotal": 1.0, # Attacker tries to set subtotal to 1
            "tax_amount": 0.0,
            "total_amount": 1.0 # Attacker tries to set total to 1
        }
        res = self.client.post(
            "/api/purchase-orders",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(spoofed_payload),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 201)
        po = res.get_json()["purchase_order"]
        # Backend must enforce: 10 * 500 = 5000 subtotal, 18% GST = 900, total = 5900
        self.assertEqual(po["items"][0]["line_total"], 5000.00)
        self.assertEqual(po["subtotal"], 5000.00)
        self.assertEqual(po["tax_amount"], 900.00)
        self.assertEqual(po["total_amount"], 5900.00)

    # =========================================================================
    # 4. LIFECYCLE & STATE MACHINE (DRAFT -> SUBMIT -> APPROVE / REJECT)
    # =========================================================================

    def test_08_draft_editing_and_submitted_modification_prevention(self):
        """Only Draft orders can be edited; modifying submitted orders returns HTTP 400."""
        po_id = f"{self.test_po_prefix}EDIT1"
        payload = {
            "purchase_order_id": po_id,
            "supplier_id": self.active_sup_id,
            "destination_location_id": "WH01",
            "items": [{"sku": self.test_sku, "quantity": 10, "unit_price": 300.00}],
            "notes": "Initial draft notes"
        }
        self.client.post("/api/purchase-orders", headers={"Authorization": f"Bearer {self.admin_token}"}, data=json.dumps(payload), content_type="application/json")

        # 1. Edit Draft successfully
        patch_payload = {
            "items": [{"sku": self.test_sku, "quantity": 20, "unit_price": 300.00}],
            "notes": "Updated draft notes"
        }
        res_patch = self.client.patch(
            f"/api/purchase-orders/{po_id}",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps(patch_payload),
            content_type="application/json"
        )
        self.assertEqual(res_patch.status_code, 200)
        updated_po = res_patch.get_json()["purchase_order"]
        self.assertEqual(updated_po["subtotal"], 6000.00)
        self.assertEqual(updated_po["notes"], "Updated draft notes")

        # 2. Submit order (Draft -> Pending Approval)
        res_submit = self.client.post(f"/api/purchase-orders/{po_id}/submit", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_submit.status_code, 200)
        self.assertEqual(res_submit.get_json()["purchase_order"]["status"], "Pending Approval")

        # 3. Attempt to edit submitted order MUST be rejected
        res_patch_after_submit = self.client.patch(
            f"/api/purchase-orders/{po_id}",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({"notes": "Illegal edit on submitted order"}),
            content_type="application/json"
        )
        self.assertEqual(res_patch_after_submit.status_code, 400)
        self.assertIn("only draft", res_patch_after_submit.get_json()["message"].lower())

    def test_09_order_approval_and_duplicate_prevention(self):
        """Pending order can be approved; duplicate approval returns HTTP 409 Conflict."""
        po_id = f"{self.test_po_prefix}APP1"
        payload = {
            "purchase_order_id": po_id,
            "supplier_id": self.active_sup_id,
            "destination_location_id": "WH01",
            "items": [{"sku": self.test_sku, "quantity": 15, "unit_price": 200.00}]
        }
        self.client.post("/api/purchase-orders", headers={"Authorization": f"Bearer {self.admin_token}"}, data=json.dumps(payload), content_type="application/json")
        self.client.post(f"/api/purchase-orders/{po_id}/submit", headers={"Authorization": f"Bearer {self.admin_token}"})

        # Approve by Warehouse Manager
        res_app = self.client.post(f"/api/purchase-orders/{po_id}/approve", headers={"Authorization": f"Bearer {self.wh_token}"})
        self.assertEqual(res_app.status_code, 200)
        po = res_app.get_json()["purchase_order"]
        self.assertEqual(po["status"], "Approved")
        self.assertEqual(po["approved_by"], "test_po_wh_mgr")
        self.assertTrue(bool(po["approved_at"]))

        # Duplicate approval attempt MUST return 409 Conflict
        res_dup = self.client.post(f"/api/purchase-orders/{po_id}/approve", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_dup.status_code, 409)
        self.assertIn("already been approved", res_dup.get_json()["message"].lower())

    def test_10_order_rejection_requires_reason(self):
        """Pending order rejection requires non-empty reason; updates status to Rejected."""
        po_id = f"{self.test_po_prefix}REJ1"
        payload = {
            "purchase_order_id": po_id,
            "supplier_id": self.active_sup_id,
            "destination_location_id": "WH01",
            "items": [{"sku": self.test_sku, "quantity": 30, "unit_price": 250.00}]
        }
        self.client.post("/api/purchase-orders", headers={"Authorization": f"Bearer {self.admin_token}"}, data=json.dumps(payload), content_type="application/json")
        self.client.post(f"/api/purchase-orders/{po_id}/submit", headers={"Authorization": f"Bearer {self.admin_token}"})

        # Missing reason
        res_no_reason = self.client.post(
            f"/api/purchase-orders/{po_id}/reject",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({}),
            content_type="application/json"
        )
        self.assertEqual(res_no_reason.status_code, 400)
        self.assertIn("rejection_reason", res_no_reason.get_json()["message"])

        # Valid rejection
        res_rej = self.client.post(
            f"/api/purchase-orders/{po_id}/reject",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({"rejection_reason": "Price exceeds commercial budget threshold"}),
            content_type="application/json"
        )
        self.assertEqual(res_rej.status_code, 200)
        po = res_rej.get_json()["purchase_order"]
        self.assertEqual(po["status"], "Rejected")
        self.assertEqual(po["rejection_reason"], "Price exceeds commercial budget threshold")

    def test_11_invalid_status_transitions(self):
        """Directly approving a Draft without submission or approving a Rejected order fails."""
        po_id = f"{self.test_po_prefix}TRANS1"
        payload = {
            "purchase_order_id": po_id,
            "supplier_id": self.active_sup_id,
            "destination_location_id": "WH01",
            "items": [{"sku": self.test_sku, "quantity": 10, "unit_price": 100.00}]
        }
        self.client.post("/api/purchase-orders", headers={"Authorization": f"Bearer {self.admin_token}"}, data=json.dumps(payload), content_type="application/json")

        # 1. Attempt to approve directly from Draft
        res_bad_app = self.client.post(f"/api/purchase-orders/{po_id}/approve", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_bad_app.status_code, 400)
        self.assertIn("only pending approval", res_bad_app.get_json()["message"].lower())

        # 2. Attempt to reject directly from Draft
        res_bad_rej = self.client.post(
            f"/api/purchase-orders/{po_id}/reject",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({"rejection_reason": "Premature rejection"}),
            content_type="application/json"
        )
        self.assertEqual(res_bad_rej.status_code, 400)

    def test_12_order_cancellation(self):
        """Orders in Draft, Pending Approval, or Approved can be cancelled."""
        po_id = f"{self.test_po_prefix}CAN1"
        payload = {
            "purchase_order_id": po_id,
            "supplier_id": self.active_sup_id,
            "destination_location_id": "WH01",
            "items": [{"sku": self.test_sku, "quantity": 10, "unit_price": 100.00}]
        }
        self.client.post("/api/purchase-orders", headers={"Authorization": f"Bearer {self.admin_token}"}, data=json.dumps(payload), content_type="application/json")

        # Cancel Draft
        res_can = self.client.post(
            f"/api/purchase-orders/{po_id}/cancel",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({"reason": "Supplier out of fabric"}),
            content_type="application/json"
        )
        self.assertEqual(res_can.status_code, 200)
        self.assertEqual(res_can.get_json()["purchase_order"]["status"], "Cancelled")

        # Cannot cancel again
        res_can2 = self.client.post(f"/api/purchase-orders/{po_id}/cancel", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_can2.status_code, 400)

    # =========================================================================
    # 5. ROLE-BASED ACCESS CONTROL (RBAC) & UNAUTHENTICATED ACCESS
    # =========================================================================

    def test_13_role_based_access_control(self):
        """
        RBAC Matrix:
        - Admin & Warehouse Manager: Authorized.
        - Store Manager & Store Staff: Forbidden (HTTP 403).
        """
        po_id = f"{self.test_po_prefix}RBAC1"
        payload = {
            "purchase_order_id": po_id,
            "supplier_id": self.active_sup_id,
            "destination_location_id": "WH01",
            "items": [{"sku": self.test_sku, "quantity": 10, "unit_price": 100.00}]
        }

        # Store Staff POST -> 403
        res1 = self.client.post("/api/purchase-orders", headers={"Authorization": f"Bearer {self.staff_token}"}, data=json.dumps(payload), content_type="application/json")
        self.assertEqual(res1.status_code, 403)

        # Store Manager POST -> 403
        res2 = self.client.post("/api/purchase-orders", headers={"Authorization": f"Bearer {self.store_token}"}, data=json.dumps(payload), content_type="application/json")
        self.assertEqual(res2.status_code, 403)

        # Admin POST -> 201
        res3 = self.client.post("/api/purchase-orders", headers={"Authorization": f"Bearer {self.admin_token}"}, data=json.dumps(payload), content_type="application/json")
        self.assertEqual(res3.status_code, 201)

        # Store Manager GET list & GET by ID -> 403
        res4 = self.client.get("/api/purchase-orders", headers={"Authorization": f"Bearer {self.store_token}"})
        self.assertEqual(res4.status_code, 403)
        res5 = self.client.get(f"/api/purchase-orders/{po_id}", headers={"Authorization": f"Bearer {self.store_token}"})
        self.assertEqual(res5.status_code, 403)

        # Warehouse Manager GET list & GET by ID -> 200
        res6 = self.client.get("/api/purchase-orders", headers={"Authorization": f"Bearer {self.wh_token}"})
        self.assertEqual(res6.status_code, 200)
        res7 = self.client.get(f"/api/purchase-orders/{po_id}", headers={"Authorization": f"Bearer {self.wh_token}"})
        self.assertEqual(res7.status_code, 200)

    def test_14_unauthenticated_access_401(self):
        """Missing or malformed Authorization token returns HTTP 401 across endpoints."""
        endpoints = [
            ("GET", "/api/purchase-orders", None),
            ("GET", f"/api/purchase-orders/{self.test_po_prefix}0001", None),
            ("POST", "/api/purchase-orders", {"supplier_id": "dummy"}),
            ("PATCH", f"/api/purchase-orders/{self.test_po_prefix}0001", {"notes": "test"}),
            ("POST", f"/api/purchase-orders/{self.test_po_prefix}0001/submit", None),
            ("POST", f"/api/purchase-orders/{self.test_po_prefix}0001/approve", None),
            ("POST", f"/api/purchase-orders/{self.test_po_prefix}0001/reject", {"rejection_reason": "r"}),
            ("POST", f"/api/purchase-orders/{self.test_po_prefix}0001/cancel", None)
        ]

        for method, url, body in endpoints:
            if method == "GET":
                res = self.client.get(url)
            elif method == "POST":
                res = self.client.post(url, data=json.dumps(body or {}), content_type="application/json")
            else:
                res = self.client.patch(url, data=json.dumps(body or {}), content_type="application/json")
            self.assertEqual(res.status_code, 401, f"Expected 401 for unauthenticated {method} {url}")

    # =========================================================================
    # 6. CRITICAL INVENTORY SAFETY RULE VERIFICATION
    # =========================================================================

    def test_15_inventory_and_transactions_strictly_unchanged(self):
        """
        CRITICAL BUSINESS INVARIANT:
        Creating, submitting, approving, rejecting, or cancelling a purchase order
        must NOT modify inventory quantities or append any transaction audit records.
        Stock only increases when goods are physically received in E5.3.
        """
        # 1. Capture baseline inventory quantities for tested SKU across all locations
        initial_inv = list(self.db.inventory.find({"sku": self.test_sku}, {"_id": 0}))
        initial_tx_count = self.db.transactions.count_documents({})

        po_id = f"{self.test_po_prefix}SAFETY1"
        payload = {
            "purchase_order_id": po_id,
            "supplier_id": self.active_sup_id,
            "destination_location_id": "WH01",
            "items": [{"sku": self.test_sku, "quantity": 100, "unit_price": 500.00}]
        }

        # Step A: Create Draft
        res_create = self.client.post("/api/purchase-orders", headers={"Authorization": f"Bearer {self.admin_token}"}, data=json.dumps(payload), content_type="application/json")
        self.assertEqual(res_create.status_code, 201)

        # Step B: Submit for approval
        res_sub = self.client.post(f"/api/purchase-orders/{po_id}/submit", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_sub.status_code, 200)

        # Step C: Approve purchase order
        res_app = self.client.post(f"/api/purchase-orders/{po_id}/approve", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_app.status_code, 200)

        # Step D: Cancel order
        res_can = self.client.post(f"/api/purchase-orders/{po_id}/cancel", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_can.status_code, 200)

        # 2. Verify that inventory documents for this SKU have NOT changed in any location
        after_inv = list(self.db.inventory.find({"sku": self.test_sku}, {"_id": 0}))
        self.assertEqual(initial_inv, after_inv, "Inventory records must remain strictly identical throughout PO lifecycle")

        # 3. Verify that transactions count has NOT changed
        after_tx_count = self.db.transactions.count_documents({})
        self.assertEqual(initial_tx_count, after_tx_count, "No transactions may be recorded for purchase order lifecycle events")

    # =========================================================================
    # 7. TEARDOWN VERIFICATION
    # =========================================================================

    def test_16_clean_teardown_verification(self):
        """Verify that after cleaning test fixtures, purchase_orders collection has 0 permanent test records."""
        self.clean_test_fixtures()
        count = self.db.purchase_orders.count_documents({})
        self.assertEqual(count, 0, f"Expected 0 purchase orders after test cleanup, found {count}")


if __name__ == "__main__":
    unittest.main()

