import os
import sys
import unittest
import json
from concurrent.futures import ThreadPoolExecutor, as_completed

# Ensure backend root is in Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Enforce isolated test database
os.environ["MONGODB_DB"] = "fashion_inventory_test"

from app import app, get_database
from auth import generate_access_token


class InventoryEngineTestCase(unittest.TestCase):
    """
    Test suite for E1 - Inventory Management Engine:
    - View inventory by SKU, product, and location.
    - Search and filter inventory.
    - Quantity calculations (available_quantity = quantity_on_hand - reserved_quantity).
    - Controlled stock adjustment with audit transaction record.
    - Input validation & rejection of negative / sub-reserved stock.
    - Atomic concurrency protection against race conditions.
    """

    @classmethod
    def clean_test_records(cls):
        """Unconditionally clean up all test documents created for dedicated test SKU."""
        if cls.db is not None:
            cls.db.inventory.delete_many({"sku": cls.test_sku})
            cls.db.products.delete_many({"sku": cls.test_sku})
            cls.db.low_stock.delete_many({"sku": cls.test_sku})
            cls.db.users.delete_many({"username": "test_ie_admin"})
            cls.db.transactions.delete_many({
                "$or": [{"sku": cls.test_sku}, {"transaction_id": {"$in": cls.test_created_txns}}]
            })

    @classmethod
    def setUpClass(cls):
        cls.app = app
        cls.client = app.test_client()
        cls.db = get_database()
        if cls.db is None or cls.db.name != "fashion_inventory_test":
            raise RuntimeError(f"FATAL SAFETY ABORT: Connected to '{cls.db.name if cls.db else None}'. Expected 'fashion_inventory_test'.")
        if cls.db is None:
            raise RuntimeError("Database connection unavailable for running tests.")

        # Dedicated isolated test SKU (never mutates production baseline records)
        cls.test_sku = "TEST-IE-SKU-01"
        cls.test_loc = "WH01"
        cls.test_created_txns = []

        # Pre-clean any leftover test artifacts from prior runs
        cls.clean_test_records()

        # Seed dedicated test user for authenticated adjustments (E4 Stage 2)
        cls.test_user = "test_ie_admin"
        cls.user_doc = {
            "user_id": "USR_TEST_IE_01",
            "username": cls.test_user,
            "role": "Admin",
            "facility_id": "all",
            "status": "Active"
        }
        cls.db.users.insert_one(cls.user_doc)
        cls.auth_token = generate_access_token(cls.user_doc)
        cls.auth_headers = {"Authorization": f"Bearer {cls.auth_token}"}

        # Seed dedicated test product in catalog
        cls.db.products.update_one(
            {"sku": cls.test_sku},
            {"$set": {
                "sku": cls.test_sku,
                "name": "Test Inventory Engine Jeans",
                "category": "Jeans",
                "price": 39.99,
                "brand": "TestBrand",
                "variants": [{"variant_id": "V-TEST-IE-01", "color": "Black", "size": "S"}]
            }},
            upsert=True
        )

        # Seed dedicated test inventory item at source warehouse
        cls.initial_qoh = 55
        cls.initial_reserved = 4
        cls.initial_reorder = 12
        cls.db.inventory.update_one(
            {"sku": cls.test_sku, "location_id": cls.test_loc},
            {"$set": {
                "inventory_id": f"INV-{cls.test_sku}-{cls.test_loc}",
                "sku": cls.test_sku,
                "variant_id": "V-TEST-IE-01",
                "location_id": cls.test_loc,
                "location_name": "Central Warehouse",
                "location_type": "Warehouse",
                "city": "Bengaluru",
                "quantity_on_hand": cls.initial_qoh,
                "reserved_quantity": cls.initial_reserved,
                "reorder_level": cls.initial_reorder,
                "last_updated": "2026-10-30T00:00:00Z"
            }},
            upsert=True
        )

    @classmethod
    def tearDownClass(cls):
        """Restore exact baseline inventory state and clean up test records."""
        cls.clean_test_records()

    def test_01_view_inventory_by_sku_and_location(self):
        """Test viewing inventory item by SKU and facility with computed available stock."""
        resp = self.client.get(
            f"/api/inventory?sku={self.test_sku}&location_id={self.test_loc}",
            headers=self.auth_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertIsInstance(data, list)
        self.assertGreaterEqual(len(data), 1)

        item = data[0]
        self.assertEqual(item["sku"], self.test_sku)
        self.assertEqual(item["location_id"], self.test_loc)
        self.assertIn("quantity_on_hand", item)
        self.assertIn("reserved_quantity", item)
        self.assertIn("available_quantity", item)
        self.assertIn("reorder_level", item)

        # Verify mathematical identity: available = quantity_on_hand - reserved_quantity
        expected_available = item["quantity_on_hand"] - item["reserved_quantity"]
        self.assertEqual(item["available_quantity"], expected_available)

    def test_02_search_and_filter_inventory(self):
        """Test searching inventory by query and filtering by facility."""
        resp = self.client.get(
            "/api/inventory?search=Jeans&location_id=ST01&limit=5",
            headers=self.auth_headers
        )
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertIsInstance(data, list)
        for item in data:
            self.assertEqual(item["location_id"], "ST01")
            # Verify calculated available stock is present
            self.assertEqual(item["available_quantity"], item["quantity_on_hand"] - item["reserved_quantity"])

    def test_03_reject_adjustment_missing_reason(self):
        """Test rejection when audit reason is omitted or empty."""
        payload = {
            "sku": self.test_sku,
            "location_id": self.test_loc,
            "quantity_delta": 2,
            "reason": "   "  # Empty whitespace reason
        }
        resp = self.client.post("/api/inventory/adjust", json=payload, headers=self.auth_headers)
        self.assertEqual(resp.status_code, 400)
        data = json.loads(resp.data)
        self.assertEqual(data["error"], "Validation Error")
        self.assertIn("reason is strictly required", data["message"].lower())

    def test_04_reject_adjustment_missing_sku_or_location(self):
        """Test rejection when SKU or facility is nonexistent."""
        payload = {
            "sku": "NON-EXISTENT-FASHION-SKU-999",
            "location_id": self.test_loc,
            "quantity_delta": 1,
            "reason": "Test non-existent SKU"
        }
        resp = self.client.post("/api/inventory/adjust", json=payload, headers=self.auth_headers)
        self.assertEqual(resp.status_code, 404)
        data = json.loads(resp.data)
        self.assertIn("not found", data["message"].lower())

    def test_05_reject_adjustment_negative_stock(self):
        """Test rejection when requested adjustment makes stock on hand negative."""
        inv = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.test_loc})
        current_qoh = inv["quantity_on_hand"]

        # Attempt to subtract more than current on-hand
        payload = {
            "sku": self.test_sku,
            "location_id": self.test_loc,
            "quantity_delta": -(current_qoh + 100),
            "reason": "Invalid negative stock test"
        }
        resp = self.client.post("/api/inventory/adjust", json=payload, headers=self.auth_headers)
        self.assertEqual(resp.status_code, 400)
        data = json.loads(resp.data)
        self.assertEqual(data["error"], "Invalid Stock Level")
        self.assertIn("cannot be negative", data["message"])

        # Confirm stock in database remains untouched
        fresh_inv = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.test_loc})
        self.assertEqual(fresh_inv["quantity_on_hand"], current_qoh)

    def test_06_reject_adjustment_below_reserved_stock(self):
        """Test rejection when requested adjustment causes on-hand to fall below reserved quantity."""
        inv = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.test_loc})
        current_qoh = inv["quantity_on_hand"]
        reserved = inv["reserved_quantity"]
        available = current_qoh - reserved

        # Attempt to deduct more than available (which leaves on-hand < reserved)
        payload = {
            "sku": self.test_sku,
            "location_id": self.test_loc,
            "quantity_delta": -(available + 1),
            "reason": "Sub-reserved stock test"
        }
        resp = self.client.post("/api/inventory/adjust", json=payload, headers=self.auth_headers)
        self.assertEqual(resp.status_code, 400)
        data = json.loads(resp.data)
        self.assertEqual(data["error"], "Reserved Stock Conflict")
        self.assertIn("cannot fall below reserved", data["message"].lower())

        # Confirm stock in database remains untouched
        fresh_inv = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.test_loc})
        self.assertEqual(fresh_inv["quantity_on_hand"], current_qoh)

    def test_07_valid_stock_adjustment_and_audit_consistency(self):
        """Test a valid stock adjustment with atomic persistence and audit log entry."""
        inv_before = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.test_loc})
        qoh_before = inv_before["quantity_on_hand"]
        reserved = inv_before["reserved_quantity"]

        delta = 3
        reason = "Physical cycle count variance - E1 automated test"
        payload = {
            "sku": self.test_sku,
            "location_id": self.test_loc,
            "quantity_delta": delta,
            "reason": reason,
            "performed_by": "Senior Auditor"
        }
        resp = self.client.post("/api/inventory/adjust", json=payload, headers=self.auth_headers)
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)

        self.assertTrue(data["success"])
        self.assertEqual(data["inventory"]["quantity_on_hand"], qoh_before + delta)
        self.assertEqual(data["inventory"]["available_quantity"], (qoh_before + delta) - reserved)

        # Verify audit transaction record
        txn = data["transaction"]
        self.assertIn("transaction_id", txn)
        self.assertEqual(txn["transaction_type"], "Adjustment")
        self.assertEqual(txn["quantity_change"], delta)
        self.assertEqual(txn["reason"], reason)
        self.test_created_txns.append(txn["transaction_id"])

        # Verify persisted in database: actor is strictly derived from authenticated token
        persisted_txn = self.db.transactions.find_one({"transaction_id": txn["transaction_id"]})
        self.assertIsNotNone(persisted_txn)
        self.assertEqual(persisted_txn["performed_by"], self.test_user)

        # Rollback adjustment cleanly to preserve dataset
        rollback_resp = self.client.post("/api/inventory/adjust", json={
            "sku": self.test_sku,
            "location_id": self.test_loc,
            "quantity_delta": -delta,
            "reason": "E1 Automated Test Rollback",
            "performed_by": "Test Suite"
        }, headers=self.auth_headers)
        self.assertEqual(rollback_resp.status_code, 200)
        rb_data = json.loads(rollback_resp.data)
        self.test_created_txns.append(rb_data["transaction"]["transaction_id"])

        # Confirm restored to original baseline
        final_inv = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.test_loc})
        self.assertEqual(final_inv["quantity_on_hand"], qoh_before)

    def test_08_concurrent_adjustments_atomic_protection(self):
        """
        Test atomic update precondition under concurrent requests.
        Ensures that concurrent deductions cannot over-deplete stock or drop below reserved quantity.
        """
        inv = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.test_loc})
        qoh = inv["quantity_on_hand"]
        reserved = inv["reserved_quantity"]
        available = qoh - reserved

        if available < 2:
            self.skipTest("Not enough available stock to run concurrent deduction test.")

        # Define 4 concurrent threads, each attempting to deduct `available` units
        # Only 1 request should be able to succeed; others must be rejected
        def make_request(worker_id):
            client = self.app.test_client()
            res = client.post("/api/inventory/adjust", json={
                "sku": self.test_sku,
                "location_id": self.test_loc,
                "quantity_delta": -available,
                "reason": f"Concurrent test deduction worker {worker_id}",
                "performed_by": f"Worker-{worker_id}"
            }, headers=self.auth_headers)
            return res.status_code, json.loads(res.data)

        results = []
        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [executor.submit(make_request, i) for i in range(4)]
            for future in as_completed(futures):
                results.append(future.result())

        # Immediately track any successful transaction IDs BEFORE assertions
        for r_code, r_body in results:
            if r_code == 200 and isinstance(r_body, dict) and "transaction" in r_body:
                self.test_created_txns.append(r_body["transaction"]["transaction_id"])

        # Tally outcomes
        successes = [r for r in results if r[0] == 200]
        rejections = [r for r in results if r[0] in [400, 409]]

        # Exactly 1 request should have succeeded, and the rest rejected
        self.assertEqual(len(successes), 1, f"Expected exactly 1 concurrent success, got {len(successes)}")
        self.assertEqual(len(rejections), 3, f"Expected 3 concurrent rejections, got {len(rejections)}")

        # Verify database stock: quantity_on_hand must equal reserved (available == 0, never negative!)
        inv_after = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.test_loc})
        self.assertGreaterEqual(inv_after["quantity_on_hand"], reserved)
        self.assertGreaterEqual(inv_after["quantity_on_hand"] - reserved, 0)

        # Rollback the single successful deduction to restore baseline
        rollback_resp = self.client.post("/api/inventory/adjust", json={
            "sku": self.test_sku,
            "location_id": self.test_loc,
            "quantity_delta": available,
            "reason": "Concurrent Test Cleanup Rollback",
            "performed_by": "Test Suite"
        }, headers=self.auth_headers)
        self.assertEqual(rollback_resp.status_code, 200)
        self.test_created_txns.append(json.loads(rollback_resp.data)["transaction"]["transaction_id"])

        # Final check: baseline restored
        final_inv = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.test_loc})
        self.assertEqual(final_inv["quantity_on_hand"], qoh)


if __name__ == "__main__":
    unittest.main()
