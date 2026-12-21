"""
Test Suite: Task 3 - Purchase Order to Goods Receipt Integration
Runs strictly in isolated database: 'fashion_inventory_test'.
Verifies:
1. Approved purchase orders are eligible for goods receipt.
2. Draft, Pending Approval, Rejected, or Cancelled POs are strictly ineligible.
3. Partial goods receipt updates PO items and transitions PO to 'Partially Received'.
4. Full goods receipt transitions PO to 'Received'.
5. Received quantities are validated against remaining order quantities.
6. Warehouse inventory quantity_on_hand is incremented; reserved_quantity is preserved.
7. Audit transaction 'Goods Receipt' is logged.
8. Complete test isolation and clean teardown.
"""

import os
import sys
import unittest
import json
import datetime
from dotenv import load_dotenv

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Enforce isolated test database
os.environ["MONGODB_DB"] = "fashion_inventory_test"

from app import app, get_database
from auth import generate_access_token, create_user_account, ensure_auth_indexes
from db import (
    ensure_supplier_indexes,
    ensure_po_indexes,
    ensure_gr_indexes
)


class POToGoodsReceiptIntegrationTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = app
        cls.client = app.test_client()
        cls.db = get_database()

        if cls.db is None or cls.db.name != "fashion_inventory_test":
            raise RuntimeError(f"FATAL SAFETY ABORT: Connected to '{cls.db.name if cls.db else None}'. Expected 'fashion_inventory_test'.")

        cls.test_sku = "URB-SHIRT-TEST-01"
        cls.supplier_id = "SUP-POGR-01"
        cls.test_usernames = ["po_gr_admin", "po_gr_wh_mgr"]
        cls.test_po_ids = [f"PO-ELIG-{i}" for i in range(5)] + ["PO-POGR-PARTIAL-01"]

        # Clean only this suite's fixture records (never drop shared test database)
        cls.clean_test_records()

        ensure_auth_indexes(cls.db)
        ensure_supplier_indexes(cls.db)
        ensure_po_indexes(cls.db)
        ensure_gr_indexes(cls.db)

        # Seed minimal fixtures
        cls.seed_fixtures()

    @classmethod
    def clean_test_records(cls):
        if cls.db is not None and cls.db.name == "fashion_inventory_test":
            gr_ids = [
                g["goods_receipt_id"]
                for g in cls.db.goods_receipts.find({"purchase_order_id": {"$in": cls.test_po_ids}}, {"goods_receipt_id": 1})
            ]
            cls.db.goods_receipts.delete_many({"purchase_order_id": {"$in": cls.test_po_ids}})
            cls.db.transactions.delete_many({
                "$or": [{"sku": cls.test_sku}, {"reference_id": {"$in": gr_ids + cls.test_po_ids}}]
            })
            cls.db.purchase_orders.delete_many({"purchase_order_id": {"$in": cls.test_po_ids}})
            cls.db.suppliers.delete_many({"supplier_id": cls.supplier_id})
            cls.db.inventory.delete_many({"sku": cls.test_sku})
            cls.db.low_stock.delete_many({"sku": cls.test_sku})
            cls.db.products.delete_many({"sku": cls.test_sku})
            cls.db.users.delete_many({"username": {"$in": cls.test_usernames}})

    @classmethod
    def seed_fixtures(cls):
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        # 1. Warehouse Location (idempotent upsert)
        cls.db.locations.update_one(
            {"location_id": "WH01"},
            {"$set": {
                "location_id": "WH01",
                "location_name": "Central Warehouse",
                "name": "Central Warehouse",
                "location_type": "Warehouse",
                "type": "Warehouse",
                "city": "Bengaluru",
                "status": "active"
            }},
            upsert=True
        )

        # 2. Product and Inventory Record
        cls.test_sku = "URB-SHIRT-TEST-01"
        cls.db.products.insert_one({
            "sku": cls.test_sku,
            "product_name": "Urban Classic Shirt",
            "category": "Apparel",
            "sizes": ["M", "L"],
            "colors": ["Navy"],
            "retail_price": 1200.0
        })

        cls.db.inventory.insert_one({
            "sku": cls.test_sku,
            "location_id": "WH01",
            "location_name": "Central Warehouse",
            "quantity_on_hand": 100,
            "reserved_quantity": 10,
            "reorder_level": 20,
            "last_updated": now_iso
        })

        # 3. Users: Admin and Warehouse Manager
        cls.admin_user = create_user_account(
            cls.db,
            username="po_gr_admin",
            plain_password="Password@123",
            role="Admin",
            full_name="PO GR Admin",
            email="pogr_admin@atelier.ims",
            facility_id="all"
        )
        cls.admin_token = generate_access_token(cls.admin_user)

        cls.wh_user = create_user_account(
            cls.db,
            username="po_gr_wh_mgr",
            plain_password="Password@123",
            role="Warehouse Manager",
            full_name="PO GR WH Manager",
            email="pogr_wh@atelier.ims",
            facility_id="WH01"
        )
        cls.wh_token = generate_access_token(cls.wh_user)

        # 4. Active Supplier
        cls.supplier_id = "SUP-POGR-01"
        cls.db.suppliers.insert_one({
            "supplier_id": cls.supplier_id,
            "supplier_name": "Loom & Craft Fabrics",
            "contact_person": "Sunil Nair",
            "email": "sunil@loomcraft.in",
            "phone": "+91 98450 11223",
            "address": "Peenya Industrial Area",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pincode": "560058",
            "status": "Active",
            "created_at": now_iso
        })

    @classmethod
    def tearDownClass(cls):
        cls.clean_test_records()

    def test_01_only_approved_pos_are_eligible_for_receipt(self):
        """Verify that only Approved and Partially Received POs appear in eligible POs."""
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        # Create POs in different statuses
        statuses = ["Draft", "Pending Approval", "Approved", "Rejected", "Cancelled"]
        for idx, st in enumerate(statuses):
            self.db.purchase_orders.insert_one({
                "purchase_order_id": f"PO-ELIG-{idx}",
                "supplier_id": self.supplier_id,
                "supplier_name": "Loom & Craft Fabrics",
                "destination_location_id": "WH01",
                "destination_location_name": "Central Warehouse",
                "status": st,
                "items": [{
                    "sku": self.test_sku,
                    "quantity": 25,
                    "received_quantity": 0,
                    "unit_price": 500.0,
                    "line_total": 12500.0
                }],
                "total_amount": 14750.0,
                "created_at": now_iso
            })

        # Fetch eligible POs
        res = self.client.get("/api/goods-receipts/eligible-pos", headers={"Authorization": f"Bearer {self.wh_token}"})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        eligible_ids = [p["purchase_order_id"] for p in data["purchase_orders"]]

        self.assertIn("PO-ELIG-2", eligible_ids)  # Approved
        self.assertNotIn("PO-ELIG-0", eligible_ids)  # Draft
        self.assertNotIn("PO-ELIG-1", eligible_ids)  # Pending Approval
        self.assertNotIn("PO-ELIG-3", eligible_ids)  # Rejected
        self.assertNotIn("PO-ELIG-4", eligible_ids)  # Cancelled

    def test_02_partial_goods_receipt_workflow_and_stock_increment(self):
        """Process partial receipt against Approved PO: stock increments, reserved intact, PO transitions to Partially Received."""
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        po_id = "PO-POGR-PARTIAL-01"

        self.db.purchase_orders.insert_one({
            "purchase_order_id": po_id,
            "supplier_id": self.supplier_id,
            "supplier_name": "Loom & Craft Fabrics",
            "destination_location_id": "WH01",
            "destination_location_name": "Central Warehouse",
            "status": "Approved",
            "items": [{
                "sku": self.test_sku,
                "product_name": "Urban Classic Shirt",
                "quantity": 40,
                "received_quantity": 0,
                "unit_price": 500.0,
                "line_total": 20000.0
            }],
            "subtotal": 20000.0,
            "tax_amount": 3600.0,
            "total_amount": 23600.0,
            "created_at": now_iso
        })

        initial_inv = self.db.inventory.find_one({"sku": self.test_sku, "location_id": "WH01"})
        initial_qoh = initial_inv["quantity_on_hand"]
        initial_res = initial_inv["reserved_quantity"]

        # Receive partial quantity: 15 out of 40
        gr_payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [
                {
                    "sku": self.test_sku,
                    "received_quantity": 15
                }
            ],
            "notes": "First partial shipment received"
        }

        res = self.client.post(
            "/api/goods-receipts",
            headers={"Authorization": f"Bearer {self.wh_token}"},
            data=json.dumps(gr_payload),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 201)
        res_data = res.get_json()
        self.assertTrue(res_data["success"])
        self.assertEqual(res_data["purchase_order_status"], "Partially Received")

        # Verify inventory: QOH increased by exactly 15; reserved_quantity unchanged
        updated_inv = self.db.inventory.find_one({"sku": self.test_sku, "location_id": "WH01"})
        self.assertEqual(updated_inv["quantity_on_hand"], initial_qoh + 15)
        self.assertEqual(updated_inv["reserved_quantity"], initial_res)

        # Verify transaction log
        txn = self.db.transactions.find_one({"reference_id": res_data["goods_receipt"]["goods_receipt_id"]})
        self.assertIsNotNone(txn)
        self.assertEqual(txn["transaction_type"], "Goods Receipt")
        self.assertEqual(txn["quantity_change"], 15)

    def test_03_over_receipt_rejection(self):
        """Rejects receiving quantities greater than outstanding order quantity."""
        po_id = "PO-POGR-PARTIAL-01"  # has 15 received, 25 outstanding

        bad_payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [
                {
                    "sku": self.test_sku,
                    "received_quantity": 30  # 30 > 25 outstanding!
                }
            ]
        }

        res = self.client.post(
            "/api/goods-receipts",
            headers={"Authorization": f"Bearer {self.wh_token}"},
            data=json.dumps(bad_payload),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("exceeds outstanding quantity", res.get_json()["message"])

    def test_04_full_receipt_transitions_po_to_received(self):
        """Receiving remaining outstanding quantity transitions PO status to 'Received'."""
        po_id = "PO-POGR-PARTIAL-01"  # has 25 outstanding

        full_payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [
                {
                    "sku": self.test_sku,
                    "received_quantity": 25  # remaining outstanding
                }
            ],
            "notes": "Final balance received"
        }

        res = self.client.post(
            "/api/goods-receipts",
            headers={"Authorization": f"Bearer {self.wh_token}"},
            data=json.dumps(full_payload),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 201)
        res_data = res.get_json()
        self.assertEqual(res_data["purchase_order_status"], "Received")

        # Verify PO in database
        updated_po = self.db.purchase_orders.find_one({"purchase_order_id": po_id})
        self.assertEqual(updated_po["status"], "Received")


if __name__ == "__main__":
    unittest.main()
