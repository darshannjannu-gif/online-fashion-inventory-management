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
from auth import generate_access_token


class RBACAndFacilityScopingTestCase(unittest.TestCase):
    """
    Test suite for E4 - Stage 2: Server-Side RBAC & Facility Scope Enforcement:
    1. Unauthenticated access rejection (HTTP 401).
    2. Invalid & expired token rejection (HTTP 401).
    3. Role violation rejection (HTTP 403).
    4. Facility scope violation rejection (HTTP 403):
       - Cross-facility inventory adjustments
       - Cross-facility stock request creation
       - Cross-facility stock request approvals
       - Cross-facility stock request rejections
       - Cross-facility transfer dispatches
       - Cross-facility transfer receipts
    5. Audit ledger actor integrity: verifies that transactions record the authenticated token user,
       completely ignoring client-supplied 'performed_by' or role fields.
    """

    test_sku = "TEST-RBAC-SKU-01"
    wh1 = "WH01"
    wh2 = "WH02"
    st1 = "ST01"
    st2 = "ST02"

    @classmethod
    def clean_test_records(cls):
        """Clean all test artifacts and user accounts."""
        if cls.db is not None:
            cls.db.products.delete_many({"sku": cls.test_sku})
            cls.db.inventory.delete_many({"sku": cls.test_sku})
            cls.db.low_stock.delete_many({"sku": cls.test_sku})
            cls.db.stock_requests.delete_many({"sku": cls.test_sku})
            cls.db.reservations.delete_many({"sku": cls.test_sku})
            cls.db.transfers.delete_many({"sku": cls.test_sku})
            cls.db.transactions.delete_many({"sku": cls.test_sku})
            cls.db.users.delete_many({
                "username": {"$in": [
                    "test_rbac_admin",
                    "test_rbac_wh1",
                    "test_rbac_wh2",
                    "test_rbac_st1",
                    "test_rbac_st2",
                    "test_rbac_staff"
                ]}
            })

    @classmethod
    def setUpClass(cls):
        cls.app = app
        cls.client = app.test_client()
        cls.db = get_database()
        if cls.db is None or cls.db.name != "fashion_inventory_test":
            raise RuntimeError(f"FATAL SAFETY ABORT: Connected to '{cls.db.name if cls.db else None}'. Expected 'fashion_inventory_test'.")
        if cls.db is None:
            raise RuntimeError("Database connection unavailable for RBAC tests.")

        cls.clean_test_records()

        # Seed test users
        cls.users = {
            "admin": {"user_id": "USR_RBAC_ADM", "username": "test_rbac_admin", "role": "Admin", "facility_id": "all", "status": "Active"},
            "wh1": {"user_id": "USR_RBAC_WH1", "username": "test_rbac_wh1", "role": "Warehouse Manager", "facility_id": cls.wh1, "status": "Active"},
            "wh2": {"user_id": "USR_RBAC_WH2", "username": "test_rbac_wh2", "role": "Warehouse Manager", "facility_id": cls.wh2, "status": "Active"},
            "st1": {"user_id": "USR_RBAC_ST1", "username": "test_rbac_st1", "role": "Store Manager", "facility_id": cls.st1, "status": "Active"},
            "st2": {"user_id": "USR_RBAC_ST2", "username": "test_rbac_st2", "role": "Store Manager", "facility_id": cls.st2, "status": "Active"},
            "staff": {"user_id": "USR_RBAC_STF", "username": "test_rbac_staff", "role": "Store Staff", "facility_id": cls.st1, "status": "Active"}
        }

        for u in cls.users.values():
            cls.db.users.insert_one(dict(u))

        cls.tokens = {k: generate_access_token(u) for k, u in cls.users.items()}
        cls.headers = {k: {"Authorization": f"Bearer {tok}"} for k, tok in cls.tokens.items()}

        # Seed test product
        cls.db.products.insert_one({
            "sku": cls.test_sku,
            "name": "RBAC Test Silk Blouse",
            "category": "Tops",
            "price": 89.99,
            "brand": "Atelier Luxury"
        })

        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        # Seed locations
        for loc, ltype in [(cls.wh1, "Warehouse"), (cls.wh2, "Warehouse"), (cls.st1, "Store"), (cls.st2, "Store")]:
            cls.db.locations.update_one(
                {"location_id": loc},
                {"$set": {"location_id": loc, "location_name": f"Facility {loc}", "location_type": ltype}},
                upsert=True
            )

        # Seed inventory at WH01, WH02, ST01, ST02
        for loc in [cls.wh1, cls.wh2, cls.st1, cls.st2]:
            cls.db.inventory.insert_one({
                "inventory_id": f"INV-{cls.test_sku}-{loc}",
                "sku": cls.test_sku,
                "location_id": loc,
                "location_name": f"Facility {loc}",
                "quantity_on_hand": 50,
                "reserved_quantity": 0,
                "reorder_level": 5,
                "last_updated": now_iso
            })

    @classmethod
    def tearDownClass(cls):
        cls.clean_test_records()

    def test_01_unauthenticated_requests_rejected(self):
        """All mutation routes must reject unauthenticated requests with HTTP 401."""
        endpoints = [
            ("POST", "/api/inventory/adjust", {"sku": self.test_sku, "location_id": self.wh1, "quantity_delta": 1, "reason": "No auth"}),
            ("POST", "/api/stock-requests", {"sku": self.test_sku, "from_location_id": self.wh1, "to_location_id": self.st1, "quantity": 1, "reason": "No auth"}),
            ("POST", "/api/stock-requests/REQ-TEST-001/approve", {}),
            ("POST", "/api/stock-requests/REQ-TEST-001/reject", {"reason": "No auth"}),
            ("POST", "/api/stock-requests/REQ-TEST-001/dispatch", {}),
            ("POST", "/api/transfers/TRF-TEST-001/receive", {}),
            ("POST", "/api/consistency/repair", {"action": "reconcile_reserved_stock", "sku": self.test_sku, "location_id": self.wh1, "confirm": True, "reason": "No auth"}),
            ("GET", "/api/consistency/audit", None)
        ]

        for method, url, payload in endpoints:
            if method == "POST":
                resp = self.client.post(url, json=payload)
            else:
                resp = self.client.get(url)
            self.assertEqual(resp.status_code, 401, f"Expected 401 on {method} {url}, got {resp.status_code}")
            self.assertEqual(resp.get_json().get("error"), "Unauthorized")

    def test_02_invalid_and_expired_tokens_rejected(self):
        """Requests with tampered or expired tokens must return HTTP 401."""
        # Tampered signature
        tampered_headers = {"Authorization": f"Bearer {self.tokens['admin'][:-10]}1234567890"}
        resp1 = self.client.post(
            "/api/inventory/adjust",
            json={"sku": self.test_sku, "location_id": self.wh1, "quantity_delta": 1, "reason": "Tamper test"},
            headers=tampered_headers
        )
        self.assertEqual(resp1.status_code, 401)
        self.assertIn("Invalid", resp1.get_json().get("message", ""))

        # Expired token
        expired_token = generate_access_token(self.users["admin"], expires_in_hours=-2)
        resp2 = self.client.post(
            "/api/inventory/adjust",
            json={"sku": self.test_sku, "location_id": self.wh1, "quantity_delta": 1, "reason": "Expired test"},
            headers={"Authorization": f"Bearer {expired_token}"}
        )
        self.assertEqual(resp2.status_code, 401)
        self.assertIn("expired", resp2.get_json().get("message", "").lower())

    def test_03_role_violations_rejected(self):
        """Store Staff role is forbidden from all mutation and administrative endpoints (HTTP 403)."""
        # Store Staff cannot adjust inventory
        res_adj = self.client.post(
            "/api/inventory/adjust",
            json={"sku": self.test_sku, "location_id": self.st1, "quantity_delta": 1, "reason": "Staff attempt"},
            headers=self.headers["staff"]
        )
        self.assertEqual(res_adj.status_code, 403)

        # Store Staff cannot create stock requests
        res_req = self.client.post(
            "/api/stock-requests",
            json={"sku": self.test_sku, "from_location_id": self.wh1, "to_location_id": self.st1, "quantity": 1, "reason": "Staff attempt"},
            headers=self.headers["staff"]
        )
        self.assertEqual(res_req.status_code, 403)

        # Store Staff cannot audit or repair consistency
        res_audit = self.client.get("/api/consistency/audit", headers=self.headers["staff"])
        self.assertEqual(res_audit.status_code, 403)

        res_rep = self.client.post(
            "/api/consistency/repair",
            json={"action": "reconcile_reserved_stock", "sku": self.test_sku, "location_id": self.wh1, "confirm": True, "reason": "Staff repair"},
            headers=self.headers["staff"]
        )
        self.assertEqual(res_rep.status_code, 403)

    def test_04_inventory_adjustment_facility_scoping(self):
        """
        Verify facility scope enforcement on inventory adjustments:
        - Store Manager at ST01 CAN adjust ST01.
        - Store Manager at ST01 CANNOT adjust ST02 or WH01 (403 Forbidden).
        - Warehouse Manager at WH01 CAN adjust WH01.
        - Warehouse Manager at WH01 CANNOT adjust ST01 (403 Forbidden).
        - Admin CAN adjust any facility.
        """
        # ST01 Manager adjusting ST01 -> 200
        res1 = self.client.post(
            "/api/inventory/adjust",
            json={"sku": self.test_sku, "location_id": self.st1, "quantity_delta": 2, "reason": "ST1 local count"},
            headers=self.headers["st1"]
        )
        self.assertEqual(res1.status_code, 200)

        # ST01 Manager attempting to adjust ST02 -> 403
        res2 = self.client.post(
            "/api/inventory/adjust",
            json={"sku": self.test_sku, "location_id": self.st2, "quantity_delta": 2, "reason": "Cross-store violation"},
            headers=self.headers["st1"]
        )
        self.assertEqual(res2.status_code, 403)
        self.assertIn("Facility scope mismatch", res2.get_json()["message"])

        # ST01 Manager attempting to adjust WH01 -> 403
        res3 = self.client.post(
            "/api/inventory/adjust",
            json={"sku": self.test_sku, "location_id": self.wh1, "quantity_delta": 2, "reason": "Cross-facility violation"},
            headers=self.headers["st1"]
        )
        self.assertEqual(res3.status_code, 403)

        # WH01 Manager attempting to adjust ST01 -> 403
        res4 = self.client.post(
            "/api/inventory/adjust",
            json={"sku": self.test_sku, "location_id": self.st1, "quantity_delta": 2, "reason": "Warehouse manager cross adjustment"},
            headers=self.headers["wh1"]
        )
        self.assertEqual(res4.status_code, 403)

        # Admin adjusting WH02 -> 200
        res5 = self.client.post(
            "/api/inventory/adjust",
            json={"sku": self.test_sku, "location_id": self.wh2, "quantity_delta": 2, "reason": "Admin adjustment"},
            headers=self.headers["admin"]
        )
        self.assertEqual(res5.status_code, 200)

    def test_05_stock_request_and_transfer_facility_scoping(self):
        """
        Verify facility scope on stock requests and transfers:
        - Store Manager at ST01 can only create requests destined for ST01.
        - Store Manager at ST01 creating request for ST02 -> 403 Forbidden.
        - Warehouse Manager at WH01 can only approve/dispatch requests from WH01.
        - Warehouse Manager at WH01 approving request from WH02 -> 403 Forbidden.
        - Store Manager at ST01 can only receive transfers destined for ST01.
        - Store Manager at ST01 receiving transfer for ST02 -> 403 Forbidden.
        """
        # 1. ST01 Store Manager creating request for ST02 -> 403
        res_req_bad = self.client.post(
            "/api/stock-requests",
            json={
                "sku": self.test_sku,
                "from_location_id": self.wh1,
                "to_location_id": self.st2,
                "requested_quantity": 2,
                "reason": "Unauthorized store cross-request"
            },
            headers=self.headers["st1"]
        )
        self.assertEqual(res_req_bad.status_code, 403)
        self.assertIn("Facility scope mismatch", res_req_bad.get_json()["message"])

        # 2. ST01 Store Manager creating valid request for ST01 -> 201
        res_req_ok = self.client.post(
            "/api/stock-requests",
            json={
                "sku": self.test_sku,
                "from_location_id": self.wh1,
                "to_location_id": self.st1,
                "requested_quantity": 2,
                "reason": "Valid ST01 request"
            },
            headers=self.headers["st1"]
        )
        self.assertEqual(res_req_ok.status_code, 201)
        req_id = res_req_ok.get_json()["request"]["request_id"]

        # 3. WH02 Warehouse Manager attempting to approve request originating at WH01 -> 403
        res_appr_bad = self.client.post(
            f"/api/stock-requests/{req_id}/approve",
            json={},
            headers=self.headers["wh2"]
        )
        self.assertEqual(res_appr_bad.status_code, 403)
        self.assertIn("Facility scope mismatch", res_appr_bad.get_json()["message"])

        # 4. WH01 Warehouse Manager approving request originating at WH01 -> 200
        res_appr_ok = self.client.post(
            f"/api/stock-requests/{req_id}/approve",
            json={},
            headers=self.headers["wh1"]
        )
        self.assertEqual(res_appr_ok.status_code, 200)

        # 5. WH02 Warehouse Manager attempting to dispatch request from WH01 -> 403
        res_disp_bad = self.client.post(
            f"/api/stock-requests/{req_id}/dispatch",
            json={},
            headers=self.headers["wh2"]
        )
        self.assertEqual(res_disp_bad.status_code, 403)

        # 6. WH01 Warehouse Manager dispatching request from WH01 -> 200
        res_disp_ok = self.client.post(
            f"/api/stock-requests/{req_id}/dispatch",
            json={},
            headers=self.headers["wh1"]
        )
        self.assertEqual(res_disp_ok.status_code, 200)
        trf_id = res_disp_ok.get_json()["transfer"]["transfer_id"]

        # 7. ST02 Store Manager attempting to receive transfer arriving at ST01 -> 403
        res_rec_bad = self.client.post(
            f"/api/transfers/{trf_id}/receive",
            json={},
            headers=self.headers["st2"]
        )
        self.assertEqual(res_rec_bad.status_code, 403)
        self.assertIn("Facility scope mismatch", res_rec_bad.get_json()["message"])

        # 8. ST01 Store Manager receiving transfer arriving at ST01 -> 200
        res_rec_ok = self.client.post(
            f"/api/transfers/{trf_id}/receive",
            json={},
            headers=self.headers["st1"]
        )
        self.assertEqual(res_rec_ok.status_code, 200)

    def test_06_audit_ledger_actor_integrity(self):
        """
        Verify that the audit ledger's 'performed_by' strictly records the authenticated
        token username, completely ignoring any client-spoofed 'performed_by' or 'role' in payload.
        """
        spoofed_payload = {
            "sku": self.test_sku,
            "location_id": self.wh1,
            "quantity_delta": 1,
            "reason": "Auditing spoof protection",
            "performed_by": "Faked CEO Actor",
            "role": "Super Admin"
        }
        res = self.client.post(
            "/api/inventory/adjust",
            json=spoofed_payload,
            headers=self.headers["wh1"]
        )
        self.assertEqual(res.status_code, 200)
        txn = res.get_json()["transaction"]
        self.assertEqual(txn["performed_by"], "test_rbac_wh1")  # Must be verified token user, NOT "Faked CEO Actor"

        # Verify in MongoDB directly
        db_txn = self.db.transactions.find_one({"transaction_id": txn["transaction_id"]})
        self.assertIsNotNone(db_txn)
        self.assertEqual(db_txn["performed_by"], "test_rbac_wh1")


if __name__ == "__main__":
    unittest.main()

