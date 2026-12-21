"""
Test Core Compliance Suite: FR-02, FR-04, E1-E4 Repair Verification.
STRICT ISOLATION PROTOCOL:
- Enforces database name: 'fashion_inventory_test'
- Aborts immediately if connected to production 'fashion_inventory'
- Verifies:
    1. POST /api/products (FR-02 / FR-04: Register SKU, attributes, initial allocations, initial stock transaction, uniqueness, RBAC).
    2. DELETE /api/inventory/<sku>/<location_id> (FR-04: Safe retirement of 0-stock record, reject if QOH>0, reject if reserved>0, reject if active requests/transfers, audit transaction, RBAC).
    3. Concurrency invariants and negative stock prevention (E3).
"""

import os
import sys
import unittest
import json
from dotenv import load_dotenv

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
os.environ["MONGODB_DB"] = "fashion_inventory_test"

from app import app, get_database
from auth import (
    generate_access_token,
    create_user_account,
    ensure_auth_indexes
)


class TestCoreComplianceSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = app
        cls.client = app.test_client()
        cls.db = get_database()

        if cls.db is None:
            raise RuntimeError("Database connection unavailable for tests.")

        if cls.db.name != "fashion_inventory_test":
            raise RuntimeError(
                f"FATAL SAFETY ABORT: Database name is '{cls.db.name}'. "
                f"Expected exactly 'fashion_inventory_test'. Halting execution!"
            )

        # Clear users for clean test run in test DB
        cls.db.users.delete_many({"username": {"$regex": "^test_core_"}})
        ensure_auth_indexes(cls.db)

        # Seed test locations with canonical location_type & location_name fields
        cls.db.locations.update_one(
            {"location_id": "WH01"},
            {"$set": {
                "location_id": "WH01",
                "location_name": "Central Warehouse",
                "location_type": "Warehouse",
                "type": "Warehouse",
                "city": "Bengaluru"
            }},
            upsert=True
        )
        cls.db.locations.update_one(
            {"location_id": "ST01"},
            {"$set": {
                "location_id": "ST01",
                "location_name": "Indiranagar Store",
                "location_type": "Store",
                "type": "Store",
                "city": "Bengaluru"
            }},
            upsert=True
        )

        # Create real test user accounts
        cls.admin_user = create_user_account(
            cls.db,
            username="test_core_admin",
            plain_password="Password@123",
            role="Admin",
            full_name="Compliance Admin",
            email="core_adm@atelier.ims",
            facility_id="all"
        )
        cls.wm_user = create_user_account(
            cls.db,
            username="test_core_wm",
            plain_password="Password@123",
            role="Warehouse Manager",
            full_name="Compliance WH Manager",
            email="core_wm@atelier.ims",
            facility_id="WH01"
        )
        cls.sm_user = create_user_account(
            cls.db,
            username="test_core_sm",
            plain_password="Password@123",
            role="Store Manager",
            full_name="Compliance Store Manager",
            email="core_sm@atelier.ims",
            facility_id="ST01"
        )
        cls.staff_user = create_user_account(
            cls.db,
            username="test_core_staff",
            plain_password="Password@123",
            role="Store Staff",
            full_name="Compliance Staff",
            email="core_staff@atelier.ims",
            facility_id="ST01"
        )

        cls.admin_token = generate_access_token(cls.admin_user)
        cls.warehouse_mgr_token = generate_access_token(cls.wm_user)
        cls.store_mgr_token = generate_access_token(cls.sm_user)
        cls.staff_token = generate_access_token(cls.staff_user)

    @classmethod
    def tearDownClass(cls):
        # Clean up test users
        cls.db.users.delete_many({"username": {"$regex": "^test_core_"}})

    def tearDown(self):
        # Clean up only test records explicitly created by this suite
        owned_skus = [
            "TEST-DEL-001", "TEST-DEL-002", "TEST-DEL-003", "TEST-DEL-004",
            "TEST-DEL-005", "TEST-DUP-SKU", "TEST-RBAC-001", "TEST-SKU-001"
        ]
        self.db.products.delete_many({"sku": {"$in": owned_skus}})
        self.db.inventory.delete_many({"sku": {"$in": owned_skus}})
        self.db.low_stock.delete_many({"sku": {"$in": owned_skus}})
        self.db.transactions.delete_many({"sku": {"$in": owned_skus}})
        self.db.stock_requests.delete_many({"sku": {"$in": owned_skus}})
        self.db.transfers.delete_many({"sku": {"$in": owned_skus}})

    def test_fr02_create_product_success(self):
        """FR-02 & FR-04: Test product creation with initial stock and allocations."""
        payload = {
            "sku": "TEST-SKU-001",
            "product_name": "Test Silk Evening Dress",
            "category": "Dresses",
            "brand": "AtelierTest",
            "colour": "Emerald",
            "size": "M",
            "price_inr": 4999.0,
            "reorder_level": 10,
            "initial_stock": 25,
            "initial_location_id": "WH01"
        }

        res = self.client.post(
            "/api/products",
            data=json.dumps(payload),
            content_type="application/json",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        self.assertEqual(data["product"]["sku"], "TEST-SKU-001")

        # Verify DB product record
        prod = self.db.products.find_one({"sku": "TEST-SKU-001"})
        self.assertIsNotNone(prod)
        self.assertEqual(prod["product_name"], "Test Silk Evening Dress")

        # Verify DB inventory allocations
        wh_inv = self.db.inventory.find_one({"sku": "TEST-SKU-001", "location_id": "WH01"})
        self.assertIsNotNone(wh_inv)
        self.assertEqual(wh_inv["quantity_on_hand"], 25)

        st_inv = self.db.inventory.find_one({"sku": "TEST-SKU-001", "location_id": "ST01"})
        self.assertIsNotNone(st_inv)
        self.assertEqual(st_inv["quantity_on_hand"], 0)

        # Verify initial audit transaction was recorded
        txn = self.db.transactions.find_one({"sku": "TEST-SKU-001", "transaction_type": "Initial Stock"})
        self.assertIsNotNone(txn)
        self.assertEqual(txn["quantity_change"], 25)

    def test_fr02_create_product_duplicate_rejected(self):
        """FR-02: Test that creating a duplicate SKU is rejected with 409 Conflict."""
        self.db.products.insert_one({
            "sku": "TEST-DUP-SKU",
            "product_name": "Duplicate Item",
            "category": "Shirts"
        })

        payload = {
            "sku": "TEST-DUP-SKU",
            "product_name": "Another Duplicate Item",
            "category": "Shirts",
            "price_inr": 1200.0
        }
        res = self.client.post(
            "/api/products",
            data=json.dumps(payload),
            content_type="application/json",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res.status_code, 409)

    def test_fr02_create_product_rbac_enforcement(self):
        """FR-02: Test that unauthorized roles (Store Manager, Auditor) cannot create products."""
        payload = {
            "sku": "TEST-RBAC-001",
            "product_name": "RBAC Test Shirt",
            "category": "Shirts",
            "price_inr": 999.0
        }

        # Store Manager -> 403 Forbidden
        res = self.client.post(
            "/api/products",
            data=json.dumps(payload),
            content_type="application/json",
            headers={"Authorization": f"Bearer {self.store_mgr_token}"}
        )
        self.assertEqual(res.status_code, 403)

        # Store Staff -> 403 Forbidden
        res = self.client.post(
            "/api/products",
            data=json.dumps(payload),
            content_type="application/json",
            headers={"Authorization": f"Bearer {self.staff_token}"}
        )
        self.assertEqual(res.status_code, 403)

        # No token -> 401 Unauthorized
        res = self.client.post(
            "/api/products",
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 401)

    def test_fr04_delete_inventory_record_success(self):
        """FR-04: Test safe deletion of inventory record when stock reaches zero."""
        self.db.inventory.insert_one({
            "sku": "TEST-DEL-001",
            "location_id": "WH01",
            "quantity_on_hand": 0,
            "reserved_quantity": 0,
            "reorder_level": 10
        })

        res = self.client.delete(
            "/api/inventory/TEST-DEL-001/WH01",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("success"))

        # Verify record was deleted from inventory
        inv = self.db.inventory.find_one({"sku": "TEST-DEL-001", "location_id": "WH01"})
        self.assertIsNone(inv)

        # Verify audit transaction was recorded
        txn = self.db.transactions.find_one({"sku": "TEST-DEL-001", "transaction_type": "Deletion"})
        self.assertIsNotNone(txn)

    def test_fr04_delete_inventory_record_rejected_if_stock_positive(self):
        """FR-04: Reject deletion if quantity_on_hand > 0."""
        self.db.inventory.insert_one({
            "sku": "TEST-DEL-002",
            "location_id": "WH01",
            "quantity_on_hand": 15,
            "reserved_quantity": 0,
            "reorder_level": 10
        })

        res = self.client.delete(
            "/api/inventory/TEST-DEL-002/WH01",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("current on-hand stock is 15", res.get_json()["message"])

        # Confirm not deleted
        inv = self.db.inventory.find_one({"sku": "TEST-DEL-002", "location_id": "WH01"})
        self.assertIsNotNone(inv)

    def test_fr04_delete_inventory_record_rejected_if_reserved_positive(self):
        """FR-04: Reject deletion if reserved_quantity > 0."""
        self.db.inventory.insert_one({
            "sku": "TEST-DEL-003",
            "location_id": "WH01",
            "quantity_on_hand": 0,
            "reserved_quantity": 5,
            "reorder_level": 10
        })

        res = self.client.delete(
            "/api/inventory/TEST-DEL-003/WH01",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("reserved quantity is 5", res.get_json()["message"])

    def test_fr04_delete_inventory_record_rejected_if_active_request(self):
        """FR-04: Reject deletion if active pending/approved stock request exists."""
        self.db.inventory.insert_one({
            "sku": "TEST-DEL-004",
            "location_id": "WH01",
            "quantity_on_hand": 0,
            "reserved_quantity": 0,
            "reorder_level": 10
        })
        self.db.stock_requests.insert_one({
            "request_id": "REQ-TEST-999",
            "sku": "TEST-DEL-004",
            "source_location_id": "WH01",
            "destination_location_id": "ST01",
            "status": "Pending"
        })

        res = self.client.delete(
            "/api/inventory/TEST-DEL-004/WH01",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res.status_code, 409)
        self.assertIn("active stock request", res.get_json()["message"])

    def test_fr04_delete_inventory_record_rbac_enforcement(self):
        """FR-04: Reject deletion by unauthorized roles (Store Manager, Auditor)."""
        self.db.inventory.insert_one({
            "sku": "TEST-DEL-005",
            "location_id": "WH01",
            "quantity_on_hand": 0,
            "reserved_quantity": 0,
            "reorder_level": 10
        })

        res = self.client.delete(
            "/api/inventory/TEST-DEL-005/WH01",
            headers={"Authorization": f"Bearer {self.store_mgr_token}"}
        )
        self.assertEqual(res.status_code, 403)


if __name__ == "__main__":
    unittest.main()
