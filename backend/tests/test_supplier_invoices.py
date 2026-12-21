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
    ensure_invoice_indexes,
    ensure_payment_indexes
)


class SupplierInvoicesTestCase(unittest.TestCase):
    """
    Test suite for E5.4 — Supplier Invoice Management:
    1. Successful invoice creation (Draft/Unpaid).
    2. Invoice linked to correct supplier and PO.
    3. Invoice linked to valid goods receipts.
    4. Reject incorrect supplier (HTTP 400).
    5. Reject invalid PO (HTTP 404).
    6. Reject goods receipt belonging to another PO (HTTP 400).
    7. Reject invoicing quantities greater than received quantities (HTTP 400).
    8. Reject duplicate supplier invoice number for the same supplier (HTTP 409).
    9. Validate subtotal, tax, discount, and total calculation.
    10. Reject negative financial values (HTTP 400).
    11. Reject invalid due date (due_date < invoice_date) (HTTP 400).
    12. Prevent aggregate invoiced quantities from exceeding received quantities (HTTP 400).
    13. Verify Warehouse Manager facility scoping (HTTP 403).
    14. Verify Store Manager and Store Staff rejection (HTTP 403).
    15. Verify zero inventory modification invariant.
    """

    test_usernames = [
        "test_inv_admin",
        "test_inv_wh_mgr_wh01",
        "test_inv_store_mgr",
        "test_inv_staff"
    ]

    test_inv_prefix = "TEST-INV-"
    test_po_prefix = "TEST-INV-PO-"
    test_gr_prefix = "TEST-INV-GR-"
    test_sup_prefix = "TEST-INV-SUP-"
    test_sku_1 = "URB-001-BLA-S"
    test_sku_2 = "URB-001-BLA-M"

    @classmethod
    def clean_test_fixtures(cls):
        """Clean all test invoices, payments, GRs, POs, suppliers, and test users using exact prefixes."""
        if cls.db is not None:
            # Delete test invoices
            cls.db.supplier_invoices.delete_many({
                "$or": [
                    {"invoice_id": {"$regex": f"^{cls.test_inv_prefix}"}},
                    {"purchase_order_id": {"$regex": f"^{cls.test_po_prefix}"}},
                    {"supplier_id": {"$regex": f"^{cls.test_sup_prefix}"}},
                    {"created_by_name": {"$in": cls.test_usernames}}
                ]
            })
            # Delete test payments
            cls.db.supplier_payments.delete_many({
                "$or": [
                    {"supplier_id": {"$regex": f"^{cls.test_sup_prefix}"}},
                    {"recorded_by_name": {"$in": cls.test_usernames}}
                ]
            })
            # Delete test goods receipts
            cls.db.goods_receipts.delete_many({
                "$or": [
                    {"goods_receipt_id": {"$regex": f"^{cls.test_gr_prefix}"}},
                    {"purchase_order_id": {"$regex": f"^{cls.test_po_prefix}"}},
                    {"supplier_id": {"$regex": f"^{cls.test_sup_prefix}"}},
                    {"received_by_name": {"$in": cls.test_usernames}}
                ]
            })
            # Delete test purchase orders
            cls.db.purchase_orders.delete_many({
                "$or": [
                    {"purchase_order_id": {"$regex": f"^{cls.test_po_prefix}"}},
                    {"supplier_id": {"$regex": f"^{cls.test_sup_prefix}"}},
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
            raise RuntimeError("Database connection unavailable for supplier invoice tests.")

        ensure_auth_indexes(cls.db)
        ensure_supplier_indexes(cls.db)
        ensure_po_indexes(cls.db)
        ensure_gr_indexes(cls.db)
        ensure_invoice_indexes(cls.db)
        ensure_payment_indexes(cls.db)

        # Record initial inventory state for invariant verification
        cls.initial_inv_1 = cls.db.inventory.find_one({"sku": cls.test_sku_1, "location_id": "WH01"})
        cls.initial_txn_count = cls.db.transactions.count_documents({})

        # Clean prior leftovers
        cls.clean_test_fixtures()

        # Ensure required WH01 location exists with canonical location_type
        cls.db.locations.update_one(
            {"location_id": "WH01"},
            {"$set": {"location_id": "WH01", "location_name": "Central Warehouse", "location_type": "Warehouse", "type": "Warehouse", "city": "Bengaluru"}},
            upsert=True
        )

        # Provision test users
        cls.admin_token = cls._create_user_and_token("test_inv_admin", "Admin", "all")
        cls.wh_mgr_wh01_token = cls._create_user_and_token("test_inv_wh_mgr_wh01", "Warehouse Manager", "WH01")
        cls.store_mgr_token = cls._create_user_and_token("test_inv_store_mgr", "Store Manager", "ST01")
        cls.staff_token = cls._create_user_and_token("test_inv_staff", "Store Staff", "ST01")

        # Provision test suppliers
        cls.supplier_id = f"{cls.test_sup_prefix}001"
        cls.db.suppliers.insert_one({
            "supplier_id": cls.supplier_id,
            "supplier_name": "Raymond Textile Mills Ltd",
            "contact_person": "Gaurav Singhania",
            "email": "gaurav@raymondtextiles.com",
            "phone": "+91 98200 12345",
            "address": "Jekegram, Pokhran Road",
            "city": "Thane",
            "state": "Maharashtra",
            "pincode": "400606",
            "gst_number": "27AAACR1234F1Z1",
            "status": "Active",
            "created_by": "test_inv_admin",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

        cls.other_supplier_id = f"{cls.test_sup_prefix}002"
        cls.db.suppliers.insert_one({
            "supplier_id": cls.other_supplier_id,
            "supplier_name": "Arvind Mills Fabrics",
            "contact_person": "Sanjay Lalbhai",
            "email": "sanjay@arvindmills.com",
            "phone": "+91 79222 67890",
            "address": "Naroda Road",
            "city": "Ahmedabad",
            "state": "Gujarat",
            "pincode": "380025",
            "gst_number": "24AAACA5678B1Z2",
            "status": "Active",
            "created_by": "test_inv_admin",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

    @classmethod
    def tearDownClass(cls):
        cls.clean_test_fixtures()

    @classmethod
    def _create_user_and_token(cls, username, role, facility_id):
        user_doc = create_user_account(
            db=cls.db,
            username=username,
            plain_password="StrongPassword#123",
            role=role,
            facility_id=facility_id,
            created_by="Test Invoice Runner"
        )
        return generate_access_token(user_doc)

    def _auth_header(self, token):
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def _create_test_po(self, po_id, items, status="Received", dest="WH01", supplier_id=None):
        supp_id = supplier_id or self.supplier_id
        supp_name = "Raymond Textile Mills Ltd" if supp_id == self.supplier_id else "Arvind Mills Fabrics"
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
            "created_by": "test_inv_admin",
            "approved_by": "test_inv_admin",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
        self.db.purchase_orders.insert_one(po_doc)
        return po_doc

    def _create_test_gr(self, gr_id, po_id, items, dest="WH01", supplier_id=None):
        supp_id = supplier_id or self.supplier_id
        supp_name = "Raymond Textile Mills Ltd" if supp_id == self.supplier_id else "Arvind Mills Fabrics"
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
            "received_by_name": "test_inv_admin",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
        self.db.goods_receipts.insert_one(gr_doc)
        return gr_doc

    # -------------------------------------------------------------
    # Test Cases
    # -------------------------------------------------------------

    def test_01_successful_invoice_creation(self):
        """Test 1: Successful invoice creation with status Unpaid and matching financials."""
        po_id = f"{self.test_po_prefix}001"
        gr_id = f"{self.test_gr_prefix}001"
        self._create_test_po(po_id, [{
            "sku": self.test_sku_1,
            "product_name": "Classic Cotton T-Shirt",
            "quantity": 50,
            "received_quantity": 50,
            "unit_price": 250.0,
            "line_total": 12500.0
        }], status="Received")

        self._create_test_gr(gr_id, po_id, [{
            "sku": self.test_sku_1,
            "received_quantity": 50,
            "unit_price": 250.0
        }])

        payload = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": "RAY-INV-2026-001",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=30)).isoformat(),
            "goods_receipt_ids": [gr_id],
            "items": [
                {"sku": self.test_sku_1, "quantity": 50, "unit_price": 250.0}
            ],
            "tax_amount": 625.0, # 5% GST
            "discount_amount": 125.0,
            "notes": "Standard terms 30 days"
        }

        res = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        inv = data.get("invoice")
        self.assertIsNotNone(inv)
        self.assertEqual(inv["supplier_id"], self.supplier_id)
        self.assertEqual(inv["purchase_order_id"], po_id)
        self.assertEqual(inv["subtotal"], 12500.0)
        self.assertEqual(inv["tax_amount"], 625.0)
        self.assertEqual(inv["discount_amount"], 125.0)
        self.assertEqual(inv["total_amount"], 13000.0) # 12500 + 625 - 125
        self.assertEqual(inv["paid_amount"], 0.0)
        self.assertEqual(inv["outstanding_amount"], 13000.0)
        self.assertEqual(inv["payment_status"], "Unpaid")

    def test_02_invoice_linked_to_correct_supplier_and_po(self):
        """Test 2: Invoice is strictly linked to matching supplier and PO."""
        po_id = f"{self.test_po_prefix}002"
        gr_id = f"{self.test_gr_prefix}002"
        self._create_test_po(po_id, [{
            "sku": self.test_sku_2,
            "product_name": "Classic Cotton T-Shirt M",
            "quantity": 20,
            "received_quantity": 20,
            "unit_price": 260.0
        }], status="Received")

        self._create_test_gr(gr_id, po_id, [{
            "sku": self.test_sku_2,
            "received_quantity": 20,
            "unit_price": 260.0
        }])

        payload = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": "RAY-INV-2026-002",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=15)).isoformat(),
            "goods_receipt_ids": [gr_id],
            "items": [{"sku": self.test_sku_2, "quantity": 20}]
        }

        res = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 201)
        inv = res.get_json()["invoice"]
        self.assertEqual(inv["supplier_id"], self.supplier_id)
        self.assertEqual(inv["supplier_name"], "Raymond Textile Mills Ltd")
        self.assertEqual(inv["purchase_order_id"], po_id)

    def test_03_invoice_linked_to_valid_goods_receipts(self):
        """Test 3: Invoice records and displays linked goods receipts."""
        po_id = f"{self.test_po_prefix}003"
        gr_1 = f"{self.test_gr_prefix}003A"
        gr_2 = f"{self.test_gr_prefix}003B"

        self._create_test_po(po_id, [{
            "sku": self.test_sku_1,
            "quantity": 30,
            "received_quantity": 30,
            "unit_price": 200.0
        }], status="Received")

        self._create_test_gr(gr_1, po_id, [{"sku": self.test_sku_1, "received_quantity": 15, "unit_price": 200.0}])
        self._create_test_gr(gr_2, po_id, [{"sku": self.test_sku_1, "received_quantity": 15, "unit_price": 200.0}])

        payload = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": "RAY-INV-2026-003",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=20)).isoformat(),
            "goods_receipt_ids": [gr_1, gr_2],
            "items": [{"sku": self.test_sku_1, "quantity": 30, "unit_price": 200.0}]
        }

        res = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 201)
        inv = res.get_json()["invoice"]
        self.assertEqual(set(inv["goods_receipt_ids"]), {gr_1, gr_2})

    def test_04_reject_incorrect_supplier(self):
        """Test 4: Reject invoice when supplier_id does not match PO's supplier (HTTP 400)."""
        po_id = f"{self.test_po_prefix}004"
        gr_id = f"{self.test_gr_prefix}004"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}], supplier_id=self.supplier_id)
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}], supplier_id=self.supplier_id)

        payload = {
            "supplier_id": self.other_supplier_id, # Deliberately wrong supplier!
            "purchase_order_id": po_id,
            "supplier_invoice_number": "ARV-INV-FAIL-001",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=30)).isoformat(),
            "goods_receipt_ids": [gr_id],
            "items": [{"sku": self.test_sku_1, "quantity": 10}]
        }

        res = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("does not match", res.get_json().get("message", "").lower())

    def test_05_reject_invalid_po(self):
        """Test 5: Reject invoice when PO does not exist (HTTP 404)."""
        payload = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": "NON_EXISTENT_PO_9999",
            "supplier_invoice_number": "RAY-INV-FAIL-002",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=30)).isoformat(),
            "goods_receipt_ids": ["GR0001"],
            "items": [{"sku": self.test_sku_1, "quantity": 10}]
        }

        res = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 404)

    def test_06_reject_goods_receipt_belonging_to_another_po(self):
        """Test 6: Reject invoice when goods receipt belongs to a different PO (HTTP 400)."""
        po_id_a = f"{self.test_po_prefix}006A"
        po_id_b = f"{self.test_po_prefix}006B"
        gr_id_b = f"{self.test_gr_prefix}006B"

        self._create_test_po(po_id_a, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_po(po_id_b, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id_b, po_id_b, [{"sku": self.test_sku_1, "received_quantity": 10}])

        payload = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id_a, # Trying to claim GR from po_id_b against po_id_a
            "supplier_invoice_number": "RAY-INV-MISMATCH-006",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=30)).isoformat(),
            "goods_receipt_ids": [gr_id_b],
            "items": [{"sku": self.test_sku_1, "quantity": 10}]
        }

        res = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("belongs to purchase order", res.get_json().get("message", "").lower())

    def test_07_reject_invoicing_quantities_greater_than_received_quantities(self):
        """Test 7: Reject invoice when invoiced quantity exceeds received quantity (HTTP 400)."""
        po_id = f"{self.test_po_prefix}007"
        gr_id = f"{self.test_gr_prefix}007"

        self._create_test_po(po_id, [{
            "sku": self.test_sku_1,
            "quantity": 10,
            "received_quantity": 10,
            "unit_price": 200.0
        }], status="Received")

        self._create_test_gr(gr_id, po_id, [{
            "sku": self.test_sku_1,
            "received_quantity": 10, # Only 10 received
            "unit_price": 200.0
        }])

        payload = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": "RAY-INV-EXCEED-007",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=30)).isoformat(),
            "goods_receipt_ids": [gr_id],
            "items": [{"sku": self.test_sku_1, "quantity": 25}] # Trying to bill for 25 units!
        }

        res = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("exceeds uninvoiced received quantity", res.get_json().get("message", "").lower())

    def test_08_reject_duplicate_supplier_invoice_number(self):
        """Test 8: Reject duplicate supplier_invoice_number for the same supplier (HTTP 409)."""
        po_id = f"{self.test_po_prefix}008"
        gr_id = f"{self.test_gr_prefix}008"
        dup_number = "RAY-DUP-INVOICE-008"

        self._create_test_po(po_id, [{
            "sku": self.test_sku_1,
            "quantity": 20,
            "received_quantity": 20,
            "unit_price": 150.0
        }], status="Received")

        self._create_test_gr(gr_id, po_id, [{
            "sku": self.test_sku_1,
            "received_quantity": 20,
            "unit_price": 150.0
        }])

        payload = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": dup_number,
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=30)).isoformat(),
            "goods_receipt_ids": [gr_id],
            "items": [{"sku": self.test_sku_1, "quantity": 10}]
        }

        # First creation succeeds
        res1 = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res1.status_code, 201)

        # Second creation with identical supplier and invoice number must fail with 409 Conflict
        res2 = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res2.status_code, 409)

    def test_09_validate_subtotal_tax_discount_and_total_calculation(self):
        """Test 9: Recalculates subtotal, tax, discount, and total precisely on backend."""
        po_id = f"{self.test_po_prefix}009"
        gr_id = f"{self.test_gr_prefix}009"

        self._create_test_po(po_id, [
            {"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10, "unit_price": 150.0},
            {"sku": self.test_sku_2, "quantity": 5, "received_quantity": 5, "unit_price": 300.0}
        ], status="Received")

        self._create_test_gr(gr_id, po_id, [
            {"sku": self.test_sku_1, "received_quantity": 10, "unit_price": 150.0},
            {"sku": self.test_sku_2, "received_quantity": 5, "unit_price": 300.0}
        ])

        # Subtotal should be 10*150 (1500) + 5*300 (1500) = 3000.00
        # Tax = 150.00, Discount = 50.00 -> Total = 3100.00
        payload = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": "RAY-INV-MATH-009",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=25)).isoformat(),
            "goods_receipt_ids": [gr_id],
            "items": [
                {"sku": self.test_sku_1, "quantity": 10, "unit_price": 150.0},
                {"sku": self.test_sku_2, "quantity": 5, "unit_price": 300.0}
            ],
            "tax_amount": 150.0,
            "discount_amount": 50.0
        }

        res = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 201)
        inv = res.get_json()["invoice"]
        self.assertEqual(inv["subtotal"], 3000.0)
        self.assertEqual(inv["tax_amount"], 150.0)
        self.assertEqual(inv["discount_amount"], 50.0)
        self.assertEqual(inv["total_amount"], 3100.0)

    def test_10_reject_negative_financial_values(self):
        """Test 10: Reject negative tax or discount values (HTTP 400)."""
        po_id = f"{self.test_po_prefix}010"
        gr_id = f"{self.test_gr_prefix}010"

        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 5, "received_quantity": 5}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 5}])

        # Negative tax
        payload_tax = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": "RAY-NEG-TAX-010",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=30)).isoformat(),
            "goods_receipt_ids": [gr_id],
            "items": [{"sku": self.test_sku_1, "quantity": 5}],
            "tax_amount": -50.0
        }
        res_tax = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload_tax)
        )
        self.assertEqual(res_tax.status_code, 400)

        # Negative discount
        payload_disc = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": "RAY-NEG-DISC-010",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=30)).isoformat(),
            "goods_receipt_ids": [gr_id],
            "items": [{"sku": self.test_sku_1, "quantity": 5}],
            "discount_amount": -20.0
        }
        res_disc = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload_disc)
        )
        self.assertEqual(res_disc.status_code, 400)

    def test_11_reject_invalid_due_date(self):
        """Test 11: Reject due date earlier than invoice date (HTTP 400)."""
        po_id = f"{self.test_po_prefix}011"
        gr_id = f"{self.test_gr_prefix}011"

        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 5, "received_quantity": 5}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 5}])

        payload = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": "RAY-BAD-DATE-011",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=15)).isoformat(), # Earlier than invoice_date!
            "goods_receipt_ids": [gr_id],
            "items": [{"sku": self.test_sku_1, "quantity": 5}]
        }

        res = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("due date cannot be earlier", res.get_json().get("message", "").lower())

    def test_12_prevent_aggregate_invoiced_quantities_from_exceeding_received(self):
        """Test 12: Aggregate invoiced quantities across multiple invoices cannot exceed total received."""
        po_id = f"{self.test_po_prefix}012"
        gr_id = f"{self.test_gr_prefix}012"

        # PO with 20 items received
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 20, "received_quantity": 20}], status="Received")
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 20}])

        # First partial invoice for 12 items -> should succeed
        payload_1 = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": "RAY-PARTIAL-012A",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=20)).isoformat(),
            "goods_receipt_ids": [gr_id],
            "items": [{"sku": self.test_sku_1, "quantity": 12}]
        }
        res1 = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload_1)
        )
        self.assertEqual(res1.status_code, 201)

        # Second invoice for 10 items (12 + 10 = 22 > 20 received) -> must fail with 400
        payload_2 = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": "RAY-PARTIAL-012B",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=25)).isoformat(),
            "goods_receipt_ids": [gr_id],
            "items": [{"sku": self.test_sku_1, "quantity": 10}]
        }
        res2 = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload_2)
        )
        self.assertEqual(res2.status_code, 400)
        self.assertIn("exceeds uninvoiced received quantity", res2.get_json().get("message", "").lower())

    def test_13_verify_warehouse_manager_facility_scoping(self):
        """Test 13: Warehouse Manager is scoped to assigned warehouse facility."""
        # PO destination is ST01 (store, not WH01)
        po_id = f"{self.test_po_prefix}013"
        gr_id = f"{self.test_gr_prefix}013"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}], dest="ST01")
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}], dest="ST01")

        payload = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": "RAY-SCOPE-013",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=30)).isoformat(),
            "goods_receipt_ids": [gr_id],
            "items": [{"sku": self.test_sku_1, "quantity": 10}]
        }

        # WH01 manager attempting to create invoice for ST01 must get 403 Forbidden
        res = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.wh_mgr_wh01_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 403)

    def test_14_verify_store_manager_and_store_staff_rejection(self):
        """Test 14: Store Manager and Store Staff cannot create invoices (HTTP 403)."""
        po_id = f"{self.test_po_prefix}014"
        gr_id = f"{self.test_gr_prefix}014"
        self._create_test_po(po_id, [{"sku": self.test_sku_1, "quantity": 10, "received_quantity": 10}])
        self._create_test_gr(gr_id, po_id, [{"sku": self.test_sku_1, "received_quantity": 10}])

        payload = {
            "supplier_id": self.supplier_id,
            "purchase_order_id": po_id,
            "supplier_invoice_number": "RAY-RBAC-014",
            "invoice_date": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            "due_date": (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=30)).isoformat(),
            "goods_receipt_ids": [gr_id],
            "items": [{"sku": self.test_sku_1, "quantity": 10}]
        }

        res_sm = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.store_mgr_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res_sm.status_code, 403)

        res_ss = self.client.post(
            "/api/supplier-invoices",
            headers=self._auth_header(self.staff_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res_ss.status_code, 403)

    def test_15_zero_inventory_modification_invariant(self):
        """Test 15: Critical Invariant — Invoicing must NEVER alter inventory or log transactions."""
        current_inv = self.db.inventory.find_one({"sku": self.test_sku_1, "location_id": "WH01"})
        current_txns = self.db.transactions.count_documents({})

        if self.initial_inv_1:
            self.assertEqual(
                current_inv.get("quantity_on_hand"),
                self.initial_inv_1.get("quantity_on_hand"),
                "quantity_on_hand must not be modified by invoice operations"
            )
            self.assertEqual(
                current_inv.get("reserved_quantity"),
                self.initial_inv_1.get("reserved_quantity"),
                "reserved_quantity must not be modified by invoice operations"
            )
        self.assertEqual(
            current_txns,
            self.initial_txn_count,
            "transactions collection must not receive any entries during invoice operations"
        )


if __name__ == "__main__":
    unittest.main()
