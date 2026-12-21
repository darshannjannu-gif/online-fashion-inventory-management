"""
Offline unit tests for core utilities, services, auth helpers, excess stock engine,
and Flask app RBAC/route contracts (no live MongoDB Atlas connection required).
"""

import datetime
import os
import sys
import unittest
from unittest.mock import MagicMock

import pymongo

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import app as flask_app_module
from auth import (
    decode_and_verify_token,
    extract_bearer_token,
    generate_access_token,
    hash_password,
    sanitize_user,
    verify_password,
)
from excess_stock import (
    DEFAULT_FALLBACK_REORDER_LEVEL,
    EXCESS_STOCK_MULTIPLIER,
    calculate_excess_stock,
    enrich_inventory_item,
    evaluate_excess_stock_dataset,
)
from services.consistency_service import validate_inventory_invariants
from services.finance_service import compute_invoice_payment_status
from utils.helpers import generate_next_id, parse_date_param, sanitize_doc, sanitize_docs
from utils.transactions import AbortTransaction, run_in_transaction


class HelpersUnitTests(unittest.TestCase):
    def test_sanitize_doc_and_docs(self):
        self.assertIsNone(sanitize_doc(None))
        doc = {"_id": 12345, "sku": "SKU-1"}
        self.assertEqual(sanitize_doc(doc)["_id"], "12345")
        docs = sanitize_docs([{"_id": 1}, {"_id": 2}])
        self.assertEqual([d["_id"] for d in docs], ["1", "2"])

    def test_generate_next_id_sequential_and_empty(self):
        col = MagicMock()
        col.find_one.return_value = None
        self.assertEqual(generate_next_id(col, "supplier_id", "SUP", width=4), "SUP0001")

        col.find_one.return_value = {"supplier_id": "SUP0042"}
        self.assertEqual(generate_next_id(col, "supplier_id", "SUP", width=4), "SUP0043")

    def test_generate_next_id_fallback_to_count(self):
        col = MagicMock()
        col.find_one.return_value = None
        col.count_documents.return_value = 9
        self.assertEqual(
            generate_next_id(col, "transaction_id", "TXN", width=6, fallback_to_count=True),
            "TXN000010",
        )

    def test_parse_date_param(self):
        self.assertIsNone(parse_date_param(""))
        self.assertEqual(parse_date_param("2026-12-01"), "2026-12-01T00:00:00Z")
        self.assertEqual(parse_date_param("2026-12-01", is_end=True), "2026-12-01T23:59:59Z")
        self.assertEqual(parse_date_param("2026-12-01T10:20:30Z"), "2026-12-01T10:20:30Z")
        with self.assertRaises(ValueError):
            parse_date_param("not-a-date")


class TransactionHelperTests(unittest.TestCase):
    def test_run_in_transaction_success(self):
        session = MagicMock()
        session.__enter__ = MagicMock(return_value=session)
        session.__exit__ = MagicMock(return_value=False)
        tx = MagicMock()
        tx.__enter__ = MagicMock(return_value=tx)
        tx.__exit__ = MagicMock(return_value=False)
        session.start_transaction.return_value = tx

        client = MagicMock()
        client.start_session.return_value = session

        result = run_in_transaction(client, lambda s: ("ok", s is session))
        self.assertEqual(result, ("ok", True))

    def test_run_in_transaction_fallback_on_standalone_error(self):
        session = MagicMock()
        session.__enter__ = MagicMock(return_value=session)
        session.__exit__ = MagicMock(return_value=False)
        tx = MagicMock()
        tx.__enter__ = MagicMock(side_effect=pymongo.errors.OperationFailure("not supported"))
        tx.__exit__ = MagicMock(return_value=False)
        session.start_transaction.return_value = tx

        client = MagicMock()
        client.start_session.return_value = session

        result = run_in_transaction(
            client,
            lambda s: "tx",
            fallback_operation=lambda: "fallback",
        )
        self.assertEqual(result, "fallback")

    def test_run_in_transaction_propagates_abort(self):
        session = MagicMock()
        session.__enter__ = MagicMock(return_value=session)
        session.__exit__ = MagicMock(return_value=False)
        tx = MagicMock()
        tx.__enter__ = MagicMock(return_value=tx)
        tx.__exit__ = MagicMock(return_value=False)
        session.start_transaction.return_value = tx

        client = MagicMock()
        client.start_session.return_value = session

        def op(_session):
            raise AbortTransaction({"error": "Conflict"}, 409)

        with self.assertRaises(AbortTransaction) as ctx:
            run_in_transaction(client, op, fallback_operation=lambda: "should-not-run")
        self.assertEqual(ctx.exception.status_code, 409)


