"""
E6: Excess Stock Identification & Inventory Optimization Unit & Integration Tests.
STRICT ISOLATION PROTOCOL:
- Enforces database name: 'fashion_inventory_test'
- Aborts immediately if connected to production 'fashion_inventory'
- Verifies mathematical model:
    - Multiplier = 2.5
    - Excess Threshold = ceil(reorder_level * 2.5)
    - Excess Quantity = max(0, QOH - Excess Threshold)
    - Transferable Excess = min(Excess Quantity, Available Quantity)
- Verifies RBAC, facility scoping, API contracts, and derived read-only behavior
"""

import os
import sys
import math
import unittest
import json
from dotenv import load_dotenv

# Ensure backend root is in Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Mandatory isolated test database enforcement
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
os.environ["MONGODB_DB"] = "fashion_inventory_test"

from app import app, get_database
from auth import (
    generate_access_token,
    create_user_account,
    ensure_auth_indexes
)
from excess_stock import (
    calculate_excess_stock,
    enrich_inventory_item,
    evaluate_excess_stock_dataset,
    EXCESS_STOCK_MULTIPLIER,
    DEFAULT_FALLBACK_REORDER_LEVEL
)


class TestExcessStockModule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = app
        cls.client = app.test_client()
        cls.db = get_database()

        # ---------------------------------------------------------
        # STRICT DATABASE NAME SAFETY GUARD
        # ---------------------------------------------------------
        if cls.db is None:
            raise RuntimeError("Database connection unavailable for tests.")

        if cls.db.name != "fashion_inventory_test":
            raise RuntimeError(
                f"FATAL SAFETY ABORT: Database name is '{cls.db.name}'. "
                f"Expected exactly 'fashion_inventory_test'. Halting all execution!"
            )

        if cls.db.name == "fashion_inventory":
            raise RuntimeError("FATAL SAFETY ABORT: Connected to production database! Halting!")

        # Dedicated fixture identifiers (never drops shared test collections or DB)
        cls.test_usernames = ["test_admin_e6", "test_wh_mgr_e6", "test_store_mgr_e6"]
        cls.test_skus = ["TEST-E6-SKU-001", "TEST-E6-SKU-002", "TEST-E6-SKU-003"]
        cls.test_inv_ids = ["TEST-E6-INV-001", "TEST-E6-INV-002", "TEST-E6-INV-003", "TEST-E6-INV-004"]

        cls.clean_test_records()
        ensure_auth_indexes(cls.db)

        # Capture baseline counts before seeding so assertions stay strict on shared test DB
        cls.baseline_inv_count = cls.db.inventory.count_documents({})
        cls.baseline_products = {p["sku"]: p for p in cls.db.products.find({}, {"_id": 0})}
        cls.baseline_all_inv = list(cls.db.inventory.find({}, {"_id": 0}))
        cls.baseline_excess_all = evaluate_excess_stock_dataset(
            cls.baseline_all_inv, cls.baseline_products, location_id="all", limit=5000
        )["count"]
        cls.baseline_excess_wh01 = evaluate_excess_stock_dataset(
            cls.baseline_all_inv, cls.baseline_products, location_id="WH01", limit=5000
        )["count"]
        cls.baseline_excess_dresses = evaluate_excess_stock_dataset(
            cls.baseline_all_inv, cls.baseline_products, location_id="all", category="Dresses", limit=5000
        )["count"]

        # Ensure required locations exist without wiping others
        for loc_id, name, ltype in [("WH01", "Central Warehouse", "Warehouse"), ("ST01", "Indiranagar Store", "Store")]:
            cls.db.locations.update_one(
                {"location_id": loc_id},
                {"$setOnInsert": {"location_id": loc_id, "location_name": name, "location_type": ltype, "city": "Bengaluru"}},
                upsert=True
            )

        # Seed test users
        cls.admin_user = create_user_account(
            cls.db,
            username="test_admin_e6",
            plain_password="AdminPassword123!",
            role="Admin",
            facility_id="all",
            created_by="system"
        )
        cls.admin_token = generate_access_token(cls.admin_user)

        cls.wh_user = create_user_account(
            cls.db,
            username="test_wh_mgr_e6",
            plain_password="WhPassword123!",
            role="Warehouse Manager",
            facility_id="WH01",
            created_by="system"
        )
        cls.wh_token = generate_access_token(cls.wh_user)

        cls.store_user = create_user_account(
            cls.db,
            username="test_store_mgr_e6",
            plain_password="StorePassword123!",
            role="Store Manager",
            facility_id="ST01",
            created_by="system"
        )
        cls.store_token = generate_access_token(cls.store_user)

        # Seed sample test products
        cls.db.products.insert_many([
            {
                "sku": "TEST-E6-SKU-001",
                "product_name": "E6 Silk Evening Dress",
                "category": "Dresses",
                "brand": "Atelier Exclusive",
                "size": "M",
                "colour": "Emerald",
                "price_inr": 4500.0
            },
            {
                "sku": "TEST-E6-SKU-002",
                "product_name": "E6 Linen Tailored Trouser",
                "category": "Trousers",
                "brand": "Atelier Casual",
                "size": "32",
                "colour": "Navy",
                "price_inr": 2200.0
            },
            {
                "sku": "TEST-E6-SKU-003",
                "product_name": "E6 Cashmere Knit Sweater",
                "category": "Knitwear",
                "brand": "Atelier Winter",
                "size": "L",
                "colour": "Charcoal",
                "price_inr": 5800.0
            }
        ])

        # Seed sample test inventory
        # TEST-E6-SKU-001 at WH01: QOH=50, RL=10 -> Threshold=25 -> Excess=25, Reserved=5 -> Transferable=25
        # TEST-E6-SKU-002 at WH01: QOH=40, RL=10 -> Threshold=25 -> Excess=15, Reserved=30 -> Transferable=10
        # TEST-E6-SKU-003 at ST01: QOH=12, RL=5  -> Threshold=13 -> Not excess (12 <= 13)
        # TEST-E6-SKU-001 at ST01: QOH=30, RL=8  -> Threshold=20 -> Excess=10, Reserved=0 -> Transferable=10
        cls.db.inventory.insert_many([
            {
                "inventory_id": "TEST-E6-INV-001",
                "sku": "TEST-E6-SKU-001",
                "location_id": "WH01",
                "location_name": "Central Warehouse",
                "location_type": "Warehouse",
                "city": "Bengaluru",
                "quantity_on_hand": 50,
                "reserved_quantity": 5,
                "reorder_level": 10
            },
            {
                "inventory_id": "TEST-E6-INV-002",
                "sku": "TEST-E6-SKU-002",
                "location_id": "WH01",
                "location_name": "Central Warehouse",
                "location_type": "Warehouse",
                "city": "Bengaluru",
                "quantity_on_hand": 40,
                "reserved_quantity": 30,
                "reorder_level": 10
            },
            {
                "inventory_id": "TEST-E6-INV-003",
                "sku": "TEST-E6-SKU-003",
                "location_id": "ST01",
                "location_name": "Indiranagar Store",
                "location_type": "Store",
                "city": "Bengaluru",
                "quantity_on_hand": 12,
                "reserved_quantity": 0,
                "reorder_level": 5
            },
            {
                "inventory_id": "TEST-E6-INV-004",
                "sku": "TEST-E6-SKU-001",
                "location_id": "ST01",
                "location_name": "Indiranagar Store",
                "location_type": "Store",
                "city": "Bengaluru",
                "quantity_on_hand": 30,
                "reserved_quantity": 0,
                "reorder_level": 8
            }
        ])

    @classmethod
    def clean_test_records(cls):
        """Delete only documents created by this test suite (never drops shared DB/collections)."""
        if cls.db is not None and cls.db.name == "fashion_inventory_test":
            cls.db.users.delete_many({"username": {"$in": cls.test_usernames}})
            cls.db.products.delete_many({"sku": {"$in": cls.test_skus}})
            cls.db.inventory.delete_many({
                "$or": [{"inventory_id": {"$in": cls.test_inv_ids}}, {"sku": {"$in": cls.test_skus}}]
            })

    @classmethod
    def tearDownClass(cls):
        cls.clean_test_records()

    # =========================================================================
    # 1. MATHEMATICAL FORMULA & CALCULATION TESTS
    # =========================================================================

    def test_01_excess_stock_calculation_standard(self):
        """Verify standard excess threshold ceil(rl * 2.5) and excess quantity."""
        calc = calculate_excess_stock(quantity_on_hand=50, reorder_level=10, reserved_quantity=5)
        self.assertEqual(calc["reorder_level"], 10)
        self.assertEqual(calc["excess_threshold"], 25)
        self.assertTrue(calc["is_excess"])
        self.assertEqual(calc["excess_quantity"], 25)
        self.assertEqual(calc["available_quantity"], 45)
        self.assertEqual(calc["transferable_excess"], 25)

    def test_02_threshold_border_condition(self):
        """When QOH equals excess threshold, it must NOT be classified as excess."""
        calc = calculate_excess_stock(quantity_on_hand=25, reorder_level=10, reserved_quantity=0)
        self.assertEqual(calc["excess_threshold"], 25)
        self.assertFalse(calc["is_excess"])
        self.assertEqual(calc["excess_quantity"], 0)
        self.assertEqual(calc["transferable_excess"], 0)

    def test_03_transferable_excess_capped_by_reservations(self):
        """Transferable excess must be min(excess_quantity, available_quantity)."""
        # QOH=40, RL=10 -> Threshold=25 -> Excess=15. Reserved=30 -> Available=10 -> Transferable=10
        calc = calculate_excess_stock(quantity_on_hand=40, reorder_level=10, reserved_quantity=30)
        self.assertTrue(calc["is_excess"])
        self.assertEqual(calc["excess_quantity"], 15)
        self.assertEqual(calc["available_quantity"], 10)
        self.assertEqual(calc["transferable_excess"], 10)

    def test_04_fallback_reorder_level(self):
        """Zero or None reorder level safely falls back to default 10."""
        calc_zero = calculate_excess_stock(quantity_on_hand=30, reorder_level=0, reserved_quantity=0)
        self.assertEqual(calc_zero["reorder_level"], DEFAULT_FALLBACK_REORDER_LEVEL)
        self.assertEqual(calc_zero["excess_threshold"], 25)
        self.assertTrue(calc_zero["is_excess"])

        calc_none = calculate_excess_stock(quantity_on_hand=30, reorder_level=None, reserved_quantity=0)
        self.assertEqual(calc_none["reorder_level"], DEFAULT_FALLBACK_REORDER_LEVEL)

    # =========================================================================
    # 2. RBAC & FACILITY SCOPING TESTS
    # =========================================================================

    def test_05_excess_stock_unauthenticated_blocked(self):
        """Unauthenticated requests must return 401 Unauthorized."""
        res = self.client.get("/api/inventory/excess-stock")
        self.assertEqual(res.status_code, 401)

    def test_06_admin_access_all_facilities(self):
        """Admin can access global excess stock without restriction."""
        res = self.client.get(
            "/api/inventory/excess-stock",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data)
        self.assertTrue(data["success"])
        # Items qualifying among fixtures: TEST-E6-INV-001 (WH01), TEST-E6-INV-002 (WH01), TEST-E6-INV-004 (ST01)
        self.assertEqual(data["count"], self.baseline_excess_all + 3)
        fixture_ids = {it["inventory_id"] for it in data["items"] if it["sku"].startswith("TEST-E6-")}
        self.assertEqual(fixture_ids, {"TEST-E6-INV-001", "TEST-E6-INV-002", "TEST-E6-INV-004"})
        self.assertEqual(data["multiplier_used"], EXCESS_STOCK_MULTIPLIER)

    def test_07_facility_scoping_enforcement(self):
        """Warehouse Manager (WH01) cannot access Store (ST01) excess stock."""
        res_cross = self.client.get(
            "/api/inventory/excess-stock?location_id=ST01",
            headers={"Authorization": f"Bearer {self.wh_token}"}
        )
        self.assertEqual(res_cross.status_code, 403)

        # Permitted own facility access
        res_own = self.client.get(
            "/api/inventory/excess-stock?location_id=WH01",
            headers={"Authorization": f"Bearer {self.wh_token}"}
        )
        self.assertEqual(res_own.status_code, 200)
        data = json.loads(res_own.data)
        self.assertEqual(data["count"], self.baseline_excess_wh01 + 2)
        fixture_ids = {it["inventory_id"] for it in data["items"] if it["sku"].startswith("TEST-E6-")}
        self.assertEqual(fixture_ids, {"TEST-E6-INV-001", "TEST-E6-INV-002"})

    # =========================================================================
    # 3. FILTERING, SEARCH, SORTING & VALUATION TESTS
    # =========================================================================

    def test_08_category_and_search_filter(self):
        """Category and search query filtering on excess stock."""
        # Category filter: Dresses
        res_cat = self.client.get(
            "/api/inventory/excess-stock?category=Dresses",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        data_cat = json.loads(res_cat.data)
        self.assertEqual(data_cat["count"], self.baseline_excess_dresses + 2)
        dress_fixture_ids = {it["inventory_id"] for it in data_cat["items"] if it["sku"] == "TEST-E6-SKU-001"}
        self.assertEqual(dress_fixture_ids, {"TEST-E6-INV-001", "TEST-E6-INV-004"})

        # Search filter: E6 Linen Tailored Trouser
        res_search = self.client.get(
            "/api/inventory/excess-stock?search=E6+Linen+Tailored+Trouser",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        data_search = json.loads(res_search.data)
        self.assertEqual(data_search["count"], 1)
        self.assertEqual(data_search["items"][0]["sku"], "TEST-E6-SKU-002")

    def test_09_valuation_accuracy(self):
        """Valuation must equal excess_quantity * price_inr."""
        res = self.client.get(
            "/api/inventory/excess-stock?search=E6+Linen+Tailored+Trouser",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        data = json.loads(res.data)
        item = data["items"][0]
        # Excess qty=15, price=2200 -> 33,000 INR
        self.assertEqual(item["excess_quantity"], 15)
        self.assertEqual(item["price_inr"], 2200.0)
        self.assertEqual(item["excess_value_inr"], 33000.0)
        # Transferable qty=10 -> 22,000 INR
        self.assertEqual(item["transferable_excess"], 10)
        self.assertEqual(item["transferable_value_inr"], 22000.0)

    # =========================================================================
    # 4. COMPATIBILITY & DERIVED READ-ONLY BEHAVIOR
    # =========================================================================

    def test_10_inventory_stock_status_excess_filter(self):
        """GET /api/inventory?stock_status=excess returns matching excess items."""
        res = self.client.get(
            "/api/inventory?stock_status=excess",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res.status_code, 200)
        items = json.loads(res.data)
        fixture_items = [it for it in items if it["sku"].startswith("TEST-E6-")]
        self.assertEqual(len(fixture_items), 3)
        self.assertEqual({it["inventory_id"] for it in fixture_items}, {"TEST-E6-INV-001", "TEST-E6-INV-002", "TEST-E6-INV-004"})
        for it in items:
            self.assertTrue(it["is_excess"])
            self.assertEqual(it["stock_status"], "EXCESS_STOCK")

    def test_11_dashboard_summary_includes_excess_count(self):
        """Dashboard summary metrics must report excess_stock_count."""
        res = self.client.get(
            "/api/dashboard/summary",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data)
        self.assertIn("excess_stock_count", data["metrics"])
        self.assertEqual(data["metrics"]["excess_stock_count"], self.baseline_excess_all + 3)

    def test_12_read_only_invariance(self):
        """Ensure no records were modified or added to database during calculations."""
        inv_count = self.db.inventory.count_documents({})
        self.assertEqual(inv_count, self.baseline_inv_count + 4)
        for doc in self.db.inventory.find({"sku": {"$in": self.test_skus}}):
            self.assertNotIn("is_excess", doc, "DB document must NOT store derived is_excess field!")


if __name__ == "__main__":
    unittest.main()
