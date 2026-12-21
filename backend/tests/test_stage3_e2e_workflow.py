"""
E5.5.4 Stage 3: Supplier Returns End-to-End Workflow Testing
STRICT ISOLATION PROTOCOL:
- Enforces database name: 'fashion_inventory_test'
- Aborts immediately if connected to production 'fashion_inventory'
- Tests complete lifecycle, inventory decrements, transaction logs, audit trails, RBAC, and error guards
- Cleans up and drops 'fashion_inventory_test' upon completion
"""

import os
import sys
import datetime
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
from db import (
    ensure_supplier_indexes,
    ensure_po_indexes,
    ensure_gr_indexes,
    ensure_return_indexes,
    ensure_return_audit_indexes
)


class Stage3SupplierReturnsE2ETestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = app
        cls.client = app.test_client()
        cls.db = get_database()

        # ---------------------------------------------------------
        # STRICT DATABASE NAME SAFETY GUARD
        # ---------------------------------------------------------
        if cls.db is None:
            raise RuntimeError("Database connection unavailable for E2E tests.")

        if cls.db.name != "fashion_inventory_test":
            raise RuntimeError(
                f"FATAL SAFETY ABORT: Database name is '{cls.db.name}'. "
                f"Expected exactly 'fashion_inventory_test'. Halting all execution!"
            )

        if cls.db.name == "fashion_inventory":
            raise RuntimeError("FATAL SAFETY ABORT: Connected to production database! Halting!")

        print(f"\n[SAFETY GUARD CONFIRMED] Connected strictly to isolated test database: '{cls.db.name}'")

        cls.sku_1 = "URB-001-BLA-S"
        cls.sku_2 = "URB-001-BLA-M"
        cls.supplier_id = "SUP-TEST-E2E-01"
        cls.po_id = "PO-TEST-E2E-01"
        cls.gr_id = "GR-TEST-E2E-01"
        cls.test_usernames = ["e2e_admin", "e2e_wh_mgr_wh01", "e2e_store_mgr", "e2e_staff"]

        # Clean only this suite's fixture records (never drop shared test database)
        cls.clean_test_records()

        # Create indexes
        ensure_auth_indexes(cls.db)
        ensure_supplier_indexes(cls.db)
        ensure_po_indexes(cls.db)
        ensure_gr_indexes(cls.db)
        ensure_return_indexes(cls.db)
        ensure_return_audit_indexes(cls.db)

        # Seed minimum test fixtures
        cls.seed_test_fixtures()

    @classmethod
    def clean_test_records(cls):
        if cls.db is not None and cls.db.name == "fashion_inventory_test":
            ret_ids = [
                r["return_id"]
                for r in cls.db.supplier_returns.find({"supplier_id": cls.supplier_id}, {"return_id": 1})
            ]
            cls.db.supplier_return_audits.delete_many({
                "$or": [{"supplier_id": cls.supplier_id}, {"return_id": {"$in": ret_ids}}]
            })
            cls.db.supplier_credits.delete_many({
                "$or": [{"supplier_id": cls.supplier_id}, {"return_id": {"$in": ret_ids}}]
            })
            cls.db.supplier_returns.delete_many({"supplier_id": cls.supplier_id})
            cls.db.goods_receipts.delete_many({"goods_receipt_id": cls.gr_id})
            cls.db.purchase_orders.delete_many({"purchase_order_id": cls.po_id})
            cls.db.suppliers.delete_many({"supplier_id": cls.supplier_id})
            cls.db.transactions.delete_many({
                "$or": [
                    {"sku": {"$in": [cls.sku_1, cls.sku_2]}},
                    {"reference_id": {"$in": ret_ids + [cls.po_id, cls.gr_id]}}
                ]
            })
            cls.db.inventory.delete_many({"sku": {"$in": [cls.sku_1, cls.sku_2]}})
            cls.db.low_stock.delete_many({"sku": {"$in": [cls.sku_1, cls.sku_2]}})
            cls.db.products.delete_many({"sku": {"$in": [cls.sku_1, cls.sku_2]}})
            cls.db.users.delete_many({"username": {"$in": cls.test_usernames}})

    @classmethod
    def seed_test_fixtures(cls):
        """Seed minimal locations, products, inventory, users, supplier, PO, and GR."""
        # 1. Location WH01 (idempotent upsert)
        cls.db.locations.update_one(
            {"location_id": "WH01"},
            {"$set": {
                "location_id": "WH01",
                "location_name": "Central Warehouse",
                "name": "Central Warehouse",
                "code": "WH01",
                "location_type": "Warehouse",
                "type": "Warehouse",
                "city": "Bengaluru",
                "status": "active"
            }},
            upsert=True
        )

        # 2. Products
        cls.sku_1 = "URB-001-BLA-S"
        cls.sku_2 = "URB-001-BLA-M"

        cls.db.products.insert_many([
            {
                "sku": cls.sku_1,
                "product_name": "Urban Classic Cotton Shirt",
                "category": "Apparel",
                "brand": "Atelier",
                "size": "S",
                "colour": "Black",
                "retail_price": 1200.0,
                "cost_price": 500.0,
                "min_safety_stock": 10,
                "status": "Active"
            },
            {
                "sku": cls.sku_2,
                "product_name": "Urban Classic Cotton Shirt",
                "category": "Apparel",
                "brand": "Atelier",
                "size": "M",
                "colour": "Black",
                "retail_price": 1200.0,
                "cost_price": 600.0,
                "min_safety_stock": 10,
                "status": "Active"
            }
        ])

        # 3. Baseline Inventory
        cls.db.inventory.insert_many([
            {
                "sku": cls.sku_1,
                "location_id": "WH01",
                "quantity_on_hand": 50,
                "reserved_quantity": 5,
                "available_quantity": 45,
                "reorder_level": 15
            },
            {
                "sku": cls.sku_2,
                "location_id": "WH01",
                "quantity_on_hand": 40,
                "reserved_quantity": 2,
                "available_quantity": 38,
                "reorder_level": 15
            }
        ])

        # 4. Users (Admin, WH Mgr for WH01, WH Mgr for WH02, Store Mgr, Staff)
        cls.admin_user = create_user_account(
            cls.db,
            username="e2e_admin",
            plain_password="Password@123",
            role="Admin",
            full_name="E2E Admin User",
            email="admin_e2e@atelier.ims",
            facility_id="all"
        )
        cls.wh_mgr_wh01 = create_user_account(
            cls.db,
            username="e2e_wh_mgr_wh01",
            plain_password="Password@123",
            role="Warehouse Manager",
            full_name="WH01 Manager",
            email="wh01_e2e@atelier.ims",
            facility_id="WH01"
        )
        cls.store_mgr = create_user_account(
            cls.db,
            username="e2e_store_mgr",
            plain_password="Password@123",
            role="Store Manager",
            full_name="Store Manager",
            email="store_e2e@atelier.ims",
            facility_id="ST01"
        )
        cls.store_staff = create_user_account(
            cls.db,
            username="e2e_staff",
            plain_password="Password@123",
            role="Store Staff",
            full_name="Store Staff",
            email="staff_e2e@atelier.ims",
            facility_id="ST01"
        )

        cls.admin_token = generate_access_token(cls.admin_user)
        cls.wh_mgr_wh01_token = generate_access_token(cls.wh_mgr_wh01)
        cls.store_mgr_token = generate_access_token(cls.store_mgr)
        cls.store_staff_token = generate_access_token(cls.store_staff)

        # 5. Supplier
        cls.supplier_id = "SUP-TEST-E2E-01"
        cls.db.suppliers.insert_one({
            "supplier_id": cls.supplier_id,
            "supplier_name": "Loom & Thread Co.",
            "contact_person": "Vikram Seth",
            "email": "contact@loomthread.com",
            "phone": "+91-9876543210",
            "status": "Active",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

        # 6. Purchase Order
        cls.po_id = "PO-TEST-E2E-01"
        cls.db.purchase_orders.insert_one({
            "purchase_order_id": cls.po_id,
            "supplier_id": cls.supplier_id,
            "supplier_name": "Loom & Thread Co.",
            "destination_location_id": "WH01",
            "status": "Approved",
            "items": [
                {
                    "sku": cls.sku_1,
                    "product_name": "Urban Classic Cotton Shirt",
                    "size": "S",
                    "colour": "Black",
                    "quantity": 20,
                    "unit_price": 500.0,
                    "line_total": 10000.0
                },
                {
                    "sku": cls.sku_2,
                    "product_name": "Urban Classic Cotton Shirt",
                    "size": "M",
                    "colour": "Black",
                    "quantity": 15,
                    "unit_price": 600.0,
                    "line_total": 9000.0
                }
            ],
            "total_quantity": 35,
            "total_amount": 19000.0,
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

        # 7. Goods Receipt
        cls.gr_id = "GR-TEST-E2E-01"
        cls.db.goods_receipts.insert_one({
            "goods_receipt_id": cls.gr_id,
            "purchase_order_id": cls.po_id,
            "supplier_id": cls.supplier_id,
            "supplier_name": "Loom & Thread Co.",
            "warehouse_id": "WH01",
            "warehouse_name": "Central Warehouse",
            "status": "Completed",
            "received_items": [
                {
                    "sku": cls.sku_1,
                    "product_name": "Urban Classic Cotton Shirt",
                    "size": "S",
                    "colour": "Black",
                    "received_quantity": 10,
                    "unit_price": 500.0,
                    "line_total": 5000.0
                },
                {
                    "sku": cls.sku_2,
                    "product_name": "Urban Classic Cotton Shirt",
                    "size": "M",
                    "colour": "Black",
                    "received_quantity": 8,
                    "unit_price": 600.0,
                    "line_total": 4800.0
                }
            ],
            "total_received_quantity": 18,
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

        print("[ISOLATED TEST DB] Seeded minimal baseline fixtures successfully.")

    @classmethod
    def tearDownClass(cls):
        """Clean up only this suite's fixture records (never drops shared test DB)."""
        cls.clean_test_records()

    def setUp(self):
        """Reset baseline inventory counts before every test method."""
        self.db.inventory.update_one(
            {"sku": self.sku_1, "location_id": "WH01"},
            {"$set": {"quantity_on_hand": 50, "reserved_quantity": 5}}
        )
        self.db.inventory.update_one(
            {"sku": self.sku_2, "location_id": "WH01"},
            {"$set": {"quantity_on_hand": 40, "reserved_quantity": 2}}
        )

    # =========================================================================
    # TEST 1: Full Lifecycle Workflow (Draft -> Edit -> Submit -> Approve -> Dispatch)
    # =========================================================================
    def test_01_full_lifecycle_workflow_and_inventory_decrement(self):
        """Test complete happy-path lifecycle: Draft -> Edit -> Submit -> Approve -> Dispatch."""
        # 1. Create Draft Return
        create_payload = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": self.po_id,
            "goods_receipt_id": self.gr_id,
            "items": [
                {"sku": self.sku_1, "return_quantity": 5},
                {"sku": self.sku_2, "return_quantity": 4}
            ],
            "return_reason": "Damaged Fabric / Tears",
            "notes": "E2E Lifecycle Test"
        }

        res = self.client.post(
            "/api/supplier-returns",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"},
            data=json.dumps(create_payload),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        ret = data.get("supplier_return")
        return_id = ret["return_id"]
        self.assertEqual(ret["status"], "Draft")
        self.assertEqual(ret["total_quantity"], 9)
        self.assertEqual(ret["total_amount"], 5 * 500.0 + 4 * 600.0) # 4900.0

        # Invariant check: Inventory QOH is untouched
        inv1 = self.db.inventory.find_one({"sku": self.sku_1, "location_id": "WH01"})
        inv2 = self.db.inventory.find_one({"sku": self.sku_2, "location_id": "WH01"})
        self.assertEqual(inv1["quantity_on_hand"], 50)
        self.assertEqual(inv2["quantity_on_hand"], 40)

        # 2. Retrieve Return Details
        res = self.client.get(
            f"/api/supplier-returns/{return_id}",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"}
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["supplier_return"]["return_id"], return_id)

        # 3. Edit Draft Return (modify quantities to 4 and 3)
        edit_payload = {
            "items": [
                {"sku": self.sku_1, "return_quantity": 4},
                {"sku": self.sku_2, "return_quantity": 3}
            ],
            "return_reason": "Updated: Stains / Discoloration"
        }
        res = self.client.patch(
            f"/api/supplier-returns/{return_id}",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"},
            data=json.dumps(edit_payload),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 200)
        edited_ret = res.get_json()["supplier_return"]
        self.assertEqual(edited_ret["total_quantity"], 7)
        self.assertEqual(edited_ret["total_amount"], 4 * 500.0 + 3 * 600.0) # 3800.0

        # Invariant check: Inventory is STILL untouched
        inv1 = self.db.inventory.find_one({"sku": self.sku_1, "location_id": "WH01"})
        self.assertEqual(inv1["quantity_on_hand"], 50)

        # 4. Submit for Approval
        res = self.client.post(
            f"/api/supplier-returns/{return_id}/submit",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"}
        )
        self.assertEqual(res.status_code, 200)
        submitted_ret = res.get_json()["supplier_return"]
        self.assertEqual(submitted_ret["status"], "Pending Approval")

        # Invariant check: Duplicate submit is blocked
        res_dup = self.client.post(
            f"/api/supplier-returns/{return_id}/submit",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"}
        )
        self.assertEqual(res_dup.status_code, 409)

        # Invariant check: Edit is now blocked
        res_edit_blocked = self.client.patch(
            f"/api/supplier-returns/{return_id}",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"},
            data=json.dumps({"return_reason": "Should fail"}),
            content_type="application/json"
        )
        self.assertEqual(res_edit_blocked.status_code, 400)

        # 5. Approve Return
        res = self.client.post(
            f"/api/supplier-returns/{return_id}/approve",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res.status_code, 200)
        approved_ret = res.get_json()["supplier_return"]
        self.assertEqual(approved_ret["status"], "Approved")

        # Invariant check: Inventory is STILL untouched
        inv1 = self.db.inventory.find_one({"sku": self.sku_1, "location_id": "WH01"})
        inv2 = self.db.inventory.find_one({"sku": self.sku_2, "location_id": "WH01"})
        self.assertEqual(inv1["quantity_on_hand"], 50)
        self.assertEqual(inv2["quantity_on_hand"], 40)

        # 6. Dispatch Return (Only stage that reduces inventory)
        res = self.client.post(
            f"/api/supplier-returns/{return_id}/dispatch",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"}
        )
        self.assertEqual(res.status_code, 200)
        dispatched_ret = res.get_json()["supplier_return"]
        self.assertEqual(dispatched_ret["status"], "Dispatched")

        # 7. CRITICAL VERIFICATION: Warehouse stock decreases by exact dispatched quantities
        post_inv1 = self.db.inventory.find_one({"sku": self.sku_1, "location_id": "WH01"})
        post_inv2 = self.db.inventory.find_one({"sku": self.sku_2, "location_id": "WH01"})
        self.assertEqual(post_inv1["quantity_on_hand"], 50 - 4) # 46
        self.assertEqual(post_inv2["quantity_on_hand"], 40 - 3) # 37

        # 8. CRITICAL VERIFICATION: Reserved quantities remain untouched
        self.assertEqual(post_inv1["reserved_quantity"], 5)
        self.assertEqual(post_inv2["reserved_quantity"], 2)

        # 9. CRITICAL VERIFICATION: Stock Transactions created
        txns = list(self.db.transactions.find({"reference_id": return_id}))
        self.assertEqual(len(txns), 2)
        txn_map = {t["sku"]: t for t in txns}
        self.assertIn(self.sku_1, txn_map)
        self.assertIn(self.sku_2, txn_map)
        self.assertEqual(txn_map[self.sku_1]["transaction_type"], "Supplier Return")
        self.assertEqual(txn_map[self.sku_1]["quantity_change"], -4)
        self.assertEqual(txn_map[self.sku_2]["transaction_type"], "Supplier Return")
        self.assertEqual(txn_map[self.sku_2]["quantity_change"], -3)

        # 10. Audit History Timeline Check
        res_tracking = self.client.get(
            f"/api/supplier-returns/{return_id}/tracking",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"}
        )
        self.assertEqual(res_tracking.status_code, 200)
        tracking = res_tracking.get_json()["tracking"]
        self.assertEqual(tracking["status"], "Dispatched")
        events = [ev["event_type"] for ev in tracking["audit_history"]]
        self.assertIn("RETURN_CREATED", events)
        self.assertIn("RETURN_UPDATED", events)
        self.assertIn("RETURN_SUBMITTED", events)
        self.assertIn("RETURN_APPROVED", events)
        self.assertIn("RETURN_DISPATCHED", events)

        # Invariant check: Duplicate dispatch is prevented (HTTP 409 Conflict)
        res_dup_dispatch = self.client.post(
            f"/api/supplier-returns/{return_id}/dispatch",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"}
        )
        self.assertIn(res_dup_dispatch.status_code, [400, 409])

        # Restore inventory for subsequent tests
        self.db.inventory.update_one({"sku": self.sku_1, "location_id": "WH01"}, {"$set": {"quantity_on_hand": 50}})
        self.db.inventory.update_one({"sku": self.sku_2, "location_id": "WH01"}, {"$set": {"quantity_on_hand": 40}})

    # =========================================================================
    # TEST 2: Rejection Workflow
    # =========================================================================
    def test_02_rejection_workflow(self):
        """Test rejection of a Pending Approval return."""
        # Create return
        res = self.client.post(
            "/api/supplier-returns",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"},
            data=json.dumps({
                "supplier_id": self.supplier_id,
                "purchase_order_id": self.po_id,
                "goods_receipt_id": self.gr_id,
                "items": [{"sku": self.sku_1, "return_quantity": 2}],
                "return_reason": "Defective Stitching"
            }),
            content_type="application/json"
        )
        ret_id = res.get_json()["supplier_return"]["return_id"]

        # Submit
        self.client.post(
            f"/api/supplier-returns/{ret_id}/submit",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"}
        )

        # Reject without reason -> 400
        res_no_reason = self.client.post(
            f"/api/supplier-returns/{ret_id}/reject",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({}),
            content_type="application/json"
        )
        self.assertEqual(res_no_reason.status_code, 400)

        # Reject with reason -> 200
        res_reject = self.client.post(
            f"/api/supplier-returns/{ret_id}/reject",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({"rejection_reason": "Supplier agreed to credit without physical return"}),
            content_type="application/json"
        )
        self.assertEqual(res_reject.status_code, 200)
        self.assertEqual(res_reject.get_json()["supplier_return"]["status"], "Rejected")

        # Invariant check: Inventory is untouched
        inv1 = self.db.inventory.find_one({"sku": self.sku_1, "location_id": "WH01"})
        self.assertEqual(inv1["quantity_on_hand"], 50)

    # =========================================================================
    # TEST 3: Cancellation Workflow
    # =========================================================================
    def test_03_cancellation_workflow(self):
        """Test cancellation of a Draft return."""
        res = self.client.post(
            "/api/supplier-returns",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"},
            data=json.dumps({
                "supplier_id": self.supplier_id,
                "purchase_order_id": self.po_id,
                "goods_receipt_id": self.gr_id,
                "items": [{"sku": self.sku_1, "return_quantity": 1}],
                "return_reason": "Wrong Sizing Delivered"
            }),
            content_type="application/json"
        )
        ret_id = res.get_json()["supplier_return"]["return_id"]

        # Cancel Draft return
        res_cancel = self.client.post(
            f"/api/supplier-returns/{ret_id}/cancel",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"},
            data=json.dumps({"cancellation_reason": "Re-inspected: Item accepted"}),
            content_type="application/json"
        )
        self.assertEqual(res_cancel.status_code, 200)
        self.assertEqual(res_cancel.get_json()["supplier_return"]["status"], "Cancelled")

        # Invariant check: Cannot submit cancelled return
        res_sub = self.client.post(
            f"/api/supplier-returns/{ret_id}/submit",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"}
        )
        self.assertEqual(res_sub.status_code, 400)

    # =========================================================================
    # TEST 4: Cumulative Return Quantity Bounds
    # =========================================================================
    def test_04_cumulative_quantity_bounds(self):
        """Test that cumulative return quantity cannot exceed received quantity."""
        # In GR, received for sku_1 is 10.
        # Test 1 return had 4 active.
        # Attempt to create return with 15 units -> should be rejected with 400
        res = self.client.post(
            "/api/supplier-returns",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"},
            data=json.dumps({
                "supplier_id": self.supplier_id,
                "purchase_order_id": self.po_id,
                "goods_receipt_id": self.gr_id,
                "items": [{"sku": self.sku_1, "return_quantity": 15}],
                "return_reason": "Excess test"
            }),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("exceeds eligible received quantity", res.get_json()["message"])

    # =========================================================================
    # TEST 5: Insufficient Stock Protection During Dispatch
    # =========================================================================
    def test_05_insufficient_stock_dispatch_rollback(self):
        """Test that dispatch is aborted without negative stock if warehouse QOH < return quantity."""
        # Temporarily drop QOH to 1
        self.db.inventory.update_one({"sku": self.sku_2, "location_id": "WH01"}, {"$set": {"quantity_on_hand": 1}})

        # Create return for 2 units of sku_2
        res = self.client.post(
            "/api/supplier-returns",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            data=json.dumps({
                "supplier_id": self.supplier_id,
                "purchase_order_id": self.po_id,
                "goods_receipt_id": self.gr_id,
                "items": [{"sku": self.sku_2, "return_quantity": 2}],
                "return_reason": "Low stock test"
            }),
            content_type="application/json"
        )
        ret_id = res.get_json()["supplier_return"]["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers={"Authorization": f"Bearer {self.admin_token}"})

        # Attempt dispatch -> QOH is 1, return is 2 -> must be rejected
        res_disp = self.client.post(
            f"/api/supplier-returns/{ret_id}/dispatch",
            headers={"Authorization": f"Bearer {self.admin_token}"}
        )
        self.assertEqual(res_disp.status_code, 400)
        self.assertIn("Insufficient available stock", res_disp.get_json()["message"])

        # Invariant check: QOH remained exactly 1 (no negative / partial stock decrement)
        inv = self.db.inventory.find_one({"sku": self.sku_2, "location_id": "WH01"})
        self.assertEqual(inv["quantity_on_hand"], 1)

        # Restore inventory
        self.db.inventory.update_one({"sku": self.sku_2, "location_id": "WH01"}, {"$set": {"quantity_on_hand": 40}})

    # =========================================================================
    # TEST 6: RBAC and Facility Scoping
    # =========================================================================
    def test_06_rbac_and_facility_scoping(self):
        """Test role authorizations and facility scoping restrictions."""
        # Store Staff cannot create returns (HTTP 403)
        res_staff = self.client.post(
            "/api/supplier-returns",
            headers={"Authorization": f"Bearer {self.store_staff_token}"},
            data=json.dumps({
                "supplier_id": self.supplier_id,
                "purchase_order_id": self.po_id,
                "goods_receipt_id": self.gr_id,
                "items": [{"sku": self.sku_1, "return_quantity": 1}],
                "return_reason": "Unauthorized test"
            }),
            content_type="application/json"
        )
        self.assertEqual(res_staff.status_code, 403)

        # Store Manager cannot create returns (HTTP 403)
        res_mgr = self.client.post(
            "/api/supplier-returns",
            headers={"Authorization": f"Bearer {self.store_mgr_token}"},
            data=json.dumps({
                "supplier_id": self.supplier_id,
                "purchase_order_id": self.po_id,
                "goods_receipt_id": self.gr_id,
                "items": [{"sku": self.sku_1, "return_quantity": 1}],
                "return_reason": "Unauthorized test"
            }),
            content_type="application/json"
        )
        self.assertEqual(res_mgr.status_code, 403)

        # Warehouse Manager for WH01 cannot query an unauthorized facility (HTTP 403)
        res_unauthorized_facility = self.client.get(
            "/api/supplier-returns?warehouse_id=ST01",
            headers={"Authorization": f"Bearer {self.wh_mgr_wh01_token}"}
        )
        self.assertEqual(res_unauthorized_facility.status_code, 403)
        self.assertIn("Unauthorized facility", res_unauthorized_facility.get_json()["message"])


if __name__ == "__main__":
    unittest.main()