class FinanceServiceTests(unittest.TestCase):
    def test_invoice_payment_status_rules(self):
        future = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=10)).strftime("%Y-%m-%d")
        past = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=10)).strftime("%Y-%m-%d")

        self.assertEqual(compute_invoice_payment_status(1000, 1000, future), "Paid")
        self.assertEqual(compute_invoice_payment_status(1000, 600, future, credit_amount=400), "Paid")
        self.assertEqual(compute_invoice_payment_status(1000, 200, future), "Partially Paid")
        self.assertEqual(compute_invoice_payment_status(1000, 0, future, credit_amount=100), "Partially Paid")
        self.assertEqual(compute_invoice_payment_status(1000, 0, future), "Unpaid")
        self.assertEqual(compute_invoice_payment_status(1000, 200, past), "Overdue")


class ExcessStockTests(unittest.TestCase):
    def test_calculate_excess_stock_model(self):
        res = calculate_excess_stock(quantity_on_hand=40, reorder_level=10, reserved_quantity=5)
        self.assertEqual(res["excess_threshold"], int(10 * EXCESS_STOCK_MULTIPLIER))
        self.assertTrue(res["is_excess"])
        self.assertEqual(res["excess_quantity"], 15)
        self.assertEqual(res["available_quantity"], 35)
        self.assertEqual(res["transferable_excess"], 15)

        fallback = calculate_excess_stock(quantity_on_hand=20, reorder_level=0)
        self.assertEqual(fallback["reorder_level"], DEFAULT_FALLBACK_REORDER_LEVEL)
        self.assertFalse(fallback["is_excess"])

    def test_enrich_and_evaluate_dataset(self):
        inv = [
            {"sku": "SKU-A", "location_id": "WH01", "quantity_on_hand": 60, "reserved_quantity": 10, "reorder_level": 10},
            {"sku": "SKU-B", "location_id": "ST01", "quantity_on_hand": 5, "reserved_quantity": 0, "reorder_level": 10},
        ]
        prods = {"SKU-A": {"product_name": "Jacket", "category": "Outerwear", "price_inr": 1000.0}}
        enriched = enrich_inventory_item(inv[0], prods["SKU-A"])
        self.assertEqual(enriched["stock_status"], "EXCESS_STOCK")
        report = evaluate_excess_stock_dataset(inv, prods)
        self.assertEqual(report["count"], 1)
        self.assertEqual(report["total_excess_units"], 35)


class AuthHelperTests(unittest.TestCase):
    def test_password_and_jwt_helpers(self):
        hashed = hash_password("StrongPass123!")
        self.assertTrue(verify_password("StrongPass123!", hashed))
        self.assertFalse(verify_password("WrongPass!", hashed))

        user = {
            "user_id": "USR0001",
            "username": "tester",
            "role": "Warehouse Manager",
            "facility_id": "WH01",
            "full_name": "Test Manager",
            "password_hash": hashed,
        }
        token = generate_access_token(user, expires_in_hours=1)
        payload = decode_and_verify_token(token)
        self.assertEqual(payload["sub"], "USR0001")
        self.assertEqual(payload["role"], "Warehouse Manager")
        self.assertEqual(extract_bearer_token(f"Bearer {token}"), token)
        self.assertIsNone(extract_bearer_token("Basic abc"))
        self.assertNotIn("password_hash", sanitize_user(user))


class ConsistencyInvariantTests(unittest.TestCase):
    def test_validate_inventory_invariants(self):
        self.assertEqual(
            validate_inventory_invariants({"quantity_on_hand": 10, "reserved_quantity": 3}),
            [],
        )
        violations = validate_inventory_invariants({"quantity_on_hand": 2, "reserved_quantity": 5})
        self.assertTrue(len(violations) >= 1)


class FlaskAppContractTests(unittest.TestCase):
    def setUp(self):
        self.client = flask_app_module.app.test_client()

    def test_root_and_404(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["status"], "operational")

        res404 = self.client.get("/api/nonexistent-endpoint")
        self.assertEqual(res404.status_code, 404)
        self.assertEqual(res404.get_json()["error"], "Not Found")

    def test_protected_endpoints_require_auth(self):
        protected = [
            ("GET", "/api/auth/me"),
            ("GET", "/api/auth/users"),
            ("GET", "/api/suppliers"),
            ("GET", "/api/purchase-orders"),
            ("GET", "/api/goods-receipts"),
            ("GET", "/api/supplier-invoices"),
            ("GET", "/api/supplier-payments"),
            ("GET", "/api/supplier-returns"),
            ("GET", "/api/inventory/excess-stock"),
            ("POST", "/api/inventory/adjust"),
            ("POST", "/api/stock-requests"),
            ("POST", "/api/consistency/repair"),
        ]
        for method, path in protected:
            resp = self.client.open(path, method=method)
            self.assertEqual(resp.status_code, 401, f"{method} {path} should require auth")


if __name__ == "__main__":
    unittest.main()
