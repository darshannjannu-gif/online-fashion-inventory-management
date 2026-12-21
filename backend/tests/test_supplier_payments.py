import os
import sys
import unittest
import json
import datetime

# Ensure backend root is in Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Enforce isolated test database
os.environ["MONGODB_DB"] = "fashion_inventory_test"

from app import app, get_database, compute_invoice_payment_status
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


class SupplierPaymentsTestCase(unittest.TestCase):
    """
    Test suite for E5.4 — Supplier Payment Management:
    1. Successful full payment (status transitions to Paid, balance = 0).
    2. Successful partial payment (status transitions to Partially Paid).
    3. Multiple payments against one invoice (balance reduces accurately).
    4. Correct outstanding balance calculation.
    5. Correct Paid status.
    6. Correct Partially Paid status.
    7. Correct Unpaid status.
    8. Correct Overdue status (today > due_date).
    9. Reject payment greater than outstanding balance (HTTP 400).
    10. Reject zero and negative payments (HTTP 400).
    11. Reject invalid invoice ID (HTTP 404).
    12. Reject invalid payment method (HTTP 400).
    13. Verify payment history attached to invoice detail.
    14. Verify authenticated user attribution (recorded_by).
    15. Verify unauthorized users (Store Manager/Staff) cannot record payments (HTTP 403).
    16. Critical Invariant: Zero inventory or stock ledger modifications.
    """

    test_usernames = [
        "test_pay_admin",
        "test_pay_wh_mgr_wh01",
        "test_pay_store_mgr",
        "test_pay_staff"
    ]

    test_inv_prefix = "TEST-PAY-INV-"
    test_pay_prefix = "TEST-PAY-"
    test_po_prefix = "TEST-PAY-PO-"
    test_gr_prefix = "TEST-PAY-GR-"
    test_sup_prefix = "TEST-PAY-SUP-"
    test_sku = "URB-001-BLA-S"

    @classmethod
    def clean_test_fixtures(cls):
        """Clean all test invoices, payments, GRs, POs, suppliers, and test users using exact prefixes."""
        if cls.db is not None:
            cls.db.supplier_payments.delete_many({
                "$or": [
                    {"payment_id": {"$regex": f"^{cls.test_pay_prefix}"}},
                    {"supplier_id": {"$regex": f"^{cls.test_sup_prefix}"}},
                    {"recorded_by_name": {"$in": cls.test_usernames}}
                ]
            })
            cls.db.supplier_invoices.delete_many({
                "$or": [
                    {"invoice_id": {"$regex": f"^{cls.test_inv_prefix}"}},
                    {"purchase_order_id": {"$regex": f"^{cls.test_po_prefix}"}},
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
            raise RuntimeError("Database connection unavailable for supplier payment tests.")

        ensure_auth_indexes(cls.db)
        ensure_supplier_indexes(cls.db)
        ensure_po_indexes(cls.db)
        ensure_gr_indexes(cls.db)
        ensure_invoice_indexes(cls.db)
        ensure_payment_indexes(cls.db)

        # Baseline invariant snapshot
        cls.initial_inv = cls.db.inventory.find_one({"sku": cls.test_sku, "location_id": "WH01"})
        cls.initial_txn_count = cls.db.transactions.count_documents({})

        cls.clean_test_fixtures()

        # Ensure required WH01 location exists with canonical location_type
        cls.db.locations.update_one(
            {"location_id": "WH01"},
            {"$set": {"location_id": "WH01", "location_name": "Central Warehouse", "location_type": "Warehouse", "type": "Warehouse", "city": "Bengaluru"}},
            upsert=True
        )

        # Provision test users
        cls.admin_token = cls._create_user_and_token("test_pay_admin", "Admin", "all")
        cls.wh_mgr_wh01_token = cls._create_user_and_token("test_pay_wh_mgr_wh01", "Warehouse Manager", "WH01")
        cls.store_mgr_token = cls._create_user_and_token("test_pay_store_mgr", "Store Manager", "ST01")
        cls.staff_token = cls._create_user_and_token("test_pay_staff", "Store Staff", "ST01")

        # Provision test supplier
        cls.supplier_id = f"{cls.test_sup_prefix}001"
        cls.db.suppliers.insert_one({
            "supplier_id": cls.supplier_id,
            "supplier_name": "Aditya Birla Fashion & Retail",
            "contact_person": "Kumar Mangalam",
            "email": "kumar@abfrl.com",
            "phone": "+91 99000 88776",
            "address": "Piramal Agastya Corporate Park",
            "city": "Mumbai",
            "state": "Maharashtra",
            "pincode": "400070",
            "gst_number": "27AAACA9999K1Z4",
            "status": "Active",
            "created_by": "test_pay_admin",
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
            created_by="Test Payment Runner"
        )
        return generate_access_token(user_doc)

    def _auth_header(self, token):
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def _create_test_invoice(self, invoice_id, total_amount, due_date=None, invoice_date=None, dest="WH01"):
        """Direct helper to insert a test invoice document with relative dates."""
        today = datetime.datetime.now(datetime.timezone.utc).date()
        if invoice_date is None:
            invoice_date = today.isoformat()
        if due_date is None:
            due_date = (today + datetime.timedelta(days=30)).isoformat()
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        inv_doc = {
            "invoice_id": invoice_id,
            "supplier_invoice_number": f"INV-NUM-{invoice_id}",
            "supplier_id": self.supplier_id,
            "supplier_name": "Aditya Birla Fashion & Retail",
            "purchase_order_id": f"{self.test_po_prefix}BASE",
            "goods_receipt_ids": [f"{self.test_gr_prefix}BASE"],
            "warehouse_id": dest,
            "warehouse_name": "Central Warehouse" if dest == "WH01" else "Store Location",
            "invoice_date": invoice_date,
            "due_date": due_date,
            "items": [{"sku": self.test_sku, "quantity": 10, "unit_price": total_amount / 10, "line_total": total_amount}],
            "subtotal": total_amount,
            "tax_amount": 0.0,
            "discount_amount": 0.0,
            "total_amount": total_amount,
            "paid_amount": 0.0,
            "outstanding_amount": total_amount,
            "payment_status": "Unpaid",
            "notes": "Test payment target invoice",
            "created_by": "USR-TEST-01",
            "created_by_name": "test_pay_admin",
            "created_at": now_iso,
            "updated_at": now_iso
        }
        self.db.supplier_invoices.insert_one(inv_doc)
        return inv_doc

    # -------------------------------------------------------------
    # Test Cases
    # -------------------------------------------------------------

    def test_01_successful_full_payment(self):
        """Test 1: Full payment reduces outstanding balance to 0 and updates status to Paid."""
        inv_id = f"{self.test_inv_prefix}001"
        self._create_test_invoice(inv_id, total_amount=10000.0)

        payload = {
            "invoice_id": inv_id,
            "amount": 10000.0,
            "payment_method": "Bank Transfer",
            "reference_number": "NEFT1234567890",
            "notes": "Full payment settled via HDFC Bank"
        }

        res = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        pay = data.get("payment")
        self.assertEqual(pay["amount"], 10000.0)
        self.assertEqual(pay["payment_method"], "Bank Transfer")

        # Verify invoice in DB
        inv = self.db.supplier_invoices.find_one({"invoice_id": inv_id})
        self.assertEqual(inv["paid_amount"], 10000.0)
        self.assertEqual(inv["outstanding_amount"], 0.0)
        self.assertEqual(inv["payment_status"], "Paid")

    def test_02_successful_partial_payment(self):
        """Test 2: Partial payment reduces balance and updates status to Partially Paid."""
        inv_id = f"{self.test_inv_prefix}002"
        self._create_test_invoice(inv_id, total_amount=15000.0)

        payload = {
            "invoice_id": inv_id,
            "amount": 6000.0,
            "payment_method": "UPI",
            "reference_number": "UPI-TXN-987654321",
            "notes": "First milestone instalment"
        }

        res = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 201)

        inv = self.db.supplier_invoices.find_one({"invoice_id": inv_id})
        self.assertEqual(inv["paid_amount"], 6000.0)
        self.assertEqual(inv["outstanding_amount"], 9000.0)
        self.assertEqual(inv["payment_status"], "Partially Paid")

    def test_03_multiple_payments_against_one_invoice(self):
        """Test 3: Multiple partial payments progressively reduce balance until fully settled."""
        inv_id = f"{self.test_inv_prefix}003"
        self._create_test_invoice(inv_id, total_amount=20000.0)

        # 1st Payment: 8000
        p1 = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"invoice_id": inv_id, "amount": 8000.0, "payment_method": "Bank Transfer"})
        )
        self.assertEqual(p1.status_code, 201)
        inv = self.db.supplier_invoices.find_one({"invoice_id": inv_id})
        self.assertEqual(inv["outstanding_amount"], 12000.0)
        self.assertEqual(inv["payment_status"], "Partially Paid")

        # 2nd Payment: 7000
        p2 = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"invoice_id": inv_id, "amount": 7000.0, "payment_method": "Cheque"})
        )
        self.assertEqual(p2.status_code, 201)
        inv = self.db.supplier_invoices.find_one({"invoice_id": inv_id})
        self.assertEqual(inv["outstanding_amount"], 5000.0)
        self.assertEqual(inv["payment_status"], "Partially Paid")

        # 3rd Payment: 5000 (Final settlement)
        p3 = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"invoice_id": inv_id, "amount": 5000.0, "payment_method": "Bank Transfer"})
        )
        self.assertEqual(p3.status_code, 201)
        inv = self.db.supplier_invoices.find_one({"invoice_id": inv_id})
        self.assertEqual(inv["outstanding_amount"], 0.0)
        self.assertEqual(inv["paid_amount"], 20000.0)
        self.assertEqual(inv["payment_status"], "Paid")

        # Verify all 3 payments recorded in payments collection
        recorded_payments = list(self.db.supplier_payments.find({"invoice_id": inv_id}))
        self.assertEqual(len(recorded_payments), 3)

    def test_04_correct_outstanding_balance_calculation(self):
        """Test 4: Mathematical verification that outstanding_amount = total_amount - paid_amount."""
        inv_id = f"{self.test_inv_prefix}004"
        self._create_test_invoice(inv_id, total_amount=12345.67)

        res = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"invoice_id": inv_id, "amount": 2345.67, "payment_method": "Bank Transfer"})
        )
        self.assertEqual(res.status_code, 201)

        inv = self.db.supplier_invoices.find_one({"invoice_id": inv_id})
        expected_outstanding = round(12345.67 - 2345.67, 2)
        self.assertEqual(inv["outstanding_amount"], expected_outstanding)
        self.assertEqual(inv["outstanding_amount"], 10000.00)

    def test_05_correct_paid_status(self):
        """Test 5: Status helper correctly classifies Paid when balance is zero."""
        future_date = (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=30)).isoformat()
        st = compute_invoice_payment_status(5000.0, 5000.0, future_date)
        self.assertEqual(st, "Paid")

    def test_06_correct_partially_paid_status(self):
        """Test 6: Status helper correctly classifies Partially Paid when positive amount paid."""
        future_date = (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=10)).isoformat()
        st = compute_invoice_payment_status(5000.0, 2500.0, future_date)
        self.assertEqual(st, "Partially Paid")

    def test_07_correct_unpaid_status(self):
        """Test 7: Status helper correctly classifies Unpaid when paid amount is zero."""
        future_date = (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=10)).isoformat()
        st = compute_invoice_payment_status(5000.0, 0.0, future_date)
        self.assertEqual(st, "Unpaid")

    def test_08_correct_overdue_status(self):
        """Test 8: Status helper correctly classifies Overdue when balance remains and due date passed."""
        past_date = (datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=5)).isoformat()
        st_unpaid_overdue = compute_invoice_payment_status(5000.0, 0.0, past_date)
        self.assertEqual(st_unpaid_overdue, "Overdue")

        st_partially_overdue = compute_invoice_payment_status(5000.0, 1000.0, past_date)
        self.assertEqual(st_partially_overdue, "Overdue")

        # But if fully paid, even past due date, status must remain Paid!
        st_paid_past_due = compute_invoice_payment_status(5000.0, 5000.0, past_date)
        self.assertEqual(st_paid_past_due, "Paid")

    def test_09_reject_payment_greater_than_outstanding_balance(self):
        """Test 9: Reject payment amount that exceeds invoice outstanding balance (HTTP 400)."""
        inv_id = f"{self.test_inv_prefix}009"
        self._create_test_invoice(inv_id, total_amount=5000.0)

        payload = {
            "invoice_id": inv_id,
            "amount": 5000.01, # Exceeds outstanding balance
            "payment_method": "Bank Transfer"
        }

        res = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.admin_token),
            data=json.dumps(payload)
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("exceeds invoice outstanding balance", res.get_json().get("message", "").lower())

    def test_10_reject_zero_and_negative_payments(self):
        """Test 10: Reject zero or negative payment amounts (HTTP 400)."""
        inv_id = f"{self.test_inv_prefix}010"
        self._create_test_invoice(inv_id, total_amount=5000.0)

        # Zero amount
        res_zero = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"invoice_id": inv_id, "amount": 0, "payment_method": "Bank Transfer"})
        )
        self.assertEqual(res_zero.status_code, 400)

        # Negative amount
        res_neg = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"invoice_id": inv_id, "amount": -500.0, "payment_method": "Bank Transfer"})
        )
        self.assertEqual(res_neg.status_code, 400)

    def test_11_reject_invalid_invoice_id(self):
        """Test 11: Reject payment against non-existent invoice ID (HTTP 404)."""
        res = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"invoice_id": "NON_EXISTENT_INV_9999", "amount": 100.0, "payment_method": "Cash"})
        )
        self.assertEqual(res.status_code, 404)

    def test_12_reject_invalid_payment_method(self):
        """Test 12: Reject unsupported payment methods (HTTP 400)."""
        inv_id = f"{self.test_inv_prefix}012"
        self._create_test_invoice(inv_id, total_amount=5000.0)

        res = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"invoice_id": inv_id, "amount": 500.0, "payment_method": "CryptoCurrency"})
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("invalid payment method", res.get_json().get("message", "").lower())

    def test_13_verify_payment_history_attached_to_invoice(self):
        """Test 13: GET /api/supplier-invoices/<id> returns attached payment ledger records."""
        inv_id = f"{self.test_inv_prefix}013"
        self._create_test_invoice(inv_id, total_amount=8000.0)

        # Record payment
        self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"invoice_id": inv_id, "amount": 4000.0, "payment_method": "Bank Transfer", "reference_number": "ATTACH-TEST-123"})
        )

        res = self.client.get(
            f"/api/supplier-invoices/{inv_id}",
            headers=self._auth_header(self.admin_token)
        )
        self.assertEqual(res.status_code, 200)
        inv = res.get_json()["invoice"]
        self.assertIn("payments", inv)
        self.assertEqual(len(inv["payments"]), 1)
        self.assertEqual(inv["payments"][0]["amount"], 4000.0)
        self.assertEqual(inv["payments"][0]["reference_number"], "ATTACH-TEST-123")

    def test_14_verify_authenticated_user_attribution(self):
        """Test 14: Payment records the authenticated user's ID and username (not client provided)."""
        inv_id = f"{self.test_inv_prefix}014"
        self._create_test_invoice(inv_id, total_amount=3000.0)

        res = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.admin_token),
            data=json.dumps({"invoice_id": inv_id, "amount": 1500.0, "payment_method": "UPI"})
        )
        self.assertEqual(res.status_code, 201)
        pay_id = res.get_json()["payment"]["payment_id"]

        pay_doc = self.db.supplier_payments.find_one({"payment_id": pay_id})
        self.assertEqual(pay_doc["recorded_by_name"], "test_pay_admin")
        self.assertIsNotNone(pay_doc["recorded_by"])

    def test_15_verify_unauthorized_users_cannot_record_payments(self):
        """Test 15: Store Manager and Store Staff cannot record payments (HTTP 403)."""
        inv_id = f"{self.test_inv_prefix}015"
        self._create_test_invoice(inv_id, total_amount=2000.0)

        # Store Manager -> 403
        res_sm = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.store_mgr_token),
            data=json.dumps({"invoice_id": inv_id, "amount": 500.0, "payment_method": "Cash"})
        )
        self.assertEqual(res_sm.status_code, 403)

        # Store Staff -> 403
        res_ss = self.client.post(
            "/api/supplier-payments",
            headers=self._auth_header(self.staff_token),
            data=json.dumps({"invoice_id": inv_id, "amount": 500.0, "payment_method": "Cash"})
        )
        self.assertEqual(res_ss.status_code, 403)

    def test_16_zero_inventory_modification_invariant(self):
        """Test 16: Critical Invariant — Payment tracking must never touch inventory or create stock transactions."""
        current_inv = self.db.inventory.find_one({"sku": self.test_sku, "location_id": "WH01"})
        current_txns = self.db.transactions.count_documents({})

        if self.initial_inv:
            self.assertEqual(
                current_inv.get("quantity_on_hand"),
                self.initial_inv.get("quantity_on_hand"),
                "quantity_on_hand must remain strictly unmodified"
            )
            self.assertEqual(
                current_inv.get("reserved_quantity"),
                self.initial_inv.get("reserved_quantity"),
                "reserved_quantity must remain strictly unmodified"
            )
        self.assertEqual(
            current_txns,
            self.initial_txn_count,
            "transactions collection must remain completely untouched during payment operations"
        )


if __name__ == "__main__":
    unittest.main()

