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
from db import ensure_supplier_indexes, ensure_po_indexes, ensure_gr_indexes


class GoodsReceiptsTestCase(unittest.TestCase):
    """
    Test suite for E5.3 — Goods Receipt & Inward Stock Management:
    1. Successful full goods receipt.
    2. Successful partial goods receipt.
    3. Multiple items in one receipt.
    4. PO status changes to Partially Received.
    5. PO status changes to Received after final outstanding quantity is received.
    6. Reject receipt quantity greater than outstanding quantity (HTTP 400).
    7. Reject negative quantities (HTTP 400).
    8. Reject decimal quantities (HTTP 400).
    9. Reject receipt when all quantities are zero (HTTP 400).
    10. Reject receipt against Draft, Pending Approval, Rejected, or Cancelled PO (HTTP 400).
    11. Reject receipt against fully received PO (HTTP 400).
    12. Reject incorrect warehouse (HTTP 400).
    13. Reject Store Manager and Store Staff (HTTP 403).
    14. Verify Warehouse Manager facility scoping.
    15. Verify Admin authorization across warehouses.
    16. Verify authenticated user is recorded correctly.
    17. Verify inventory reserved_quantity remains strictly unchanged.
    18. Verify transactions are created with correct reference IDs.
    19. Verify duplicate submission does not increase inventory twice.
    20. Verify missing inventory record safety handling.
    """

    test_usernames = [
        "test_gr_admin",
        "test_gr_wh_mgr_wh01",
        "test_gr_wh_mgr_wh02",
        "test_gr_store_mgr",
        "test_gr_staff"
    ]

    test_gr_prefix = "TEST-GR-"
    test_po_prefix = "TEST-GR-PO-"
    test_sup_prefix = "TEST-GR-SUP-"
    test_sku_1 = "TEST-GR-SKU-1" # Dedicated isolated Cotton T-Shirt, S, Black
    test_sku_2 = "TEST-GR-SKU-2" # Dedicated isolated Cotton T-Shirt, M, Black

    @classmethod
    def clean_test_fixtures(cls):
        """Clean only test goods receipts, POs, suppliers, products, inventory, transactions, and users created by this suite."""
        if cls.db is not None:
            # Delete test goods receipts
            cls.db.goods_receipts.delete_many({
                "$or": [
                    {"goods_receipt_id": {"$regex": f"^{cls.test_gr_prefix}"}},
                    {"purchase_order_id": {"$regex": f"^{cls.test_po_prefix}"}},
                    {"received_by_name": {"$in": cls.test_usernames}}
                ]
            })
            # Delete test purchase orders
            cls.db.purchase_orders.delete_many({
                "$or": [
                    {"purchase_order_id": {"$regex": f"^{cls.test_po_prefix}"}},
                    {"created_by": {"$in": cls.test_usernames}}
                ]
            })
            # Delete test suppliers
            cls.db.suppliers.delete_many({
                "$or": [
                    {"supplier_id": {"$regex": f"^{cls.test_sup_prefix}"}},
                    {"created_by": {"$in": cls.test_usernames}}
                ]
            })
            # Delete audit transactions created by test runs
            cls.db.transactions.delete_many({
                "$or": [
                    {"sku": {"$in": [cls.test_sku_1, cls.test_sku_2]}},
                    {"performed_by": {"$in": cls.test_usernames}},
                    {"reason": "Purchase Order Goods Receipt", "performed_by": {"$in": cls.test_usernames}}
                ]
            })
            cls.db.inventory.delete_many({"sku": {"$in": [cls.test_sku_1, cls.test_sku_2]}})
            cls.db.low_stock.delete_many({"sku": {"$in": [cls.test_sku_1, cls.test_sku_2]}})
            cls.db.products.delete_many({"sku": {"$in": [cls.test_sku_1, cls.test_sku_2]}})
            # Delete test users
            cls.db.users.delete_many({
                "username": {"$in": cls.test_usernames}
            })

    @classmethod
    def setUpClass(cls):
        cls.app = app
        cls.client = app.test_client()
        cls.db = get_database()
        if cls.db is None or cls.db.name != "fashion_inventory_test":
            raise RuntimeError(f"FATAL SAFETY ABORT: Connected to '{cls.db.name if cls.db else None}'. Expected 'fashion_inventory_test'.")
        if cls.db is None:
            raise RuntimeError("Database connection unavailable for goods receipt tests.")

        ensure_auth_indexes(cls.db)
        ensure_supplier_indexes(cls.db)
        ensure_po_indexes(cls.db)
        ensure_gr_indexes(cls.db)

        # Initial cleanup
        cls.clean_test_fixtures()

        # Ensure required warehouse/store locations exist with canonical location_type
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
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

        # Seed dedicated test products & WH01 inventory
        cls.db.products.insert_many([
            {"sku": cls.test_sku_1, "variant_id": "VAR-GR-001", "product_name": "GR Test Cotton T-Shirt S", "category": "Tops", "brand": "TestGR", "size": "S", "colour": "Black", "price_inr": 500.0},
            {"sku": cls.test_sku_2, "variant_id": "VAR-GR-002", "product_name": "GR Test Cotton T-Shirt M", "category": "Tops", "brand": "TestGR", "size": "M", "colour": "Black", "price_inr": 500.0}
        ])
        cls.db.inventory.insert_many([
            {"inventory_id": f"INV-{cls.test_sku_1}-WH01", "sku": cls.test_sku_1, "variant_id": "VAR-GR-001", "location_id": "WH01", "location_name": "Central Warehouse", "location_type": "Warehouse", "city": "Bengaluru", "quantity_on_hand": 100, "reserved_quantity": 10, "reorder_level": 15, "last_updated": now_iso},
            {"inventory_id": f"INV-{cls.test_sku_2}-WH01", "sku": cls.test_sku_2, "variant_id": "VAR-GR-002", "location_id": "WH01", "location_name": "Central Warehouse", "location_type": "Warehouse", "city": "Bengaluru", "quantity_on_hand": 80, "reserved_quantity": 5, "reorder_level": 15, "last_updated": now_iso}
        ])

        # Baseline inventory snapshot
        cls.initial_inv_1 = cls.db.inventory.find_one({"sku": cls.test_sku_1, "location_id": "WH01"})
        cls.initial_inv_2 = cls.db.inventory.find_one({"sku": cls.test_sku_2, "location_id": "WH01"})

        # Provision test users
        cls.admin_token = cls._create_user_and_token("test_gr_admin", "Admin", "all")
        cls.wh_mgr_wh01_token = cls._create_user_and_token("test_gr_wh_mgr_wh01", "Warehouse Manager", "WH01")
        cls.store_mgr_token = cls._create_user_and_token("test_gr_store_mgr", "Store Manager", "ST01")
        cls.staff_token = cls._create_user_and_token("test_gr_staff", "Store Staff", "ST01")

        # Provision a test supplier
        cls.supplier_id = f"{cls.test_sup_prefix}001"
        cls.db.suppliers.insert_one({
            "supplier_id": cls.supplier_id,
            "supplier_name": "Test Mill Corp Ltd",
            "contact_person": "Vikram Sethi",
            "email": "vikram@testmillcorp.com",
            "phone": "+91 98765 43210",
            "address": "42 Textile Hub",
            "city": "Surat",
            "state": "Gujarat",
            "pincode": "395002",
            "gst_number": "24TESTGR0001Z5",
            "status": "Active",
            "created_by": "test_gr_admin",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

    @classmethod
    def tearDownClass(cls):
        # Restore original inventory if modified
        if cls.db is not None:
            if cls.initial_inv_1:
                cls.db.inventory.update_one(
                    {"sku": cls.test_sku_1, "location_id": "WH01"},
                    {"$set": {
                        "quantity_on_hand": cls.initial_inv_1.get("quantity_on_hand", 0),
                        "reserved_quantity": cls.initial_inv_1.get("reserved_quantity", 0)
                    }}
                )
            if cls.initial_inv_2:
                cls.db.inventory.update_one(
                    {"sku": cls.test_sku_2, "location_id": "WH01"},
                    {"$set": {
                        "quantity_on_hand": cls.initial_inv_2.get("quantity_on_hand", 0),
                        "reserved_quantity": cls.initial_inv_2.get("reserved_quantity", 0)
                    }}
                )
            cls.clean_test_fixtures()

    @classmethod
    def _create_user_and_token(cls, username, role, facility_id):
        user_doc = create_user_account(
            db=cls.db,
            username=username,
            plain_password="StrongPassword#123",
            role=role,
            facility_id=facility_id,
            created_by="Test GR Runner"
        )
        return generate_access_token(user_doc)

    def _auth_header(self, token):
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def _create_test_po(self, po_id, items, status="Approved", dest="WH01"):
        """Helper to create test PO with specified status."""
        po_doc = {
            "purchase_order_id": po_id,
            "supplier_id": self.supplier_id,
            "supplier_name": "Test Mill Corp Ltd",
            "destination_location_id": dest,
            "destination_location_name": "Central Warehouse" if dest == "WH01" else "Retail Store",
            "items": items,
            "subtotal": sum(it.get("quantity", 0) * it.get("unit_price", 100) for it in items),
            "tax_amount": 0,
            "total_amount": sum(it.get("quantity", 0) * it.get("unit_price", 100) for it in items),
            "order_date": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "status": status,
            "created_by": "test_gr_admin",
            "approved_by": "test_gr_admin" if status in ["Approved", "Partially Received", "Received"] else None,
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
        self.db.purchase_orders.insert_one(po_doc)
        return po_doc

    # -------------------------------------------------------------
    # Test Cases
    # -------------------------------------------------------------

    def test_01_successful_full_goods_receipt(self):
        """Test 1: Full goods receipt increments inventory, updates PO to Received, records transaction."""
        po_id = f"{self.test_po_prefix}001"
        ordered_qty = 20
        self._create_test_po(po_id, [{
            "sku": self.test_sku_1,
            "variant_id": "VAR-001-BLA-S",
            "product_name": "Classic Cotton T-Shirt",
            "quantity": ordered_qty,
            "received_quantity": 0,
            "unit_price": 300.0,
            "line_total": 6000.0
        }], status="Approved")

        inv_before = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        qoh_before = inv_before.get("quantity_on_hand", 0)
        res_before = inv_before.get("reserved_quantity", 0)

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": ordered_qty}],
            "notes": "Full shipment received"
        }

        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        self.assertEqual(data.get("purchase_order_status"), "Received")

        # Verify inventory update
        inv_after = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        self.assertEqual(inv_after.get("quantity_on_hand"), qoh_before + ordered_qty)
        self.assertEqual(inv_after.get("reserved_quantity"), res_before) # Invariant: reserved unchanged

        # Verify transaction
        gr_id = data["goods_receipt"]["goods_receipt_id"]
        txn = self.db.transactions.find_one({"reference_id": gr_id, "sku": self.test_sku_1})
        self.assertIsNotNone(txn)
        self.assertEqual(txn.get("transaction_type"), "Goods Receipt")
        self.assertEqual(txn.get("quantity_change"), ordered_qty)
        self.assertEqual(txn.get("performed_by"), "test_gr_admin")

    def test_02_successful_partial_goods_receipt(self):
        """Test 2: Partial goods receipt sets PO status to Partially Received and increments partial stock."""
        po_id = f"{self.test_po_prefix}002"
        ordered_qty = 50
        partial_qty = 20
        self._create_test_po(po_id, [{
            "sku": self.test_sku_1,
            "variant_id": "VAR-001-BLA-S",
            "product_name": "Classic Cotton T-Shirt",
            "quantity": ordered_qty,
            "received_quantity": 0,
            "unit_price": 300.0,
            "line_total": 15000.0
        }], status="Approved")

        inv_before = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        qoh_before = inv_before.get("quantity_on_hand", 0)

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": partial_qty}],
            "notes": "First partial delivery"
        }

        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.wh_mgr_wh01_token))
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertEqual(data.get("purchase_order_status"), "Partially Received")

        po_after = self.db.purchase_orders.find_one({"purchase_order_id": po_id})
        self.assertEqual(po_after.get("status"), "Partially Received")
        self.assertEqual(po_after["items"][0].get("received_quantity"), partial_qty)

        inv_after = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        self.assertEqual(inv_after.get("quantity_on_hand"), qoh_before + partial_qty)

    def test_03_multiple_items_in_one_receipt(self):
        """Test 3: Receipt containing multiple items correctly updates each SKU and records distinct transactions."""
        po_id = f"{self.test_po_prefix}003"
        self._create_test_po(po_id, [
            {
                "sku": self.test_sku_1,
                "variant_id": "VAR-001-BLA-S",
                "product_name": "Classic Cotton T-Shirt S",
                "quantity": 15,
                "received_quantity": 0,
                "unit_price": 300.0,
                "line_total": 4500.0
            },
            {
                "sku": self.test_sku_2,
                "variant_id": "VAR-001-BLA-M",
                "product_name": "Classic Cotton T-Shirt M",
                "quantity": 25,
                "received_quantity": 0,
                "unit_price": 320.0,
                "line_total": 8000.0
            }
        ], status="Approved")

        inv_1_before = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})["quantity_on_hand"]
        inv_2_before = self.db.inventory.find_one({"sku": self.test_sku_2, "location_id": "WH01"})["quantity_on_hand"]

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [
                {"sku": self.test_sku_1, "received_quantity": 10},
                {"sku": self.test_sku_2, "received_quantity": 15}
            ]
        }

        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        gr_id = data["goods_receipt"]["goods_receipt_id"]

        # Check stock updates
        inv_1_after = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})["quantity_on_hand"]
        inv_2_after = self.db.inventory.find_one({"sku": self.test_sku_2, "location_id": "WH01"})["quantity_on_hand"]
        self.assertEqual(inv_1_after, inv_1_before + 10)
        self.assertEqual(inv_2_after, inv_2_before + 15)

        # Check distinct transactions
        txns = list(self.db.transactions.find({"reference_id": gr_id}))
        self.assertEqual(len(txns), 2)

    def test_04_po_status_partially_received(self):
        """Test 4: Verifies status is Partially Received when 1 item is received and 1 is untouched."""
        po_id = f"{self.test_po_prefix}004"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 0, "unit_price": 100},
            {"sku": self.test_sku_2, "quantity": 10, "received_quantity": 0, "unit_price": 100}
        ], status="Approved")

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 10}]
        }
        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["purchase_order_status"], "Partially Received")

    def test_05_po_status_received_after_final_outstanding(self):
        """Test 5: Receiving final outstanding balance transitions PO to Received."""
        po_id = f"{self.test_po_prefix}005"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 30, "received_quantity": 20, "unit_price": 100}
        ], status="Partially Received")

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 10}]
        }
        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["purchase_order_status"], "Received")

    def test_06_reject_quantity_greater_than_outstanding(self):
        """Test 6: Reject receipt quantity exceeding outstanding quantity."""
        po_id = f"{self.test_po_prefix}006"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 20, "received_quantity": 5, "unit_price": 100}
        ], status="Partially Received")

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 16}] # Outstanding is 15
        }
        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 400)
        self.assertIn("exceeds outstanding quantity", res.get_json().get("message", ""))

    def test_07_reject_negative_quantities(self):
        """Test 7: Reject negative quantities with HTTP 400."""
        po_id = f"{self.test_po_prefix}007"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 20, "received_quantity": 0, "unit_price": 100}
        ], status="Approved")

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": -5}]
        }
        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 400)
        self.assertIn("cannot be negative", res.get_json().get("message", ""))

    def test_08_reject_decimal_quantities(self):
        """Test 8: Reject decimal/float quantities with HTTP 400."""
        po_id = f"{self.test_po_prefix}008"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 20, "received_quantity": 0, "unit_price": 100}
        ], status="Approved")

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 5.5}]
        }
        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 400)
        self.assertIn("must be an integer", res.get_json().get("message", ""))

    def test_09_reject_when_all_quantities_zero(self):
        """Test 9: Reject receipt payload when all item quantities are zero."""
        po_id = f"{self.test_po_prefix}009"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 20, "received_quantity": 0, "unit_price": 100}
        ], status="Approved")

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 0}]
        }
        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 400)
        self.assertIn("greater than zero", res.get_json().get("message", ""))

    def test_10_reject_receipt_against_ineligible_po_statuses(self):
        """Test 10: Reject goods receipt against Draft, Pending Approval, Rejected, or Cancelled PO."""
        ineligible_statuses = ["Draft", "Pending Approval", "Rejected", "Cancelled"]
        for idx, st in enumerate(ineligible_statuses):
            po_id = f"{self.test_po_prefix}010_{idx}"
            self._create_test_po(po_id, [
                {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 0, "unit_price": 100}
            ], status=st)

            payload = {
                "purchase_order_id": po_id,
                "warehouse_id": "WH01",
                "received_items": [{"sku": self.test_sku_1, "received_quantity": 5}]
            }
            res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
            self.assertEqual(res.status_code, 400, f"Status {st} should be rejected with HTTP 400")
            self.assertIn("PO must be 'Approved' or 'Partially Received'", res.get_json().get("message", ""))

    def test_11_reject_receipt_against_fully_received_po(self):
        """Test 11: Reject receipt against an already fully received PO."""
        po_id = f"{self.test_po_prefix}011"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10, "unit_price": 100}
        ], status="Received")

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 5}]
        }
        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 400)

    def test_12_reject_incorrect_warehouse(self):
        """Test 12: Reject receipt if selected warehouse does not match PO destination warehouse."""
        po_id = f"{self.test_po_prefix}012"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 0, "unit_price": 100}
        ], status="Approved", dest="WH01")

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "ST01", # Mismatch (Store instead of PO warehouse)
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 5}]
        }
        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 400)
        self.assertIn("does not match purchase order destination", res.get_json().get("message", ""))

    def test_13_reject_store_manager_and_staff(self):
        """Test 13: Reject Store Manager and Store Staff with HTTP 403 Forbidden."""
        po_id = f"{self.test_po_prefix}013"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 0, "unit_price": 100}
        ], status="Approved")

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 5}]
        }

        # Store Manager -> 403
        sm_res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.store_mgr_token))
        self.assertEqual(sm_res.status_code, 403)

        # Store Staff -> 403
        staff_res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.staff_token))
        self.assertEqual(staff_res.status_code, 403)

    def test_14_warehouse_manager_facility_scoping(self):
        """Test 14: Warehouse Manager can only receive into their assigned facility."""
        po_id = f"{self.test_po_prefix}014"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 0, "unit_price": 100}
        ], status="Approved", dest="WH01")

        payload_mismatch = {
            "purchase_order_id": po_id,
            "warehouse_id": "ST01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 5}]
        }

        # WH01 Manager attempting to receive at non-assigned facility -> 403 Forbidden
        res_other = self.client.post("/api/goods-receipts", data=json.dumps(payload_mismatch), headers=self._auth_header(self.wh_mgr_wh01_token))
        self.assertEqual(res_other.status_code, 403)
        self.assertIn("Unauthorized facility", res_other.get_json().get("message", ""))

        payload_assigned = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 5}]
        }
        # WH01 Manager receiving at assigned WH01 -> 201 Created
        res_assigned = self.client.post("/api/goods-receipts", data=json.dumps(payload_assigned), headers=self._auth_header(self.wh_mgr_wh01_token))
        self.assertEqual(res_assigned.status_code, 201)

    def test_15_admin_authorization(self):
        """Test 15: Admin is authorized to process goods receipt at any warehouse."""
        po_id = f"{self.test_po_prefix}015"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 0, "unit_price": 100}
        ], status="Approved", dest="WH01")

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 5}]
        }
        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 201)

    def test_16_authenticated_user_recorded_correctly(self):
        """Test 16: Verify that the authenticated user ID and name are recorded in the goods receipt."""
        po_id = f"{self.test_po_prefix}016"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 0, "unit_price": 100}
        ], status="Approved")

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 5}]
        }
        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.wh_mgr_wh01_token))
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        gr = data["goods_receipt"]
        self.assertEqual(gr["received_by_name"], "test_gr_wh_mgr_wh01")

    def test_17_reserved_quantity_remains_unchanged(self):
        """Test 17: Critical safety invariant: reserved_quantity must NOT change during goods receipt."""
        po_id = f"{self.test_po_prefix}017"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 0, "unit_price": 100}
        ], status="Approved")

        inv_before = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        reserved_before = inv_before.get("reserved_quantity", 0)

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 5}]
        }
        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 201)

        inv_after = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        self.assertEqual(inv_after.get("reserved_quantity"), reserved_before)

    def test_18_transactions_created_with_correct_reference_ids(self):
        """Test 18: Audit transactions must record the goods receipt ID as reference_id."""
        po_id = f"{self.test_po_prefix}018"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 0, "unit_price": 100}
        ], status="Approved")

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 8}]
        }
        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 201)
        gr_id = res.get_json()["goods_receipt"]["goods_receipt_id"]

        txn = self.db.transactions.find_one({"reference_id": gr_id})
        self.assertIsNotNone(txn)
        self.assertEqual(txn["transaction_type"], "Goods Receipt")
        self.assertEqual(txn["quantity_change"], 8)
        self.assertEqual(txn["reason"], "Purchase Order Goods Receipt")

    def test_19_duplicate_submission_does_not_increase_inventory_twice(self):
        """Test 19: Repeated duplicate receipt submissions reject on second attempt and prevent double-increment."""
        po_id = f"{self.test_po_prefix}019"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 0, "unit_price": 100}
        ], status="Approved")

        inv_before = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})["quantity_on_hand"]

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": self.test_sku_1, "received_quantity": 10}]
        }
        res1 = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res1.status_code, 201)

        # Duplicate submit
        res2 = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res2.status_code, 400) # Rejected because PO is now Received / outstanding is 0

        inv_after = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})["quantity_on_hand"]
        self.assertEqual(inv_after, inv_before + 10) # Incremented exactly once

    def test_20_missing_inventory_record_safety(self):
        """Test 20: Missing inventory record handles failure safely without partial corruption."""
        po_id = f"{self.test_po_prefix}020"
        # Use a non-existent fake SKU that does not exist in inventory
        self.db.purchase_orders.insert_one({
            "purchase_order_id": po_id,
            "supplier_id": self.supplier_id,
            "destination_location_id": "WH01",
            "items": [{"sku": "NON-EXISTENT-SKU", "quantity": 10, "received_quantity": 0, "unit_price": 100}],
            "status": "Approved",
            "created_by": "test_gr_admin"
        })

        payload = {
            "purchase_order_id": po_id,
            "warehouse_id": "WH01",
            "received_items": [{"sku": "NON-EXISTENT-SKU", "received_quantity": 5}]
        }
        res = self.client.post("/api/goods-receipts", data=json.dumps(payload), headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 400)
        self.assertIn("Missing inventory record", res.get_json().get("message", ""))


if __name__ == "__main__":
    unittest.main()

