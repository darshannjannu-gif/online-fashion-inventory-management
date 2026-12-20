"""
AtelierIMS - Supplier Return Financial Credit Integration Test Suite (Task 2)
Tests the complete financial credit lifecycle for supplier returns:
1. Dispatched return generates supplier credit and updates linked invoice atomically.
2. Duplicate dispatch and duplicate credit creation are rejected.
3. Return dispatched BEFORE invoice creation creates Unallocated credit.
4. Subsequent invoice creation automatically consumes and links unallocated credits.
5. Payments recorded on credited invoices preserve credits without double-counting.
6. Dynamic financial summary reconciles gross invoiced, paid, credited, and net outstanding.
7. Atomic rollback on dispatch failure leaves zero partial or orphaned records.

MANDATORY SAFETY GUARD:
- Strictly executes against 'fashion_inventory_test'.
- Aborts immediately if configured against any other database.
"""

import os
import sys
import unittest
import json
from datetime import datetime, timezone

# Add backend directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# STRICT SAFETY GUARD: Enforce isolated test database BEFORE importing app/db
os.environ["MONGODB_DB"] = "fashion_inventory_test"

from app import app
from db import get_database, ensure_credit_indexes
from auth import generate_access_token


class SupplierReturnCreditIntegrationTestCase(unittest.TestCase):
    """Integration test suite for Supplier Return Financial Credits."""

    @classmethod
    def setUpClass(cls):
        # STRICT SAFETY GUARD: Must be fashion_inventory_test
        db_name = os.environ.get("MONGODB_DB", "")
        if db_name != "fashion_inventory_test":
            raise RuntimeError(
                f"SAFETY ABORT: Test suite must run against 'fashion_inventory_test', but MONGODB_DB is '{db_name}'."
            )

        cls.client = app.test_client()
        cls.db = get_database()
        if cls.db is None or cls.db.name != "fashion_inventory_test":
            raise RuntimeError(f"FATAL SAFETY ABORT: Connected to '{cls.db.name if cls.db else None}'. Expected 'fashion_inventory_test'.")
        if cls.db is None or cls.db.name != "fashion_inventory_test":
            raise RuntimeError(
                f"SAFETY ABORT: Active database is '{getattr(cls.db, 'name', None)}', expected 'fashion_inventory_test'."
            )

        ensure_credit_indexes(cls.db)

        # Ensure test users exist in test database
        cls.db.users.update_one(
            {"user_id": "USR0001"},
            {"$set": {"user_id": "USR0001", "username": "Admin", "role": "Admin", "facility_id": "WH01", "status": "Active"}},
            upsert=True
        )
        cls.db.users.update_one(
            {"user_id": "USR0002"},
            {"$set": {"user_id": "USR0002", "username": "WarehouseManager", "role": "Warehouse Manager", "facility_id": "WH01", "status": "Active"}},
            upsert=True
        )
        cls.db.users.update_one(
            {"user_id": "USR0004"},
            {"$set": {"user_id": "USR0004", "username": "InventoryStaff", "role": "Inventory Staff", "facility_id": "WH01", "status": "Active"}},
            upsert=True
        )

        # Generate tokens
        cls.admin_token = generate_access_token({
            "user_id": "USR0001",
            "username": "Admin",
            "role": "Admin",
            "facility_id": "WH01"
        })
        cls.wm_token = generate_access_token({
            "user_id": "USR0002",
            "username": "WarehouseManager",
            "role": "Warehouse Manager",
            "facility_id": "WH01"
        })
        cls.staff_token = generate_access_token({
            "user_id": "USR0004",
            "username": "InventoryStaff",
            "role": "Inventory Staff",
            "facility_id": "WH01"
        })

        cls.headers_admin = {
            "Authorization": f"Bearer {cls.admin_token}",
            "Content-Type": "application/json"
        }
        cls.headers_wm = {
            "Authorization": f"Bearer {cls.wm_token}",
            "Content-Type": "application/json"
        }

        # Seed master warehouse if not exists
        cls.db.locations.update_one(
            {"location_id": "WH01"},
            {"$set": {
                "location_id": "WH01",
                "name": "Central Warehouse",
                "type": "Warehouse",
                "status": "Active"
            }},
            upsert=True
        )

    @classmethod
    def tearDownClass(cls):
        """Clean all test fixtures from fashion_inventory_test."""
        if cls.db is not None and cls.db.name == "fashion_inventory_test":
            cls.db.suppliers.delete_many({"supplier_id": {"$regex": r"^SUP_CRD_"}})
            cls.db.products.delete_many({"sku": {"$regex": r"^SKU_CRD_"}})
            cls.db.inventory.delete_many({"sku": {"$regex": r"^SKU_CRD_"}})
            cls.db.purchase_orders.delete_many({"purchase_order_id": {"$regex": r"^PO_CRD_"}})
            cls.db.goods_receipts.delete_many({"goods_receipt_id": {"$regex": r"^GR_CRD_"}})
            cls.db.supplier_invoices.delete_many({"invoice_id": {"$regex": r"^INV_CRD_"}})
            cls.db.supplier_payments.delete_many({"supplier_id": {"$regex": r"^SUP_CRD_"}})
            cls.db.supplier_credits.delete_many({"supplier_id": {"$regex": r"^SUP_CRD_"}})
            cls.db.supplier_returns.delete_many({"supplier_id": {"$regex": r"^SUP_CRD_"}})
            cls.db.supplier_return_audits.delete_many({"supplier_id": {"$regex": r"^SUP_CRD_"}})
            cls.db.transactions.delete_many({"sku": {"$regex": r"^SKU_CRD_"}})

    def setUp(self):
        # Re-verify safety guard in each test
        self.assertEqual(self.db.name, "fashion_inventory_test")

    def test_01_dispatched_return_with_existing_invoice_generates_applied_credit(self):
        """Test Case 1: Return dispatched with existing invoice creates Applied credit and reduces invoice balance."""
        sup_id = "SUP_CRD_01"
        po_id = "PO_CRD_01"
        gr_id = "GR_CRD_01"
        inv_id = "INV_CRD_01"
        ret_id = "RET_CRD_01"
        sku = "SKU_CRD_01"

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        # 1. Setup Supplier
        self.db.suppliers.insert_one({
            "supplier_id": sup_id,
            "supplier_name": "Credit Test Textiles",
            "contact_person": "Vendor Contact",
            "email": "vendor@credit.com",
            "phone": "9876543210",
            "address": "123 Mill Road",
            "city": "Mumbai",
            "state": "Maharashtra",
            "pin_code": "400001",
            "status": "Active"
        })

        # 2. Setup Product & Warehouse Inventory (QOH: 50, Reserved: 0)
        self.db.products.insert_one({
            "sku": sku,
            "product_name": "Premium Cotton Shirt",
            "unit_price": 500.0,
            "reorder_level": 10
        })
        self.db.inventory.insert_one({
            "sku": sku,
            "location_id": "WH01",
            "quantity_on_hand": 50,
            "reserved_quantity": 0,
            "last_updated": now_iso
        })

        # 3. Setup PO & GR (20 units @ ₹500 = ₹10,000)
        self.db.purchase_orders.insert_one({
            "purchase_order_id": po_id,
            "supplier_id": sup_id,
            "supplier_name": "Credit Test Textiles",
            "destination_location_id": "WH01",
            "destination_location_name": "Central Warehouse",
            "order_date": "2026-11-20",
            "status": "Approved",
            "items": [{
                "sku": sku,
                "product_name": "Premium Cotton Shirt",
                "ordered_quantity": 20,
                "received_quantity": 20,
                "unit_price": 500.0,
                "line_total": 10000.0
            }],
            "subtotal": 10000.0,
            "tax_amount": 0.0,
            "total_amount": 10000.0
        })

        self.db.goods_receipts.insert_one({
            "goods_receipt_id": gr_id,
            "purchase_order_id": po_id,
            "supplier_id": sup_id,
            "supplier_name": "Credit Test Textiles",
            "warehouse_id": "WH01",
            "warehouse_name": "Central Warehouse",
            "receipt_date": "2026-11-21",
            "received_items": [{
                "sku": sku,
                "product_name": "Premium Cotton Shirt",
                "received_quantity": 20,
                "unit_price": 500.0,
                "line_total": 10000.0
            }],
            "total_received_quantity": 20,
            "total_received_value": 10000.0
        })

        # 4. Setup Invoice (Total ₹10,000, Paid: ₹0, Outstanding: ₹10,000)
        self.db.supplier_invoices.insert_one({
            "invoice_id": inv_id,
            "supplier_invoice_number": "BILL-CRD-01",
            "supplier_id": sup_id,
            "supplier_name": "Credit Test Textiles",
            "purchase_order_id": po_id,
            "goods_receipt_ids": [gr_id],
            "warehouse_id": "WH01",
            "warehouse_name": "Central Warehouse",
            "invoice_date": "2026-11-21",
            "due_date": "2026-12-21",
            "items": [{
                "sku": sku,
                "product_name": "Premium Cotton Shirt",
                "quantity": 20,
                "unit_price": 500.0,
                "line_total": 10000.0
            }],
            "subtotal": 10000.0,
            "tax_amount": 0.0,
            "discount_amount": 0.0,
            "total_amount": 10000.0,
            "paid_amount": 0.0,
            "credit_amount": 0.0,
            "credit_ids": [],
            "outstanding_amount": 10000.0,
            "payment_status": "Unpaid",
            "created_at": now_iso
        })

        # 5. Setup Supplier Return for 6 units (6 * ₹500 = ₹3,000) in Approved status
        self.db.supplier_returns.insert_one({
            "return_id": ret_id,
            "supplier_id": sup_id,
            "supplier_name": "Credit Test Textiles",
            "purchase_order_id": po_id,
            "goods_receipt_id": gr_id,
            "warehouse_id": "WH01",
            "warehouse_name": "Central Warehouse",
            "items": [{
                "sku": sku,
                "product_name": "Premium Cotton Shirt",
                "return_quantity": 6,
                "unit_price": 500.0,
                "line_total": 3000.0
            }],
            "total_quantity": 6,
            "total_amount": 3000.0,
            "return_reason": "Defective Fabric",
            "status": "Approved",
            "created_by": "USR0001",
            "created_by_name": "Admin",
            "created_at": now_iso
        })

        # 6. Dispatch the return via API
        resp = self.client.post(
            f"/api/supplier-returns/{ret_id}/dispatch",
            headers=self.headers_wm
        )
        self.assertEqual(resp.status_code, 200, resp.get_json())
        data = resp.get_json()
        self.assertTrue(data.get("success"))

        # Verify Return Status & Credit Fields
        updated_ret = self.db.supplier_returns.find_one({"return_id": ret_id})
        self.assertEqual(updated_ret["status"], "Dispatched")
        self.assertIsNotNone(updated_ret.get("credit_id"))
        self.assertEqual(updated_ret.get("credit_amount"), 3000.0)
        self.assertEqual(updated_ret.get("credit_status"), "Applied")

        credit_id = updated_ret["credit_id"]

        # Verify Supplier Credit Document in db.supplier_credits
        credit_doc = self.db.supplier_credits.find_one({"credit_id": credit_id})
        self.assertIsNotNone(credit_doc)
        self.assertEqual(credit_doc["return_id"], ret_id)
        self.assertEqual(credit_doc["supplier_id"], sup_id)
        self.assertEqual(credit_doc["invoice_id"], inv_id)
        self.assertEqual(credit_doc["credit_amount"], 3000.0)
        self.assertEqual(credit_doc["status"], "Applied")

        # Verify Inventory Reduced by 6 (50 -> 44)
        inv_record = self.db.inventory.find_one({"sku": sku, "location_id": "WH01"})
        self.assertEqual(inv_record["quantity_on_hand"], 44)
        self.assertEqual(inv_record["reserved_quantity"], 0)

        # Verify Invoice Balance Updated:
        # Total: ₹10,000, Paid: ₹0, Credit: ₹3,000 -> Outstanding: ₹7,000, Status: Partially Paid
        updated_inv = self.db.supplier_invoices.find_one({"invoice_id": inv_id})
        self.assertEqual(updated_inv["credit_amount"], 3000.0)
        self.assertIn(credit_id, updated_inv["credit_ids"])
        self.assertEqual(updated_inv["outstanding_amount"], 7000.0)
        self.assertEqual(updated_inv["payment_status"], "Partially Paid")

    def test_02_duplicate_dispatch_and_duplicate_credit_prevention(self):
        """Test Case 2: Attempting to dispatch an already dispatched return returns 409 Conflict."""
        ret_id = "RET_CRD_01"
        resp = self.client.post(
            f"/api/supplier-returns/{ret_id}/dispatch",
            headers=self.headers_wm
        )
        self.assertEqual(resp.status_code, 409)

        # Direct duplicate credit insertion fails due to unique return_id index
        with self.assertRaises(Exception):
            self.db.supplier_credits.insert_one({
                "credit_id": "CRD_DUPLICATE",
                "return_id": ret_id,
                "supplier_id": "SUP_CRD_01",
                "credit_amount": 3000.0,
                "status": "Applied"
            })

    def test_03_return_dispatched_without_invoice_creates_unallocated_credit(self):
        """Test Case 3: Return dispatched before invoice exists creates Unallocated credit."""
        sup_id = "SUP_CRD_02"
        po_id = "PO_CRD_02"
        gr_id = "GR_CRD_02"
        ret_id = "RET_CRD_02"
        sku = "SKU_CRD_02"
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        # Setup Supplier & Inventory
        self.db.suppliers.insert_one({
            "supplier_id": sup_id,
            "supplier_name": "Pre-Invoice Vendor",
            "contact_person": "Contact Two",
            "email": "vendor2@credit.com",
            "phone": "9876543211",
            "address": "456 Silk Lane",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pin_code": "560001",
            "status": "Active"
        })
        self.db.products.insert_one({
            "sku": sku,
            "product_name": "Silk Scarf",
            "unit_price": 400.0,
            "reorder_level": 5
        })
        self.db.inventory.insert_one({
            "sku": sku,
            "location_id": "WH01",
            "quantity_on_hand": 30,
            "reserved_quantity": 0,
            "last_updated": now_iso
        })

        # Setup PO & GR (10 units @ ₹400 = ₹4,000)
        self.db.purchase_orders.insert_one({
            "purchase_order_id": po_id,
            "supplier_id": sup_id,
            "supplier_name": "Pre-Invoice Vendor",
            "destination_location_id": "WH01",
            "destination_location_name": "Central Warehouse",
            "order_date": "2026-11-20",
            "status": "Approved",
            "items": [{
                "sku": sku,
                "product_name": "Silk Scarf",
                "ordered_quantity": 10,
                "received_quantity": 10,
                "unit_price": 400.0,
                "line_total": 4000.0
            }],
            "total_amount": 4000.0
        })

        self.db.goods_receipts.insert_one({
            "goods_receipt_id": gr_id,
            "purchase_order_id": po_id,
            "supplier_id": sup_id,
            "supplier_name": "Pre-Invoice Vendor",
            "warehouse_id": "WH01",
            "warehouse_name": "Central Warehouse",
            "receipt_date": "2026-11-21",
            "received_items": [{
                "sku": sku,
                "product_name": "Silk Scarf",
                "received_quantity": 10,
                "unit_price": 400.0,
                "line_total": 4000.0
            }],
            "total_received_quantity": 10
        })

        # Return for 3 units (3 * ₹400 = ₹1,200) - NO invoice created yet!
        self.db.supplier_returns.insert_one({
            "return_id": ret_id,
            "supplier_id": sup_id,
            "supplier_name": "Pre-Invoice Vendor",
            "purchase_order_id": po_id,
            "goods_receipt_id": gr_id,
            "warehouse_id": "WH01",
            "warehouse_name": "Central Warehouse",
            "items": [{
                "sku": sku,
                "product_name": "Silk Scarf",
                "return_quantity": 3,
                "unit_price": 400.0,
                "line_total": 1200.0
            }],
            "total_quantity": 3,
            "total_amount": 1200.0,
            "return_reason": "Damaged Hem",
            "status": "Approved",
            "created_by": "USR0001",
            "created_by_name": "Admin",
            "created_at": now_iso
        })

        # Dispatch return
        resp = self.client.post(
            f"/api/supplier-returns/{ret_id}/dispatch",
            headers=self.headers_wm
        )
        self.assertEqual(resp.status_code, 200, resp.get_json())

        # Verify Credit is Unallocated
        updated_ret = self.db.supplier_returns.find_one({"return_id": ret_id})
        self.assertEqual(updated_ret["credit_status"], "Unallocated")
        credit_id = updated_ret["credit_id"]

        credit_doc = self.db.supplier_credits.find_one({"credit_id": credit_id})
        self.assertEqual(credit_doc["status"], "Unallocated")
        self.assertIsNone(credit_doc["invoice_id"])
        self.assertEqual(credit_doc["credit_amount"], 1200.0)

        # 7. Now create the invoice for this PO via API
        # Invoice should automatically absorb the unallocated ₹1,200 credit!
        inv_payload = {
            "supplier_id": sup_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": "BILL-CRD-02",
            "invoice_date": "2026-11-22",
            "due_date": "2026-12-22",
            "goods_receipt_ids": [gr_id],
            "items": [{
                "sku": sku,
                "quantity": 10,
                "unit_price": 400.0
            }],
            "tax_amount": 0.0,
            "discount_amount": 0.0
        }
        inv_resp = self.client.post(
            "/api/supplier-invoices",
            headers=self.headers_admin,
            data=json.dumps(inv_payload)
        )
        self.assertEqual(inv_resp.status_code, 201, inv_resp.get_json())
        new_inv = inv_resp.get_json()["invoice"]

        # Total is ₹4,000, absorbed credit is ₹1,200 -> initial outstanding is ₹2,800
        self.assertEqual(new_inv["total_amount"], 4000.0)
        self.assertEqual(new_inv["credit_amount"], 1200.0)
        self.assertIn(credit_id, new_inv["credit_ids"])
        self.assertEqual(new_inv["outstanding_amount"], 2800.0)
        self.assertEqual(new_inv["payment_status"], "Partially Paid")

        # Credit document status is now Applied
        reloaded_credit = self.db.supplier_credits.find_one({"credit_id": credit_id})
        self.assertEqual(reloaded_credit["status"], "Applied")
        self.assertEqual(reloaded_credit["invoice_id"], new_inv["invoice_id"])

    def test_04_payment_on_credited_invoice_prevents_double_counting(self):
        """Test Case 4: Recording payment on an invoice with credits respects existing credits."""
        inv_id = "INV_CRD_01"  # Total 10000, Credit 3000, Outstanding 7000

        # Attempt to pay more than outstanding (e.g. ₹8,000) -> Rejected
        overpay_resp = self.client.post(
            "/api/supplier-payments",
            headers=self.headers_admin,
            data=json.dumps({
                "invoice_id": inv_id,
                "amount": 8000.0,
                "payment_method": "Bank Transfer"
            })
        )
        self.assertEqual(overpay_resp.status_code, 400)

        # Pay partial amount: ₹5,000
        pay_resp1 = self.client.post(
            "/api/supplier-payments",
            headers=self.headers_admin,
            data=json.dumps({
                "invoice_id": inv_id,
                "amount": 5000.0,
                "payment_method": "Bank Transfer",
                "reference_number": "TXN_REF_01"
            })
        )
        self.assertEqual(pay_resp1.status_code, 201)

        inv_after_pay1 = self.db.supplier_invoices.find_one({"invoice_id": inv_id})
        self.assertEqual(inv_after_pay1["paid_amount"], 5000.0)
        self.assertEqual(inv_after_pay1["credit_amount"], 3000.0)
        self.assertEqual(inv_after_pay1["outstanding_amount"], 2000.0)
        self.assertEqual(inv_after_pay1["payment_status"], "Partially Paid")

        # Pay remaining amount: ₹2,000
        pay_resp2 = self.client.post(
            "/api/supplier-payments",
            headers=self.headers_admin,
            data=json.dumps({
                "invoice_id": inv_id,
                "amount": 2000.0,
                "payment_method": "Bank Transfer",
                "reference_number": "TXN_REF_02"
            })
        )
        self.assertEqual(pay_resp2.status_code, 201)

        inv_after_pay2 = self.db.supplier_invoices.find_one({"invoice_id": inv_id})
        self.assertEqual(inv_after_pay2["paid_amount"], 7000.0)
        self.assertEqual(inv_after_pay2["credit_amount"], 3000.0)
        self.assertEqual(inv_after_pay2["outstanding_amount"], 0.0)
        self.assertEqual(inv_after_pay2["payment_status"], "Paid")

    def test_05_supplier_financial_summary_reconciles_credits(self):
        """Test Case 5: Financial summary endpoints deduct credits from total outstanding payables."""
        # Query supplier financial summary for SUP_CRD_01
        resp = self.client.get(
            "/api/suppliers/SUP_CRD_01/financial-summary",
            headers=self.headers_wm
        )
        self.assertEqual(resp.status_code, 200)
        fin = resp.get_json()

        self.assertEqual(fin["total_invoiced_amount"], 10000.0)
        self.assertEqual(fin["total_paid_amount"], 7000.0)
        self.assertEqual(fin["total_credited_amount"], 3000.0)
        self.assertEqual(fin["total_outstanding_amount"], 0.0)
        self.assertEqual(fin["paid_invoices_count"], 1)

        # Query global supplier credits listing
        crd_resp = self.client.get(
            "/api/supplier-credits?supplier_id=SUP_CRD_01",
            headers=self.headers_wm
        )
        self.assertEqual(crd_resp.status_code, 200)
        crd_data = crd_resp.get_json()
        self.assertEqual(crd_data["count"], 1)
        self.assertEqual(crd_data["credits"][0]["credit_amount"], 3000.0)
        self.assertEqual(crd_data["credits"][0]["status"], "Applied")

    def test_06_insufficient_stock_dispatch_rolls_back_cleanly(self):
        """Test Case 6: If available stock is insufficient at dispatch time, zero credits and zero transactions are generated."""
        sup_id = "SUP_CRD_03"
        po_id = "PO_CRD_03"
        gr_id = "GR_CRD_03"
        ret_id = "RET_CRD_03"
        sku = "SKU_CRD_03"
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        self.db.suppliers.insert_one({
            "supplier_id": sup_id,
            "supplier_name": "Rollback Vendor",
            "contact_person": "Vendor 3",
            "email": "vendor3@credit.com",
            "phone": "9876543212",
            "address": "789 Cotton Lane",
            "city": "Ahmedabad",
            "state": "Gujarat",
            "pin_code": "380001",
            "status": "Active"
        })
        self.db.products.insert_one({
            "sku": sku,
            "product_name": "Linen Trousers",
            "unit_price": 600.0,
            "reorder_level": 5
        })
        # QOH is only 2 units, but return requires 5!
        self.db.inventory.insert_one({
            "sku": sku,
            "location_id": "WH01",
            "quantity_on_hand": 2,
            "reserved_quantity": 0,
            "last_updated": now_iso
        })
        self.db.goods_receipts.insert_one({
            "goods_receipt_id": gr_id,
            "purchase_order_id": po_id,
            "supplier_id": sup_id,
            "supplier_name": "Rollback Vendor",
            "warehouse_id": "WH01",
            "warehouse_name": "Central Warehouse",
            "receipt_date": "2026-11-21",
            "received_items": [{
                "sku": sku,
                "product_name": "Linen Trousers",
                "received_quantity": 10,
                "unit_price": 600.0,
                "line_total": 6000.0
            }],
            "total_received_quantity": 10
        })
        self.db.supplier_returns.insert_one({
            "return_id": ret_id,
            "supplier_id": sup_id,
            "supplier_name": "Rollback Vendor",
            "purchase_order_id": po_id,
            "goods_receipt_id": gr_id,
            "warehouse_id": "WH01",
            "warehouse_name": "Central Warehouse",
            "items": [{
                "sku": sku,
                "product_name": "Linen Trousers",
                "return_quantity": 5,
                "unit_price": 600.0,
                "line_total": 3000.0
            }],
            "total_quantity": 5,
            "total_amount": 3000.0,
            "return_reason": "Fabric Defect",
            "status": "Approved",
            "created_by": "USR0001",
            "created_by_name": "Admin",
            "created_at": now_iso
        })

        resp = self.client.post(
            f"/api/supplier-returns/{ret_id}/dispatch",
            headers=self.headers_wm
        )
        self.assertEqual(resp.status_code, 400)

        # Verify Return status unchanged
        ret_doc = self.db.supplier_returns.find_one({"return_id": ret_id})
        self.assertEqual(ret_doc["status"], "Approved")
        self.assertIsNone(ret_doc.get("credit_id"))

        # Verify 0 credit records inserted
        self.assertEqual(self.db.supplier_credits.count_documents({"return_id": ret_id}), 0)

        # Verify inventory unchanged at 2
        inv_doc = self.db.inventory.find_one({"sku": sku, "location_id": "WH01"})
        self.assertEqual(inv_doc["quantity_on_hand"], 2)


if __name__ == "__main__":
    unittest.main()
