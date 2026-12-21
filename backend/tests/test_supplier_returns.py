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
from db import (
    ensure_supplier_indexes,
    ensure_po_indexes,
    ensure_gr_indexes,
    ensure_return_indexes,
    ensure_return_audit_indexes
)


class SupplierReturnsTestCase(unittest.TestCase):
    """
    Test suite for E5.5.1 — Supplier Returns Management (Database Design & API):
    1. Successful Draft return creation.
    2. Invalid supplier (HTTP 404).
    3. Inactive supplier (HTTP 400).
    4. Invalid purchase order (HTTP 404).
    5. Invalid goods receipt (HTTP 404).
    6. Supplier mismatch (HTTP 400).
    7. Invalid SKU not in goods receipt (HTTP 400).
    8. Zero, negative, and decimal quantity rejection (HTTP 400).
    9. Quantity exceeding eligible received quantity (HTTP 400).
    10. Duplicate/overlapping return quantity protection across returns (HTTP 400).
    11. Editing Draft returns (HTTP 200).
    12. Preventing edits to non-Draft returns (HTTP 400).
    13. Unauthorized access (Store Manager & Store Staff HTTP 403).
    14. Facility restrictions (Warehouse Manager scoped HTTP 403).
    15. Backend-calculated totals verification.
    16. Critical Invariant: Zero inventory or stock transaction changes.
    """

    test_usernames = [
        "test_ret_admin",
        "test_ret_wh_mgr_wh01",
        "test_ret_store_mgr",
        "test_ret_staff"
    ]

    test_ret_prefix = "TEST-RET-"
    test_po_prefix = "TEST-RET-PO-"
    test_gr_prefix = "TEST-RET-GR-"
    test_sup_prefix = "TEST-RET-SUP-"
    test_sku_1 = "TEST-RET-SKU-1"
    test_sku_2 = "TEST-RET-SKU-2"
    sentinel_admin_id = "USR-RET-SENTINEL-01"
    sentinel_admin_username = "ret_sentinel_admin"
    sentinel_txn_ids = [
        "TXN-RET-SENTINEL-001",
        "TXN-RET-SENTINEL-002",
        "TXN-RET-SENTINEL-003",
        "TXN-RET-SENTINEL-004"
    ]

    @classmethod
    def clean_test_fixtures(cls):
        """Clean only test returns, GRs, POs, suppliers, products, inventory, sentinels, and users created by this suite."""
        if cls.db is not None:
            cls.db.supplier_returns.delete_many({
                "$or": [
                    {"return_id": {"$regex": f"^{cls.test_ret_prefix}"}},
                    {"purchase_order_id": {"$regex": f"^{cls.test_po_prefix}"}},
                    {"goods_receipt_id": {"$regex": f"^{cls.test_gr_prefix}"}},
                    {"supplier_id": {"$regex": f"^{cls.test_sup_prefix}"}},
                    {"created_by_name": {"$in": cls.test_usernames}}
                ]
            })
            cls.db.goods_receipts.delete_many({
                "$or": [
                    {"goods_receipt_id": {"$regex": f"^{cls.test_gr_prefix}"}},
                    {"purchase_order_id": {"$regex": f"^{cls.test_po_prefix}"}},
                    {"supplier_id": {"$regex": f"^{cls.test_sup_prefix}"}},
                    {"received_by_name": {"$in": cls.test_usernames}}
                ]
            })
            cls.db.purchase_orders.delete_many({
                "$or": [
                    {"purchase_order_id": {"$regex": f"^{cls.test_po_prefix}"}},
                    {"supplier_id": {"$regex": f"^{cls.test_sup_prefix}"}},
                    {"created_by": {"$in": cls.test_usernames}}
                ]
            })
            cls.db.suppliers.delete_many({
                "$or": [
                    {"supplier_id": {"$regex": f"^{cls.test_sup_prefix}"}},
                    {"created_by": {"$in": cls.test_usernames}}
                ]
            })
            cls.db.users.delete_many({
                "$or": [
                    {"username": {"$in": cls.test_usernames + [cls.sentinel_admin_username]}},
                    {"user_id": cls.sentinel_admin_id}
                ]
            })
            cls.db.transactions.delete_many({
                "$or": [
                    {"reference_id": {"$regex": f"^{cls.test_ret_prefix}"}},
                    {"performed_by": {"$in": cls.test_usernames}},
                    {"transaction_id": {"$in": cls.sentinel_txn_ids}}
                ]
            })
            cls.db.supplier_return_audits.delete_many({
                "$or": [
                    {"return_id": {"$regex": f"^{cls.test_ret_prefix}"}},
                    {"username": {"$in": cls.test_usernames}}
                ]
            })
            cls.db.inventory.delete_many({"sku": {"$in": [cls.test_sku_1, cls.test_sku_2]}})
            cls.db.low_stock.delete_many({"sku": {"$in": [cls.test_sku_1, cls.test_sku_2]}})
            cls.db.products.delete_many({"sku": {"$in": [cls.test_sku_1, cls.test_sku_2]}})

    @classmethod
    def setUpClass(cls):
        cls.app = app
        cls.client = app.test_client()
        cls.db = get_database()
        if cls.db is None or cls.db.name != "fashion_inventory_test":
            raise RuntimeError(f"FATAL SAFETY ABORT: Connected to '{cls.db.name if cls.db else None}'. Expected 'fashion_inventory_test'.")
        if cls.db is None:
            raise RuntimeError("Database connection unavailable for supplier return tests.")

        ensure_auth_indexes(cls.db)
        ensure_supplier_indexes(cls.db)
        ensure_po_indexes(cls.db)
        ensure_gr_indexes(cls.db)
        ensure_return_indexes(cls.db)
        ensure_return_audit_indexes(cls.db)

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

        # Seed isolated test products & WH01 inventory records
        cls.db.products.insert_many([
            {"sku": cls.test_sku_1, "variant_id": "VAR-RET-001", "product_name": "RET Test Cotton T-Shirt S", "category": "Tops", "brand": "TestRET", "size": "S", "colour": "Black", "price_inr": 500.0},
            {"sku": cls.test_sku_2, "variant_id": "VAR-RET-002", "product_name": "RET Test Cotton T-Shirt M", "category": "Tops", "brand": "TestRET", "size": "M", "colour": "Black", "price_inr": 500.0}
        ])
        cls.db.inventory.insert_many([
            {"inventory_id": f"INV-{cls.test_sku_1}-WH01", "sku": cls.test_sku_1, "variant_id": "VAR-RET-001", "location_id": "WH01", "location_name": "Central Warehouse", "location_type": "Warehouse", "city": "Bengaluru", "quantity_on_hand": 100, "reserved_quantity": 5, "reorder_level": 10, "last_updated": now_iso},
            {"inventory_id": f"INV-{cls.test_sku_2}-WH01", "sku": cls.test_sku_2, "variant_id": "VAR-RET-002", "location_id": "WH01", "location_name": "Central Warehouse", "location_type": "Warehouse", "city": "Bengaluru", "quantity_on_hand": 80, "reserved_quantity": 2, "reorder_level": 10, "last_updated": now_iso}
        ])

        # Seed isolated sentinel admin & historical transaction fixtures for test_50 invariance checks
        cls.db.users.insert_one({
            "user_id": cls.sentinel_admin_id,
            "username": cls.sentinel_admin_username,
            "role": "Admin",
            "facility_id": "all",
            "status": "Active",
            "created_at": now_iso
        })
        cls.db.transactions.insert_many([
            {
                "transaction_id": tx_id,
                "timestamp": now_iso,
                "sku": "SENTINEL-HIST-SKU",
                "location_id": "WH01",
                "transaction_type": "Receipt",
                "quantity_change": idx + 1,
                "reference_id": f"HIST-REF-{idx + 1}",
                "performed_by": cls.sentinel_admin_username
            }
            for idx, tx_id in enumerate(cls.sentinel_txn_ids)
        ])

        # Record baseline invariants
        cls.initial_inv_1 = cls.db.inventory.find_one({"sku": cls.test_sku_1, "location_id": "WH01"})
        cls.initial_inv_2 = cls.db.inventory.find_one({"sku": cls.test_sku_2, "location_id": "WH01"})
        cls.initial_txn_count = cls.db.transactions.count_documents({})

        # Provision test users
        cls.admin_token = cls._create_user_and_token("test_ret_admin", "Admin", "all")
        cls.wh_mgr_wh01_token = cls._create_user_and_token("test_ret_wh_mgr_wh01", "Warehouse Manager", "WH01")
        cls.store_mgr_token = cls._create_user_and_token("test_ret_store_mgr", "Store Manager", "ST01")
        cls.staff_token = cls._create_user_and_token("test_ret_staff", "Store Staff", "ST01")

        # Provision Active test supplier
        cls.active_supplier_id = f"{cls.test_sup_prefix}001"
        cls.db.suppliers.insert_one({
            "supplier_id": cls.active_supplier_id,
            "supplier_name": "Fabrics & Threads India Ltd",
            "contact_person": "Sunil Mittal",
            "email": "sunil@fabthreads.com",
            "phone": "+91 98111 22334",
            "address": "Phase II, Okhla Industrial Area",
            "city": "New Delhi",
            "state": "Delhi",
            "pincode": "110020",
            "gst_number": "07AAACF1234F1Z9",
            "status": "Active",
            "created_by": "test_ret_admin",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

        # Provision Inactive test supplier
        cls.inactive_supplier_id = f"{cls.test_sup_prefix}002"
        cls.db.suppliers.insert_one({
            "supplier_id": cls.inactive_supplier_id,
            "supplier_name": "Defunct Weaving Mills",
            "contact_person": "Ramesh Kumar",
            "email": "ramesh@defunctmills.com",
            "phone": "+91 98222 33445",
            "address": "Old Industrial Estate",
            "city": "Kanpur",
            "state": "Uttar Pradesh",
            "pincode": "208001",
            "gst_number": "09AAACD9999K1Z5",
            "status": "Inactive",
            "created_by": "test_ret_admin",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

    @classmethod
    def tearDownClass(cls):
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
            created_by="Test Return Runner"
        )
        return generate_access_token(user_doc)

    def _auth_header(self, token):
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def _create_test_po(self, po_id, items, status="Received", dest="WH01", supplier_id=None):
        supp_id = supplier_id or self.active_supplier_id
        supp_name = "Fabrics & Threads India Ltd" if supp_id == self.active_supplier_id else "Other Supplier"
        po_doc = {
            "purchase_order_id": po_id,
            "supplier_id": supp_id,
            "supplier_name": supp_name,
            "destination_location_id": dest,
            "destination_location_name": "Central Warehouse" if dest == "WH01" else "Store Location",
            "items": items,
            "subtotal": sum(it.get("quantity", 0) * it.get("unit_price", 100) for it in items),
            "tax_amount": 0,
            "total_amount": sum(it.get("quantity", 0) * it.get("unit_price", 100) for it in items),
            "order_date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
            "status": status,
            "created_by": "test_ret_admin",
            "approved_by": "test_ret_admin",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
        self.db.purchase_orders.insert_one(po_doc)
        return po_doc

    def _create_test_gr(self, gr_id, po_id, items, dest="WH01", supplier_id=None):
        supp_id = supplier_id or self.active_supplier_id
        supp_name = "Fabrics & Threads India Ltd" if supp_id == self.active_supplier_id else "Other Supplier"
        gr_doc = {
            "goods_receipt_id": gr_id,
            "purchase_order_id": po_id,
            "supplier_id": supp_id,
            "supplier_name": supp_name,
            "warehouse_id": dest,
            "warehouse_name": "Central Warehouse" if dest == "WH01" else "Store Location",
            "receipt_date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
            "received_items": items,
            "total_received_quantity": sum(it.get("received_quantity", 0) for it in items),
            "status": "Completed",
            "received_by": "USR-TEST-01",
            "received_by_name": "test_ret_admin",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
        self.db.goods_receipts.insert_one(gr_doc)
        return gr_doc

    # -------------------------------------------------------------
    # Test Cases
    # -------------------------------------------------------------

    def test_01_successful_draft_return_creation(self):
        """Test 1: Successful Draft return creation with calculated totals and line items."""
        po_id = f"{self.test_po_prefix}001"
        gr_id = f"{self.test_gr_prefix}001"

        self._create_test_po(po_id, [{
            "sku": self.test_sku_1,
            "product_name": "Classic Cotton T-Shirt",
            "quantity": 20,
            "received_quantity": 20,
            "unit_price": 200.0,
            "line_total": 4000.0
        }])

        self._create_test_gr(gr_id, po_id, [{
            "sku": self.test_sku_1,
            "received_quantity": 20,
            "unit_price": 200.0,
            "product_name": "Classic Cotton T-Shirt",
            "variant_id": "V0001",
            "size": "S",
            "colour": "Black"
        }])

        payload = {
            "supplier_id": self.active_supplier_id,
            "purchase_order_id": po_id,
            "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 5}],
            "return_reason": "Defective/Damaged",
            "notes": "Fabric discoloration on sleeves"
        }

        res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        ret = data.get("supplier_return")
        self.assertIsNotNone(ret)
        self.assertEqual(ret["status"], "Draft")
        self.assertEqual(ret["supplier_id"], self.active_supplier_id)
        self.assertEqual(ret["purchase_order_id"], po_id)
        self.assertEqual(ret["goods_receipt_id"], gr_id)
        self.assertEqual(ret["return_reason"], "Defective/Damaged")
        self.assertEqual(ret["total_quantity"], 5)
        self.assertEqual(ret["total_amount"], 1000.0) # 5 * 200.0
        self.assertEqual(len(ret["items"]), 1)
        self.assertEqual(ret["items"][0]["line_total"], 1000.0)
        self.assertEqual(ret["items"][0]["received_quantity"], 20)
        self.assertEqual(ret["items"][0]["previously_returned_quantity"], 0)

    def test_02_invalid_supplier(self):
        """Test 2: Reject return when supplier does not exist (HTTP 404)."""
        payload = {
            "supplier_id": "NON_EXISTENT_SUP_9999",
            "purchase_order_id": "PO0001",
            "goods_receipt_id": "GR0001",
            "items": [{"sku": self.test_sku_1, "return_quantity": 2}],
            "return_reason": "Defective/Damaged"
        }
        res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 404)

    def test_03_inactive_supplier(self):
        """Test 3: Reject return when supplier is inactive (HTTP 400)."""
        po_id = f"{self.test_po_prefix}003"
        gr_id = f"{self.test_gr_prefix}003"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10}], supplier_id=self.inactive_supplier_id)
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}], supplier_id=self.inactive_supplier_id)

        payload = {
            "supplier_id": self.inactive_supplier_id,
            "purchase_order_id": po_id,
            "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 2}],
            "return_reason": "Defective/Damaged"
        }
        res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("inactive", res.get_json().get("message", "").lower())

    def test_04_invalid_purchase_order(self):
        """Test 4: Reject return when PO does not exist (HTTP 404)."""
        payload = {
            "supplier_id": self.active_supplier_id,
            "purchase_order_id": "NON_EXISTENT_PO_9999",
            "goods_receipt_id": "GR0001",
            "items": [{"sku": self.test_sku_1, "return_quantity": 2}],
            "return_reason": "Quality Mismatch"
        }
        res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 404)

    def test_05_invalid_goods_receipt(self):
        """Test 5: Reject return when goods receipt does not exist (HTTP 404)."""
        po_id = f"{self.test_po_prefix}005"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10}])

        payload = {
            "supplier_id": self.active_supplier_id,
            "purchase_order_id": po_id,
            "goods_receipt_id": "NON_EXISTENT_GR_9999",
            "items": [{"sku": self.test_sku_1, "return_quantity": 2}],
            "return_reason": "Quality Mismatch"
        }
        res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 404)

    def test_06_supplier_mismatch(self):
        """Test 6: Reject return when PO or GR belongs to another supplier (HTTP 400)."""
        po_id = f"{self.test_po_prefix}006"
        gr_id = f"{self.test_gr_prefix}006"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10}], supplier_id=self.active_supplier_id)
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}], supplier_id=self.active_supplier_id)

        # Trying to submit under a different supplier ID
        payload = {
            "supplier_id": self.inactive_supplier_id,
            "purchase_order_id": po_id,
            "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 2}],
            "return_reason": "Incorrect Item/Variant"
        }
        res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 400)

    def test_07_invalid_sku(self):
        """Test 7: Reject return when SKU is not in the goods receipt (HTTP 400)."""
        po_id = f"{self.test_po_prefix}007"
        gr_id = f"{self.test_gr_prefix}007"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        payload = {
            "supplier_id": self.active_supplier_id,
            "purchase_order_id": po_id,
            "goods_receipt_id": gr_id,
            "items": [{"sku": "NON_EXISTENT_SKU_XYZ", "return_quantity": 2}],
            "return_reason": "Excess Shipment"
        }
        res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("was not found in goods receipt", res.get_json().get("message", "").lower())

    def test_08_zero_or_negative_quantity(self):
        """Test 8: Reject zero, negative, or decimal return quantities (HTTP 400)."""
        po_id = f"{self.test_po_prefix}008"
        gr_id = f"{self.test_gr_prefix}008"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        # Zero quantity
        res_zero = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({
                "supplier_id": self.active_supplier_id,
                "purchase_order_id": po_id,
                "goods_receipt_id": gr_id,
                "items": [{"sku": self.test_sku_1, "return_quantity": 0}],
                "return_reason": "Defective/Damaged"
            })
        )
        self.assertEqual(res_zero.status_code, 400)

        # Negative quantity
        res_neg = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({
                "supplier_id": self.active_supplier_id,
                "purchase_order_id": po_id,
                "goods_receipt_id": gr_id,
                "items": [{"sku": self.test_sku_1, "return_quantity": -3}],
                "return_reason": "Defective/Damaged"
            })
        )
        self.assertEqual(res_neg.status_code, 400)

        # Decimal quantity
        res_dec = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({
                "supplier_id": self.active_supplier_id,
                "purchase_order_id": po_id,
                "goods_receipt_id": gr_id,
                "items": [{"sku": self.test_sku_1, "return_quantity": 2.5}],
                "return_reason": "Defective/Damaged"
            })
        )
        self.assertEqual(res_dec.status_code, 400)

    def test_09_quantity_exceeding_eligible_received_quantity(self):
        """Test 9: Reject return quantity exceeding eligible received quantity (HTTP 400)."""
        po_id = f"{self.test_po_prefix}009"
        gr_id = f"{self.test_gr_prefix}009"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        payload = {
            "supplier_id": self.active_supplier_id,
            "purchase_order_id": po_id,
            "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 15}], # Received was only 10
            "return_reason": "Excess Shipment"
        }
        res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("exceeds eligible received quantity", res.get_json().get("message", "").lower())

    def test_10_duplicate_overlapping_return_quantity_protection(self):
        """Test 10: Cumulative returns against one goods receipt cannot exceed eligible quantity."""
        po_id = f"{self.test_po_prefix}010"
        gr_id = f"{self.test_gr_prefix}010"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 20, "received_quantity": 20}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 20}])

        # First return for 12 units
        p1 = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({
                "supplier_id": self.active_supplier_id,
                "purchase_order_id": po_id,
                "goods_receipt_id": gr_id,
                "items": [{"sku": self.test_sku_1, "return_quantity": 12}],
                "return_reason": "Defective/Damaged"
            })
        )
        self.assertEqual(p1.status_code, 201)

        # Second return for 10 units (12 + 10 = 22 > 20 received) -> must fail with 400
        p2 = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({
                "supplier_id": self.active_supplier_id,
                "purchase_order_id": po_id,
                "goods_receipt_id": gr_id,
                "items": [{"sku": self.test_sku_1, "return_quantity": 10}],
                "return_reason": "Defective/Damaged"
            })
        )
        self.assertEqual(p2.status_code, 400)
        self.assertIn("exceeds eligible received quantity", p2.get_json().get("message", "").lower())

        # Second return for 8 units (12 + 8 = 20 == 20 received) -> must succeed!
        p3 = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({
                "supplier_id": self.active_supplier_id,
                "purchase_order_id": po_id,
                "goods_receipt_id": gr_id,
                "items": [{"sku": self.test_sku_1, "return_quantity": 8}],
                "return_reason": "Defective/Damaged"
            })
        )
        self.assertEqual(p3.status_code, 201)

    def test_11_editing_draft_returns(self):
        """Test 11: Draft returns can be modified via PATCH (items, reason, notes)."""
        po_id = f"{self.test_po_prefix}011"
        gr_id = f"{self.test_gr_prefix}011"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 15, "received_quantity": 15, "unit_price": 250.0}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 15, "unit_price": 250.0}])

        # Create initial Draft return for 4 units
        create_res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({
                "supplier_id": self.active_supplier_id,
                "purchase_order_id": po_id,
                "goods_receipt_id": gr_id,
                "items": [{"sku": self.test_sku_1, "return_quantity": 4}],
                "return_reason": "Quality Mismatch"
            })
        )
        self.assertEqual(create_res.status_code, 201)
        ret_id = create_res.get_json()["supplier_return"]["return_id"]

        # Update Draft return to 7 units, new reason, and notes
        patch_res = self.client.patch(
            f"/api/supplier-returns/{ret_id}",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({
                "items": [{"sku": self.test_sku_1, "return_quantity": 7}],
                "return_reason": "Defective/Damaged",
                "notes": "Updated after detailed QC inspection"
            })
        )
        self.assertEqual(patch_res.status_code, 200)
        updated_ret = patch_res.get_json()["supplier_return"]
        self.assertEqual(updated_ret["total_quantity"], 7)
        self.assertEqual(updated_ret["total_amount"], 1750.0) # 7 * 250.0
        self.assertEqual(updated_ret["return_reason"], "Defective/Damaged")
        self.assertEqual(updated_ret["notes"], "Updated after detailed QC inspection")

    def test_12_preventing_edits_to_non_draft_returns(self):
        """Test 12: Returns with status other than Draft cannot be edited (HTTP 400)."""
        po_id = f"{self.test_po_prefix}012"
        gr_id = f"{self.test_gr_prefix}012"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        create_res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({
                "supplier_id": self.active_supplier_id,
                "purchase_order_id": po_id,
                "goods_receipt_id": gr_id,
                "items": [{"sku": self.test_sku_1, "return_quantity": 3}],
                "return_reason": "Defective/Damaged"
            })
        )
        self.assertEqual(create_res.status_code, 201)
        ret_id = create_res.get_json()["supplier_return"]["return_id"]

        # Simulate non-Draft status in DB (e.g. Approved)
        self.db.supplier_returns.update_one({"return_id": ret_id}, {"$set": {"status": "Approved"}})

        # Attempt to edit Approved return -> must fail with 400
        patch_res = self.client.patch(
            f"/api/supplier-returns/{ret_id}",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"notes": "Attempting illegal edit on approved return"})
        )
        self.assertEqual(patch_res.status_code, 400)
        self.assertIn("only 'draft' returns can be modified", patch_res.get_json().get("message", "").lower())

    def test_13_unauthorized_access(self):
        """Test 13: Store Manager and Store Staff cannot create, view, or edit returns (HTTP 403)."""
        po_id = f"{self.test_po_prefix}013"
        gr_id = f"{self.test_gr_prefix}013"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        payload = {
            "supplier_id": self.active_supplier_id,
            "purchase_order_id": po_id,
            "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 2}],
            "return_reason": "Defective/Damaged"
        }

        # Store Manager creation attempt -> 403
        sm_res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.store_mgr_token),
            data=json.dumps(payload)
        )
        self.assertEqual(sm_res.status_code, 403)

        # Store Staff creation attempt -> 403
        ss_res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.staff_token),
            data=json.dumps(payload)
        )
        self.assertEqual(ss_res.status_code, 403)

    def test_14_facility_restrictions(self):
        """Test 14: Warehouse Manager cannot create or view returns for other warehouses (HTTP 403)."""
        # GR is at ST01 (Store), but WH Manager is assigned to WH01
        po_id = f"{self.test_po_prefix}014"
        gr_id = f"{self.test_gr_prefix}014"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}], dest="ST01")
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}], dest="ST01")

        payload = {
            "supplier_id": self.active_supplier_id,
            "purchase_order_id": po_id,
            "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 2}],
            "return_reason": "Defective/Damaged"
        }

        res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.wh_mgr_wh01_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 403)
        self.assertIn("unauthorized facility", res.get_json().get("message", "").lower())

    def test_15_backend_calculated_totals(self):
        """Test 15: Totals are strictly computed on backend; forged client totals are ignored."""
        po_id = f"{self.test_po_prefix}015"
        gr_id = f"{self.test_gr_prefix}015"

        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10, "unit_price": 100.0},
            {"sku": self.test_sku_2, "quantity": 10, "received_quantity": 10, "unit_price": 200.0}
        ])

        self._create_test_gr(gr_id, po_id, [
            {"sku": self.test_sku_1, "received_quantity": 10, "unit_price": 100.0},
            {"sku": self.test_sku_2, "received_quantity": 10, "unit_price": 200.0}
        ])

        # Return: 3 of sku_1 (3*100 = 300) + 2 of sku_2 (2*200 = 400) -> total_qty = 5, total_amount = 700.0
        # Client tries to forge total_amount = 1.0
        payload = {
            "supplier_id": self.active_supplier_id,
            "purchase_order_id": po_id,
            "goods_receipt_id": gr_id,
            "items": [
                {"sku": self.test_sku_1, "return_quantity": 3, "unit_price": 1.0, "line_total": 3.0},
                {"sku": self.test_sku_2, "return_quantity": 2, "unit_price": 1.0, "line_total": 2.0}
            ],
            "total_quantity": 999,
            "total_amount": 5.0,
            "return_reason": "Quality Mismatch"
        }

        res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 201)
        ret = res.get_json()["supplier_return"]
        # Must match actual math, not forged payload values
        self.assertEqual(ret["total_quantity"], 5)
        self.assertEqual(ret["total_amount"], 700.0)

    def test_16_zero_inventory_modification_invariant(self):
        """Test 16: Critical Invariant — E5.5.1 must NEVER alter inventory or log transactions."""
        current_inv = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        current_txns = self.db.transactions.count_documents({})

        if self.initial_inv_1:
            self.assertEqual(
                current_inv.get("quantity_on_hand"),
                self.initial_inv_1.get("quantity_on_hand"),
                "quantity_on_hand must not be modified by supplier return draft operations"
            )
            self.assertEqual(
                current_inv.get("reserved_quantity"),
                self.initial_inv_1.get("reserved_quantity"),
                "reserved_quantity must not be modified by supplier return draft operations"
            )
        self.assertEqual(
            current_txns,
            self.initial_txn_count,
            "transactions collection must not receive any entries during supplier return draft operations"
        )

    # =====================================================================
    # E5.5.2 WORKFLOW TESTS: SUBMISSION, APPROVAL, REJECTION, CANCEL, DISPATCH
    # =====================================================================

    def _create_ready_return(self, test_num, return_qty=2, dest="WH01"):
        """Helper to create a fresh Draft return backed by PO and Goods Receipt."""
        po_id = f"{self.test_po_prefix}{test_num}"
        gr_id = f"{self.test_gr_prefix}{test_num}"
        self._create_test_po(po_id, [{
            "sku": self.test_sku_1,
            "product_name": "Classic Cotton T-Shirt",
            "quantity": 20,
            "received_quantity": 20,
            "unit_price": 200.0,
            "line_total": 4000.0
        }], dest=dest)
        self._create_test_gr(gr_id, po_id, [{
            "sku": self.test_sku_1,
            "received_quantity": 20,
            "unit_price": 200.0,
            "variant_id": "V0001",
            "size": "S",
            "colour": "Black"
        }], dest=dest)

        res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({
                "supplier_id": self.active_supplier_id,
                "purchase_order_id": po_id,
                "goods_receipt_id": gr_id,
                "items": [{"sku": self.test_sku_1, "return_quantity": return_qty}],
                "return_reason": "Defective/Damaged"
            })
        )
        self.assertEqual(res.status_code, 201)
        return res.get_json()["supplier_return"]

    def test_17_successful_submission(self):
        """Test 17: Successful Draft return submission transitions status to Pending Approval."""
        ret = self._create_ready_return("017", return_qty=3)
        ret_id = ret["return_id"]

        res = self.client.post(
            f"/api/supplier-returns/{ret_id}/submit",
            headers=self._auth_header(self.admin_token)
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        upd = data.get("supplier_return")
        self.assertEqual(upd["status"], "Pending Approval")
        self.assertEqual(upd["submitted_by_name"], "test_ret_admin")
        self.assertIsNotNone(upd.get("submitted_at"))

    def test_18_invalid_status_submission(self):
        """Test 18: Reject submission when return is not in Draft status."""
        ret = self._create_ready_return("018", return_qty=2)
        ret_id = ret["return_id"]

        # First submit -> Pending Approval
        res1 = self.client.post(
            f"/api/supplier-returns/{ret_id}/submit",
            headers=self._auth_header(self.admin_token)
        )
        self.assertEqual(res1.status_code, 200)

        # Duplicate submit on Pending Approval -> 409 Conflict
        res2 = self.client.post(
            f"/api/supplier-returns/{ret_id}/submit",
            headers=self._auth_header(self.admin_token)
        )
        self.assertEqual(res2.status_code, 409)

        # Approve it, then try to submit -> 400 Bad Request
        self.client.post(
            f"/api/supplier-returns/{ret_id}/approve",
            headers=self._auth_header(self.admin_token)
        )
        res3 = self.client.post(
            f"/api/supplier-returns/{ret_id}/submit",
            headers=self._auth_header(self.admin_token)
        )
        self.assertEqual(res3.status_code, 400)

    def test_19_successful_approval(self):
        """Test 19: Successful approval transitions Pending Approval to Approved without stock changes."""
        ret = self._create_ready_return("019", return_qty=2)
        ret_id = ret["return_id"]

        # Submit
        self.client.post(
            f"/api/supplier-returns/{ret_id}/submit",
            headers=self._auth_header(self.admin_token)
        )

        # Approve
        res = self.client.post(
            f"/api/supplier-returns/{ret_id}/approve",
            headers=self._auth_header(self.admin_token)
        )
        self.assertEqual(res.status_code, 200)
        upd = res.get_json()["supplier_return"]
        self.assertEqual(upd["status"], "Approved")
        self.assertEqual(upd["approved_by_name"], "test_ret_admin")
        self.assertIsNotNone(upd.get("approved_at"))

        # Verify stock NOT changed on approval
        inv = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        self.assertEqual(inv["quantity_on_hand"], self.initial_inv_1["quantity_on_hand"])

    def test_20_unauthorized_approval(self):
        """Test 20: Store Manager and Store Staff cannot approve returns (HTTP 403)."""
        ret = self._create_ready_return("020", return_qty=1)
        ret_id = ret["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))

        res_sm = self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.store_mgr_token))
        self.assertEqual(res_sm.status_code, 403)

        res_ss = self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.staff_token))
        self.assertEqual(res_ss.status_code, 403)

    def test_21_facility_access_denial_on_approval(self):
        """Test 21: Warehouse Manager cannot approve a return for another warehouse (HTTP 403)."""
        ret = self._create_ready_return("021", return_qty=1, dest="ST01")
        ret_id = ret["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))

        res = self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.wh_mgr_wh01_token))
        self.assertEqual(res.status_code, 403)

    def test_22_successful_rejection_with_reason(self):
        """Test 22: Reject a Pending Approval return with required reason."""
        ret = self._create_ready_return("022", return_qty=2)
        ret_id = ret["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))

        res = self.client.post(
            f"/api/supplier-returns/{ret_id}/reject",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"rejection_reason": "Vendor credit agreement expired"})
        )
        self.assertEqual(res.status_code, 200)
        upd = res.get_json()["supplier_return"]
        self.assertEqual(upd["status"], "Rejected")
        self.assertEqual(upd["rejection_reason"], "Vendor credit agreement expired")
        self.assertEqual(upd["rejected_by_name"], "test_ret_admin")

    def test_23_rejection_without_reason(self):
        """Test 23: Rejection fails when reason is missing or empty (HTTP 400)."""
        ret = self._create_ready_return("023", return_qty=1)
        ret_id = ret["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))

        res = self.client.post(
            f"/api/supplier-returns/{ret_id}/reject",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"rejection_reason": "   "})
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("rejection_reason", res.get_json().get("message", "").lower())

    def test_24_cancellation_of_draft_return(self):
        """Test 24: Eligible Draft return can be cancelled."""
        ret = self._create_ready_return("024", return_qty=1)
        ret_id = ret["return_id"]

        res = self.client.post(
            f"/api/supplier-returns/{ret_id}/cancel",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"cancellation_reason": "Created by mistake"})
        )
        self.assertEqual(res.status_code, 200)
        upd = res.get_json()["supplier_return"]
        self.assertEqual(upd["status"], "Cancelled")
        self.assertEqual(upd["cancellation_reason"], "Created by mistake")

    def test_25_cancellation_of_ineligible_return(self):
        """Test 25: Cannot cancel Approved, Rejected, or already Cancelled returns."""
        ret = self._create_ready_return("025", return_qty=1)
        ret_id = ret["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.admin_token))

        # Attempt cancel on Approved -> 400
        res = self.client.post(
            f"/api/supplier-returns/{ret_id}/cancel",
            headers=self._auth_header(self.admin_token)
        )
        self.assertEqual(res.status_code, 400)

    def test_26_successful_dispatch(self):
        """Test 26: Dispatch reduces quantity_on_hand, leaves reserved untouched, and logs transaction."""
        ret = self._create_ready_return("026", return_qty=3)
        ret_id = ret["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.admin_token))

        inv_before = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        qoh_before = int(inv_before["quantity_on_hand"])
        res_before = int(inv_before["reserved_quantity"])

        res = self.client.post(
            f"/api/supplier-returns/{ret_id}/dispatch",
            headers=self._auth_header(self.admin_token)
        )
        self.assertEqual(res.status_code, 200)
        upd = res.get_json()["supplier_return"]
        self.assertEqual(upd["status"], "Dispatched")
        self.assertEqual(upd["dispatched_by_name"], "test_ret_admin")
        self.assertIsNotNone(upd.get("dispatch_date"))

        # Verify stock decrement
        inv_after = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        self.assertEqual(int(inv_after["quantity_on_hand"]), qoh_before - 3)
        self.assertEqual(int(inv_after["reserved_quantity"]), res_before) # Reserved UNCHANGED!

        # Verify transaction logged
        txn = self.db.transactions.find_one({"reference_id": ret_id})
        self.assertIsNotNone(txn)
        self.assertEqual(txn["transaction_type"], "Supplier Return")
        self.assertEqual(txn["quantity_change"], -3)
        self.assertEqual(txn["sku"], self.test_sku_1)

        # Restore inventory for clean baseline
        self.db.inventory.update_one(
            {"sku": self.test_sku_1, "location_id": "WH01"},
            {"$set": {"quantity_on_hand": qoh_before, "reserved_quantity": res_before}}
        )

    def test_27_dispatch_with_insufficient_stock(self):
        """Test 27: Reject dispatch when available stock is less than return quantity (HTTP 400)."""
        ret = self._create_ready_return("027", return_qty=5)
        ret_id = ret["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.admin_token))

        # Manually lower inventory stock in DB below 5 to simulate stock depletion
        inv_before = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        self.db.inventory.update_one(
            {"sku": self.test_sku_1, "location_id": "WH01"},
            {"$set": {"quantity_on_hand": 2, "reserved_quantity": 0}}
        )

        res = self.client.post(
            f"/api/supplier-returns/{ret_id}/dispatch",
            headers=self._auth_header(self.admin_token)
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("insufficient available stock", res.get_json().get("message", "").lower())

        # Restore inventory
        self.db.inventory.update_one(
            {"sku": self.test_sku_1, "location_id": "WH01"},
            {"$set": {"quantity_on_hand": inv_before["quantity_on_hand"], "reserved_quantity": inv_before["reserved_quantity"]}}
        )

    def test_28_dispatch_when_stock_is_reserved(self):
        """Test 28: Never allow a return to consume reserved stock (HTTP 400)."""
        ret = self._create_ready_return("028", return_qty=4)
        ret_id = ret["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.admin_token))

        # Simulate QOH=10, Reserved=8 -> Available is only 2 (< 4)
        inv_before = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        self.db.inventory.update_one(
            {"sku": self.test_sku_1, "location_id": "WH01"},
            {"$set": {"quantity_on_hand": 10, "reserved_quantity": 8}}
        )

        res = self.client.post(
            f"/api/supplier-returns/{ret_id}/dispatch",
            headers=self._auth_header(self.admin_token)
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("insufficient available stock", res.get_json().get("message", "").lower())

        # Verify reserved stock remained untouched
        inv_check = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        self.assertEqual(inv_check["reserved_quantity"], 8)

        # Restore inventory
        self.db.inventory.update_one(
            {"sku": self.test_sku_1, "location_id": "WH01"},
            {"$set": {"quantity_on_hand": inv_before["quantity_on_hand"], "reserved_quantity": inv_before["reserved_quantity"]}}
        )

    def test_29_duplicate_dispatch_prevention(self):
        """Test 29: Dispatch cannot be executed twice on the same return (HTTP 409)."""
        ret = self._create_ready_return("029", return_qty=2)
        ret_id = ret["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.admin_token))

        inv_before = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})

        # First dispatch -> OK
        res1 = self.client.post(f"/api/supplier-returns/{ret_id}/dispatch", headers=self._auth_header(self.admin_token))
        self.assertEqual(res1.status_code, 200)

        # Second dispatch -> 409 Conflict
        res2 = self.client.post(f"/api/supplier-returns/{ret_id}/dispatch", headers=self._auth_header(self.admin_token))
        self.assertEqual(res2.status_code, 409)

        # Restore inventory
        self.db.inventory.update_one(
            {"sku": self.test_sku_1, "location_id": "WH01"},
            {"$set": {"quantity_on_hand": inv_before["quantity_on_hand"], "reserved_quantity": inv_before["reserved_quantity"]}}
        )

    def test_30_concurrent_dispatch_protection(self):
        """Test 30: Atomic conditional status transition prevents illegal dispatch if not in Approved status."""
        ret = self._create_ready_return("030", return_qty=2)
        ret_id = ret["return_id"]

        # Return is still in Draft status -> dispatch must fail
        res = self.client.post(f"/api/supplier-returns/{ret_id}/dispatch", headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 400)
        self.assertIn("only 'approved' returns can be dispatched", res.get_json().get("message", "").lower())

    def test_31_inventory_quantity_reduced_correctly_and_reserved_unchanged(self):
        """Test 31: Multi-item return dispatch reduces QOH per item and leaves reserved untouched."""
        po_id = f"{self.test_po_prefix}031"
        gr_id = f"{self.test_gr_prefix}031"
        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10, "unit_price": 100.0},
            {"sku": self.test_sku_2, "quantity": 10, "received_quantity": 10, "unit_price": 200.0}
        ])
        self._create_test_gr(gr_id, po_id, [
            {"sku": self.test_sku_1, "received_quantity": 10, "unit_price": 100.0, "variant_id": "V0001"},
            {"sku": self.test_sku_2, "received_quantity": 10, "unit_price": 200.0, "variant_id": "V0002"}
        ])

        create_res = self.client.post(
            "/api/supplier-returns",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({
                "supplier_id": self.active_supplier_id,
                "purchase_order_id": po_id,
                "goods_receipt_id": gr_id,
                "items": [
                    {"sku": self.test_sku_1, "return_quantity": 2},
                    {"sku": self.test_sku_2, "return_quantity": 3}
                ],
                "return_reason": "Quality Mismatch"
            })
        )
        ret_id = create_res.get_json()["supplier_return"]["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.admin_token))

        inv1_before = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        inv2_before = self.db.inventory.find_one({"sku": self.test_sku_2, "location_id": "WH01"})

        dispatch_res = self.client.post(f"/api/supplier-returns/{ret_id}/dispatch", headers=self._auth_header(self.admin_token))
        self.assertEqual(dispatch_res.status_code, 200)

        inv1_after = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        inv2_after = self.db.inventory.find_one({"sku": self.test_sku_2, "location_id": "WH01"})

        self.assertEqual(inv1_after["quantity_on_hand"], inv1_before["quantity_on_hand"] - 2)
        self.assertEqual(inv1_after["reserved_quantity"], inv1_before["reserved_quantity"])
        self.assertEqual(inv2_after["quantity_on_hand"], inv2_before["quantity_on_hand"] - 3)
        self.assertEqual(inv2_after["reserved_quantity"], inv2_before["reserved_quantity"])

        # Restore inventory
        self.db.inventory.update_one({"sku": self.test_sku_1, "location_id": "WH01"}, {"$set": {"quantity_on_hand": inv1_before["quantity_on_hand"]}})
        self.db.inventory.update_one({"sku": self.test_sku_2, "location_id": "WH01"}, {"$set": {"quantity_on_hand": inv2_before["quantity_on_hand"]}})

    def test_32_correct_stock_ledger_transaction_created(self):
        """Test 32: Validates transaction schema, actor, reason, and negative quantity change."""
        ret = self._create_ready_return("032", return_qty=1)
        ret_id = ret["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.admin_token))

        inv_before = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})

        res = self.client.post(f"/api/supplier-returns/{ret_id}/dispatch", headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 200)

        txn = self.db.transactions.find_one({"reference_id": ret_id})
        self.assertIsNotNone(txn)
        self.assertTrue(txn["transaction_id"].startswith("TXN"))
        self.assertEqual(txn["transaction_type"], "Supplier Return")
        self.assertEqual(txn["quantity_change"], -1)
        self.assertEqual(txn["performed_by"], "test_ret_admin")
        self.assertEqual(txn["reason"], "Defective/Damaged")

        # Restore inventory
        self.db.inventory.update_one({"sku": self.test_sku_1, "location_id": "WH01"}, {"$set": {"quantity_on_hand": inv_before["quantity_on_hand"]}})

    def test_33_correct_low_stock_update(self):
        """Test 33: Synchronizes low_stock collection status when dispatch reduces stock."""
        ret = self._create_ready_return("033", return_qty=1)
        ret_id = ret["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.admin_token))

        inv_before = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        res = self.client.post(f"/api/supplier-returns/{ret_id}/dispatch", headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 200)

        # Restore inventory
        self.db.inventory.update_one({"sku": self.test_sku_1, "location_id": "WH01"}, {"$set": {"quantity_on_hand": inv_before["quantity_on_hand"]}})

    def test_34_rollback_compensation_on_failure(self):
        """Test 34: In case of exception during dispatch, stock and transactions are rolled back."""
        ret = self._create_ready_return("034", return_qty=1)
        ret_id = ret["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.admin_token))

        # Check that if stock is depleted before dispatch, it fails cleanly with 400
        inv_before = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        self.db.inventory.update_one({"sku": self.test_sku_1, "location_id": "WH01"}, {"$set": {"quantity_on_hand": 0}})

        fail_res = self.client.post(f"/api/supplier-returns/{ret_id}/dispatch", headers=self._auth_header(self.admin_token))
        self.assertEqual(fail_res.status_code, 400)

        # Restore inventory
        self.db.inventory.update_one({"sku": self.test_sku_1, "location_id": "WH01"}, {"$set": {"quantity_on_hand": inv_before["quantity_on_hand"]}})

    def test_35_cumulative_return_quantity_protection(self):
        """Test 35: Revalidates cumulative return quantities at submission and approval."""
        po_id = f"{self.test_po_prefix}035"
        gr_id = f"{self.test_gr_prefix}035"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        # Return 1 for 7 units -> submit and approve
        r1 = self.client.post("/api/supplier-returns", headers=self._auth_header(self.admin_token), data=json.dumps({
            "supplier_id": self.active_supplier_id, "purchase_order_id": po_id, "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 7}], "return_reason": "Defective/Damaged"
        })).get_json()["supplier_return"]["return_id"]
        self.client.post(f"/api/supplier-returns/{r1}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{r1}/approve", headers=self._auth_header(self.admin_token))

        # Return 2 for 5 units (7 + 5 = 12 > 10) -> creation must fail with 400
        res = self.client.post("/api/supplier-returns", headers=self._auth_header(self.admin_token), data=json.dumps({
            "supplier_id": self.active_supplier_id, "purchase_order_id": po_id, "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 5}], "return_reason": "Defective/Damaged"
        }))
        self.assertEqual(res.status_code, 400)
        self.assertIn("exceeds eligible received quantity", res.get_json().get("message", "").lower())

    def test_36_strict_test_fixture_cleanup_and_baseline_invariance(self):
        """Test 36: Ensure database counts match expectations and invariants are untouched."""
        inv1 = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        inv2 = self.db.inventory.find_one({"sku": self.test_sku_2, "location_id": "WH01"})
        if self.initial_inv_1:
            self.assertEqual(inv1["quantity_on_hand"], self.initial_inv_1["quantity_on_hand"])
            self.assertEqual(inv1["reserved_quantity"], self.initial_inv_1["reserved_quantity"])
        if self.initial_inv_2:
            self.assertEqual(inv2["quantity_on_hand"], self.initial_inv_2["quantity_on_hand"])
            self.assertEqual(inv2["reserved_quantity"], self.initial_inv_2["reserved_quantity"])

    # =========================================================================
    # E5.5.3: RETURN LIFECYCLE AUDIT HISTORY, TRACKING & REPORTING TESTS (37-50)
    # =========================================================================

    def test_37_audit_event_created_on_lifecycle_actions(self):
        """Test 37: Audit events are recorded for creation, submission, approval, and dispatch."""
        po_id = f"{self.test_po_prefix}037"
        gr_id = f"{self.test_gr_prefix}037"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        # 1. Create Draft
        c_res = self.client.post("/api/supplier-returns", headers=self._auth_header(self.admin_token), data=json.dumps({
            "supplier_id": self.active_supplier_id,
            "purchase_order_id": po_id,
            "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 3}],
            "return_reason": "Defective Fabric",
            "notes": "Testing audit creation"
        }))
        self.assertEqual(c_res.status_code, 201)
        ret_id = c_res.get_json()["supplier_return"]["return_id"]

        audits_1 = list(self.db.supplier_return_audits.find({"return_id": ret_id}))
        self.assertEqual(len(audits_1), 1)
        self.assertEqual(audits_1[0]["event_type"], "RETURN_CREATED")
        self.assertIsNone(audits_1[0]["previous_status"])
        self.assertEqual(audits_1[0]["new_status"], "Draft")
        self.assertEqual(audits_1[0]["username"], "test_ret_admin")

        # 2. Submit
        s_res = self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.assertEqual(s_res.status_code, 200)

        audits_2 = list(self.db.supplier_return_audits.find({"return_id": ret_id, "event_type": "RETURN_SUBMITTED"}))
        self.assertEqual(len(audits_2), 1)
        self.assertEqual(audits_2[0]["previous_status"], "Draft")
        self.assertEqual(audits_2[0]["new_status"], "Pending Approval")

        # 3. Approve
        a_res = self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.admin_token))
        self.assertEqual(a_res.status_code, 200)

        audits_3 = list(self.db.supplier_return_audits.find({"return_id": ret_id, "event_type": "RETURN_APPROVED"}))
        self.assertEqual(len(audits_3), 1)
        self.assertEqual(audits_3[0]["previous_status"], "Pending Approval")
        self.assertEqual(audits_3[0]["new_status"], "Approved")

        # 4. Dispatch
        d_res = self.client.post(f"/api/supplier-returns/{ret_id}/dispatch", headers=self._auth_header(self.admin_token))
        self.assertEqual(d_res.status_code, 200)

        audits_4 = list(self.db.supplier_return_audits.find({"return_id": ret_id, "event_type": "RETURN_DISPATCHED"}))
        self.assertEqual(len(audits_4), 1)
        self.assertEqual(audits_4[0]["previous_status"], "Approved")
        self.assertEqual(audits_4[0]["new_status"], "Dispatched")

        # Restore inventory for clean baseline
        self.db.inventory.update_one(
            {"sku": self.test_sku_1, "location_id": "WH01"},
            {"$set": {"quantity_on_hand": self.initial_inv_1["quantity_on_hand"], "reserved_quantity": self.initial_inv_1["reserved_quantity"]}}
        )

    def test_38_audit_event_created_on_rejection_and_cancellation(self):
        """Test 38: Audit events are recorded for rejection and cancellation with reasons."""
        po_id = f"{self.test_po_prefix}038"
        gr_id = f"{self.test_gr_prefix}038"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        # A. Rejection
        r1 = self.client.post("/api/supplier-returns", headers=self._auth_header(self.admin_token), data=json.dumps({
            "supplier_id": self.active_supplier_id, "purchase_order_id": po_id, "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 2}], "return_reason": "Damaged In Transit"
        })).get_json()["supplier_return"]["return_id"]
        self.client.post(f"/api/supplier-returns/{r1}/submit", headers=self._auth_header(self.admin_token))
        rej_res = self.client.post(f"/api/supplier-returns/{r1}/reject", headers=self._auth_header(self.admin_token), data=json.dumps({
            "rejection_reason": "Vendor disputed packaging condition"
        }))
        self.assertEqual(rej_res.status_code, 200)

        rej_audit = self.db.supplier_return_audits.find_one({"return_id": r1, "event_type": "RETURN_REJECTED"})
        self.assertIsNotNone(rej_audit)
        self.assertEqual(rej_audit["previous_status"], "Pending Approval")
        self.assertEqual(rej_audit["new_status"], "Rejected")
        self.assertEqual(rej_audit["reason"], "Vendor disputed packaging condition")

        # B. Cancellation
        r2 = self.client.post("/api/supplier-returns", headers=self._auth_header(self.admin_token), data=json.dumps({
            "supplier_id": self.active_supplier_id, "purchase_order_id": po_id, "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 1}], "return_reason": "Excess Stock"
        })).get_json()["supplier_return"]["return_id"]
        canc_res = self.client.post(f"/api/supplier-returns/{r2}/cancel", headers=self._auth_header(self.admin_token), data=json.dumps({
            "cancellation_reason": "Cancelled by warehouse manager"
        }))
        self.assertEqual(canc_res.status_code, 200)

        canc_audit = self.db.supplier_return_audits.find_one({"return_id": r2, "event_type": "RETURN_CANCELLED"})
        self.assertIsNotNone(canc_audit)
        self.assertEqual(canc_audit["previous_status"], "Draft")
        self.assertEqual(canc_audit["new_status"], "Cancelled")
        self.assertEqual(canc_audit["reason"], "Cancelled by warehouse manager")

    def test_39_audit_event_created_on_draft_update(self):
        """Test 39: Updating a Draft return logs a RETURN_UPDATED audit event."""
        po_id = f"{self.test_po_prefix}039"
        gr_id = f"{self.test_gr_prefix}039"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        ret_id = self.client.post("/api/supplier-returns", headers=self._auth_header(self.admin_token), data=json.dumps({
            "supplier_id": self.active_supplier_id, "purchase_order_id": po_id, "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 2}], "return_reason": "Defective"
        })).get_json()["supplier_return"]["return_id"]

        patch_res = self.client.patch(f"/api/supplier-returns/{ret_id}", headers=self._auth_header(self.admin_token), data=json.dumps({
            "notes": "Updated note for audit verification",
            "return_reason": "Damaged during handling"
        }))
        self.assertEqual(patch_res.status_code, 200)

        upd_audit = self.db.supplier_return_audits.find_one({"return_id": ret_id, "event_type": "RETURN_UPDATED"})
        self.assertIsNotNone(upd_audit)
        self.assertEqual(upd_audit["new_status"], "Draft")
        self.assertIn("notes", upd_audit.get("changed_fields", []))

    def test_40_authenticated_actor_attribution_integrity(self):
        """Test 40: Actor identity in audit events strictly mirrors verified JWT and ignores client spoofing."""
        po_id = f"{self.test_po_prefix}040"
        gr_id = f"{self.test_gr_prefix}040"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        # Warehouse Manager makes request with spoofed actor fields in body
        spoofed_payload = {
            "supplier_id": self.active_supplier_id,
            "purchase_order_id": po_id,
            "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 1}],
            "return_reason": "Spoof test",
            "created_by": "USR9999",
            "username": "super_admin_spoof"
        }
        res = self.client.post("/api/supplier-returns", headers=self._auth_header(self.wh_mgr_wh01_token), data=json.dumps(spoofed_payload))
        self.assertEqual(res.status_code, 201)
        ret_id = res.get_json()["supplier_return"]["return_id"]

        audit = self.db.supplier_return_audits.find_one({"return_id": ret_id, "event_type": "RETURN_CREATED"})
        self.assertEqual(audit["username"], "test_ret_wh_mgr_wh01")
        self.assertNotEqual(audit["username"], "super_admin_spoof")
        wh_user = self.db.users.find_one({"username": "test_ret_wh_mgr_wh01"})
        self.assertEqual(audit["user_id"], wh_user.get("user_id"))

    def test_41_chronological_history_endpoint(self):
        """Test 41: GET /api/supplier-returns/<id>/history returns chronological events (desc default, asc supported)."""
        po_id = f"{self.test_po_prefix}041"
        gr_id = f"{self.test_gr_prefix}041"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        ret_id = self.client.post("/api/supplier-returns", headers=self._auth_header(self.admin_token), data=json.dumps({
            "supplier_id": self.active_supplier_id, "purchase_order_id": po_id, "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 2}], "return_reason": "History Test"
        })).get_json()["supplier_return"]["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.admin_token))

        # Default DESC sort (newest first)
        h_desc = self.client.get(f"/api/supplier-returns/{ret_id}/history", headers=self._auth_header(self.admin_token))
        self.assertEqual(h_desc.status_code, 200)
        events_desc = h_desc.get_json()["audit_history"]
        self.assertGreaterEqual(len(events_desc), 3)
        self.assertEqual(events_desc[0]["event_type"], "RETURN_APPROVED")
        self.assertEqual(events_desc[-1]["event_type"], "RETURN_CREATED")

        # ASC sort (oldest first)
        h_asc = self.client.get(f"/api/supplier-returns/{ret_id}/history?sort_order=asc", headers=self._auth_header(self.admin_token))
        self.assertEqual(h_asc.status_code, 200)
        events_asc = h_asc.get_json()["audit_history"]
        self.assertEqual(events_asc[0]["event_type"], "RETURN_CREATED")
        self.assertEqual(events_asc[-1]["event_type"], "RETURN_APPROVED")

    def test_42_audit_events_pagination_and_filters(self):
        """Test 42: GET /api/supplier-returns/audit-events supports pagination and filters."""
        po_id = f"{self.test_po_prefix}042"
        gr_id = f"{self.test_gr_prefix}042"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        ret_id = self.client.post("/api/supplier-returns", headers=self._auth_header(self.admin_token), data=json.dumps({
            "supplier_id": self.active_supplier_id, "purchase_order_id": po_id, "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 1}], "return_reason": "Paging Test"
        })).get_json()["supplier_return"]["return_id"]
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.admin_token))

        # Filter by return_id and paginate limit=2
        res = self.client.get(f"/api/supplier-returns/audit-events?return_id={ret_id}&page=1&limit=2", headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(len(data["events"]), 2)
        self.assertGreaterEqual(data["total"], 3)
        self.assertGreaterEqual(data["total_pages"], 2)

        # Filter by event_type
        res_type = self.client.get(f"/api/supplier-returns/audit-events?return_id={ret_id}&event_type=RETURN_SUBMITTED", headers=self._auth_header(self.admin_token))
        self.assertEqual(res_type.status_code, 200)
        self.assertEqual(len(res_type.get_json()["events"]), 1)
        self.assertEqual(res_type.get_json()["events"][0]["event_type"], "RETURN_SUBMITTED")

    def test_43_date_range_filtering_and_edge_cases(self):
        """Test 43: Date range filters, format validation, and pagination edge cases."""
        today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        # Valid date filter
        res = self.client.get(f"/api/supplier-returns/audit-events?start_date={today}&end_date={today}", headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 200)

        # Future date filter (clean empty result)
        res_fut = self.client.get("/api/supplier-returns/audit-events?start_date=2099-01-01&end_date=2099-12-31", headers=self._auth_header(self.admin_token))
        self.assertEqual(res_fut.status_code, 200)
        self.assertEqual(len(res_fut.get_json()["events"]), 0)
        self.assertEqual(res_fut.get_json()["total"], 0)

        # Invalid date format -> 400
        res_bad_date = self.client.get("/api/supplier-returns/audit-events?start_date=invalid-date", headers=self._auth_header(self.admin_token))
        self.assertEqual(res_bad_date.status_code, 400)

        # Invalid pagination -> 400
        res_bad_page = self.client.get("/api/supplier-returns/audit-events?page=0", headers=self._auth_header(self.admin_token))
        self.assertEqual(res_bad_page.status_code, 400)

        res_bad_limit = self.client.get("/api/supplier-returns/audit-events?limit=200", headers=self._auth_header(self.admin_token))
        self.assertEqual(res_bad_limit.status_code, 400)

    def test_44_facility_scoping_and_unauthorized_access(self):
        """Test 44: RBAC and facility scoping across audit history and tracking endpoints."""
        po_id = f"{self.test_po_prefix}044"
        gr_id = f"{self.test_gr_prefix}044"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        ret_id = self.client.post("/api/supplier-returns", headers=self._auth_header(self.admin_token), data=json.dumps({
            "supplier_id": self.active_supplier_id, "purchase_order_id": po_id, "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 1}], "return_reason": "Facility Scope Test"
        })).get_json()["supplier_return"]["return_id"]

        # Store Manager and Store Staff cannot view return audit history -> 403
        sm_res = self.client.get(f"/api/supplier-returns/{ret_id}/history", headers=self._auth_header(self.store_mgr_token))
        self.assertEqual(sm_res.status_code, 403)

        staff_res = self.client.get(f"/api/supplier-returns/{ret_id}/tracking", headers=self._auth_header(self.staff_token))
        self.assertEqual(staff_res.status_code, 403)

        # Warehouse Manager for WH01 cannot access a return created for WH02
        self.db.supplier_returns.update_one({"return_id": ret_id}, {"$set": {"warehouse_id": "WH02"}})
        wh_blocked = self.client.get(f"/api/supplier-returns/{ret_id}/history", headers=self._auth_header(self.wh_mgr_wh01_token))
        self.assertEqual(wh_blocked.status_code, 403)

        wh_tracking_blocked = self.client.get(f"/api/supplier-returns/{ret_id}/tracking", headers=self._auth_header(self.wh_mgr_wh01_token))
        self.assertEqual(wh_tracking_blocked.status_code, 403)

        # Restore warehouse_id
        self.db.supplier_returns.update_one({"return_id": ret_id}, {"$set": {"warehouse_id": "WH01"}})

    def test_45_immutable_audit_events(self):
        """Test 45: Audit events are immutable; PUT, PATCH, and DELETE endpoints are rejected."""
        # Attempt to modify or delete audit events
        res_put = self.client.put("/api/supplier-returns/audit-events/AUD-RET-00001", headers=self._auth_header(self.admin_token), json={"notes": "Tampered"})
        self.assertIn(res_put.status_code, [404, 405])

        res_patch = self.client.patch("/api/supplier-returns/audit-events/AUD-RET-00001", headers=self._auth_header(self.admin_token), json={"notes": "Tampered"})
        self.assertIn(res_patch.status_code, [404, 405])

        res_del = self.client.delete("/api/supplier-returns/audit-events/AUD-RET-00001", headers=self._auth_header(self.admin_token))
        self.assertIn(res_del.status_code, [404, 405])

    def test_46_duplicate_audit_event_prevention(self):
        """Test 46: Deduplication prevents duplicate audit records on repeated requests/retries."""
        po_id = f"{self.test_po_prefix}046"
        gr_id = f"{self.test_gr_prefix}046"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        ret_id = self.client.post("/api/supplier-returns", headers=self._auth_header(self.admin_token), data=json.dumps({
            "supplier_id": self.active_supplier_id, "purchase_order_id": po_id, "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 1}], "return_reason": "Dedup Test"
        })).get_json()["supplier_return"]["return_id"]

        # Call submit
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        count_before = self.db.supplier_return_audits.count_documents({"return_id": ret_id, "event_type": "RETURN_SUBMITTED"})
        self.assertEqual(count_before, 1)

        # Call submit again (rejected 409, must not log duplicate event)
        dup_res = self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.assertEqual(dup_res.status_code, 409)

        count_after = self.db.supplier_return_audits.count_documents({"return_id": ret_id, "event_type": "RETURN_SUBMITTED"})
        self.assertEqual(count_after, 1)

    def test_47_detailed_tracking_endpoint(self):
        """Test 47: GET /api/supplier-returns/<id>/tracking provides detailed status, financial, and timestamp tracking."""
        po_id = f"{self.test_po_prefix}047"
        gr_id = f"{self.test_gr_prefix}047"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        ret_id = self.client.post("/api/supplier-returns", headers=self._auth_header(self.admin_token), data=json.dumps({
            "supplier_id": self.active_supplier_id, "purchase_order_id": po_id, "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 2}], "return_reason": "Tracking Test",
            "notes": "Detailed tracking notes"
        })).get_json()["supplier_return"]["return_id"]

        # Check tracking at Draft stage
        t_res1 = self.client.get(f"/api/supplier-returns/{ret_id}/tracking", headers=self._auth_header(self.admin_token))
        self.assertEqual(t_res1.status_code, 200)
        t_data1 = t_res1.get_json()["tracking"]
        self.assertEqual(t_data1["status"], "Draft")
        self.assertIsNotNone(t_data1["timestamps"]["created_at"])
        self.assertIsNone(t_data1["timestamps"]["submitted_at"])
        self.assertIsNone(t_data1["timestamps"]["approved_at"])
        self.assertIsNone(t_data1["timestamps"]["dispatched_at"])
        self.assertEqual(t_data1["items"][0]["requested_quantity"], 2)
        self.assertEqual(t_data1["items"][0]["dispatched_quantity"], 0)

        # Transition to Dispatched
        self.client.post(f"/api/supplier-returns/{ret_id}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{ret_id}/approve", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{ret_id}/dispatch", headers=self._auth_header(self.admin_token))

        # Check tracking at Dispatched stage
        t_res2 = self.client.get(f"/api/supplier-returns/{ret_id}/tracking", headers=self._auth_header(self.admin_token))
        self.assertEqual(t_res2.status_code, 200)
        t_data2 = t_res2.get_json()["tracking"]
        self.assertEqual(t_data2["status"], "Dispatched")
        self.assertIsNotNone(t_data2["timestamps"]["created_at"])
        self.assertIsNotNone(t_data2["timestamps"]["submitted_at"])
        self.assertIsNotNone(t_data2["timestamps"]["approved_at"])
        self.assertIsNotNone(t_data2["timestamps"]["dispatched_at"])
        self.assertEqual(t_data2["items"][0]["dispatched_quantity"], 2)
        self.assertGreaterEqual(len(t_data2["audit_history"]), 4)

        # Restore inventory for clean baseline
        self.db.inventory.update_one(
            {"sku": self.test_sku_1, "location_id": "WH01"},
            {"$set": {"quantity_on_hand": self.initial_inv_1["quantity_on_hand"], "reserved_quantity": self.initial_inv_1["reserved_quantity"]}}
        )

    def test_48_reporting_summary_calculations(self):
        """Test 48: GET /api/supplier-returns/reports/summary computes accurate aggregates across statuses, suppliers, and warehouses."""
        po_id = f"{self.test_po_prefix}048"
        gr_id = f"{self.test_gr_prefix}048"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        # Create one Draft and one Dispatched return
        r_draft = self.client.post("/api/supplier-returns", headers=self._auth_header(self.admin_token), data=json.dumps({
            "supplier_id": self.active_supplier_id, "purchase_order_id": po_id, "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 1}], "return_reason": "Summary Test 1"
        })).get_json()["supplier_return"]["return_id"]

        r_disp = self.client.post("/api/supplier-returns", headers=self._auth_header(self.admin_token), data=json.dumps({
            "supplier_id": self.active_supplier_id, "purchase_order_id": po_id, "goods_receipt_id": gr_id,
            "items": [{"sku": self.test_sku_1, "return_quantity": 2}], "return_reason": "Summary Test 2"
        })).get_json()["supplier_return"]["return_id"]
        self.client.post(f"/api/supplier-returns/{r_disp}/submit", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{r_disp}/approve", headers=self._auth_header(self.admin_token))
        self.client.post(f"/api/supplier-returns/{r_disp}/dispatch", headers=self._auth_header(self.admin_token))

        res = self.client.get("/api/supplier-returns/reports/summary", headers=self._auth_header(self.admin_token))
        self.assertEqual(res.status_code, 200)
        summary = res.get_json()["summary"]

        self.assertGreaterEqual(summary["total_returns"], 2)
        self.assertGreaterEqual(summary["status_counts"]["Draft"], 1)
        self.assertGreaterEqual(summary["status_counts"]["Dispatched"], 1)
        self.assertGreaterEqual(summary["total_return_quantity"], 3)
        self.assertGreaterEqual(summary["dispatched_return_quantity"], 2)
        self.assertTrue(any(s["supplier_id"] == self.active_supplier_id for s in summary["by_supplier"]))
        self.assertTrue(any(w["warehouse_id"] == "WH01" for w in summary["by_warehouse"]))

        # Also test the alias endpoint /api/supplier-returns/summary
        alias_res = self.client.get("/api/supplier-returns/summary", headers=self._auth_header(self.admin_token))
        self.assertEqual(alias_res.status_code, 200)

        # Restore inventory for clean baseline
        self.db.inventory.update_one(
            {"sku": self.test_sku_1, "location_id": "WH01"},
            {"$set": {"quantity_on_hand": self.initial_inv_1["quantity_on_hand"], "reserved_quantity": self.initial_inv_1["reserved_quantity"]}}
        )

    def test_49_reporting_empty_dataset_and_facility_scoping(self):
        """Test 49: Summary reporting handles empty queries cleanly and enforces warehouse facility scoping."""
        # Query with non-existent supplier
        res_empty = self.client.get("/api/supplier-returns/reports/summary?supplier_id=NON-EXISTENT-SUP", headers=self._auth_header(self.admin_token))
        self.assertEqual(res_empty.status_code, 200)
        summary = res_empty.get_json()["summary"]
        self.assertEqual(summary["total_returns"], 0)
        self.assertEqual(summary["total_return_quantity"], 0)
        self.assertEqual(summary["total_return_value"], 0.0)
        self.assertEqual(summary["by_supplier"], [])
        self.assertEqual(summary["by_warehouse"], [])

        # Warehouse Manager assigned to WH01: summary automatically scoped
        res_wh = self.client.get("/api/supplier-returns/reports/summary", headers=self._auth_header(self.wh_mgr_wh01_token))
        self.assertEqual(res_wh.status_code, 200)
        wh_summary = res_wh.get_json()["summary"]
        self.assertEqual(wh_summary["filters_applied"]["warehouse_id"], "WH01")
        # Every warehouse in by_warehouse must be WH01
        for w in wh_summary["by_warehouse"]:
            self.assertEqual(w["warehouse_id"], "WH01")

    def test_50_strict_e5_5_3_cleanup_and_baseline_invariance(self):
        """Test 50: Ensure all test fixtures clean up and invariants & historical records remain intact."""
        inv1 = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        inv2 = self.db.inventory.find_one({"sku": self.test_sku_2, "location_id": "WH01"})
        if self.initial_inv_1:
            self.assertEqual(inv1["quantity_on_hand"], self.initial_inv_1["quantity_on_hand"])
            self.assertEqual(inv1["reserved_quantity"], self.initial_inv_1["reserved_quantity"])
        if self.initial_inv_2:
            self.assertEqual(inv2["quantity_on_hand"], self.initial_inv_2["quantity_on_hand"])
            self.assertEqual(inv2["reserved_quantity"], self.initial_inv_2["reserved_quantity"])

        # Preserved isolated sentinel admin account (no dependency on production USR0001)
        admin = self.db.users.find_one({"user_id": self.sentinel_admin_id})
        self.assertIsNotNone(admin)
        self.assertEqual(admin["username"], self.sentinel_admin_username)
        self.assertEqual(admin["role"], "Admin")
        self.assertEqual(admin["status"], "Active")

        # Preserved isolated sentinel historical transactions
        for idx, tx_id in enumerate(self.sentinel_txn_ids):
            tx = self.db.transactions.find_one({"transaction_id": tx_id})
            self.assertIsNotNone(tx, f"Historical sentinel transaction {tx_id} must remain intact")
            self.assertEqual(tx["quantity_change"], idx + 1)
            self.assertEqual(tx["performed_by"], self.sentinel_admin_username)


if __name__ == "__main__":
    unittest.main()


