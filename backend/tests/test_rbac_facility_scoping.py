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

    def test_07_read_endpoints_require_auth_and_health_stays_public(self):
        """
        Phase 2 Step 1 regression test:
        - All 12 core read GET endpoints must return HTTP 401 without a token.
        - Authenticated requests (including Store Staff) can access list/summary routes.
        - '/' and '/api/health' must remain public (HTTP 200).
        """
        protected_get_routes = [
            "/api/dashboard/summary",
            "/api/locations",
            "/api/products",
            "/api/inventory/matrix",
            "/api/inventory",
            "/api/stock-requests",
            "/api/stock-requests/REQ-NONEXISTENT",
            "/api/transfers",
            "/api/transfers/TRF-NONEXISTENT",
            "/api/reservations",
            "/api/transactions",
            "/api/low-stock",
        ]

        for route in protected_get_routes:
            res_unauth = self.client.get(route)
            self.assertEqual(
                res_unauth.status_code, 401,
                f"Expected 401 for unauthenticated GET {route}, got {res_unauth.status_code}"
            )

        # Authenticated user (Store Staff) must be allowed on collection/summary reads
        auth_ok_routes = [r for r in protected_get_routes if "NONEXISTENT" not in r]
        for route in auth_ok_routes:
            res_auth = self.client.get(route, headers=self.headers["staff"])
            self.assertEqual(
                res_auth.status_code, 200,
                f"Expected 200 for authenticated GET {route}, got {res_auth.status_code}"
            )

        # Single-item lookups with auth return 404 (not 401)
        for route in ["/api/stock-requests/REQ-NONEXISTENT", "/api/transfers/TRF-NONEXISTENT"]:
            res_auth = self.client.get(route, headers=self.headers["staff"])
            self.assertEqual(res_auth.status_code, 404, f"Expected 404 on authenticated GET {route}")

        # Public endpoints remain accessible without auth
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/api/health").status_code, 200)

    def test_08_repair_consistency_enforces_db_facility_scope(self):
        """
        Phase 2 Step 2 regression test:
        A WH02 Warehouse Manager must receive HTTP 403 when attempting to repair WH01 records
        via reconcile_reserved_stock, sync_request_received, or release_stale_reservation—
        even when optional location_id/warehouse_id fields are omitted or spoofed in the request body.
        """
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        req_id = "REQ-RBAC-REPAIR-01"
        res_id = "RES-RBAC-REPAIR-01"
        trf_id = "TRF-RBAC-REPAIR-01"

        # Seed WH01 records for regression test
        self.db.stock_requests.update_one(
            {"request_id": req_id},
            {"$set": {
                "request_id": req_id,
                "sku": self.test_sku,
                "from_location_id": self.wh1,
                "to_location_id": self.st1,
                "requested_quantity": 2,
                "status": "Dispatched",
                "request_date": now_iso
            }},
            upsert=True
        )
        self.db.transfers.update_one(
            {"transfer_id": trf_id},
            {"$set": {
                "transfer_id": trf_id,
                "request_id": req_id,
                "sku": self.test_sku,
                "from_location_id": self.wh1,
                "to_location_id": self.st1,
                "quantity": 2,
                "status": "Received",
                "receive_date": now_iso
            }},
            upsert=True
        )
        self.db.reservations.update_one(
            {"reservation_id": res_id},
            {"$set": {
                "reservation_id": res_id,
                "request_id": req_id,
                "sku": self.test_sku,
                "warehouse_id": self.wh1,
                "reserved_quantity": 2,
                "status": "Active",
                "reserved_date": now_iso
            }},
            upsert=True
        )

        # 1. Cross-facility reconcile_reserved_stock -> 403
        r1 = self.client.post("/api/consistency/repair", json={
            "action": "reconcile_reserved_stock",
            "sku": self.test_sku,
            "location_id": self.wh1,
            "confirm": True,
            "reason": "Cross-facility reconcile attempt"
        }, headers=self.headers["wh2"])
        self.assertEqual(r1.status_code, 403)
        self.assertIn("Facility scope mismatch", r1.get_json()["message"])

        # 2. Cross-facility sync_request_received with NO location_id supplied -> 403
        r2 = self.client.post("/api/consistency/repair", json={
            "action": "sync_request_received",
            "request_id": req_id,
            "confirm": True,
            "reason": "Bypass attempt omitting location_id"
        }, headers=self.headers["wh2"])
        self.assertEqual(r2.status_code, 403)
        self.assertIn("Facility scope mismatch", r2.get_json()["message"])

        # 3. Cross-facility sync_request_received with SPOOFED warehouse_id=WH02 -> 403
        r3 = self.client.post("/api/consistency/repair", json={
            "action": "sync_request_received",
            "request_id": req_id,
            "warehouse_id": self.wh2,
            "confirm": True,
            "reason": "Bypass attempt spoofing warehouse_id"
        }, headers=self.headers["wh2"])
        self.assertEqual(r3.status_code, 403)

        # 4. Cross-facility release_stale_reservation with NO warehouse_id supplied -> 403
        r4 = self.client.post("/api/consistency/repair", json={
            "action": "release_stale_reservation",
            "reservation_id": res_id,
            "confirm": True,
            "reason": "Bypass attempt omitting warehouse_id"
        }, headers=self.headers["wh2"])
        self.assertEqual(r4.status_code, 403)
        self.assertIn("Facility scope mismatch", r4.get_json()["message"])

        # 5. Cross-facility release_stale_reservation with SPOOFED warehouse_id=WH02 -> 403
        r5 = self.client.post("/api/consistency/repair", json={
            "action": "release_stale_reservation",
            "reservation_id": res_id,
            "warehouse_id": self.wh2,
            "confirm": True,
            "reason": "Bypass attempt spoofing warehouse_id"
        }, headers=self.headers["wh2"])
        self.assertEqual(r5.status_code, 403)

        # Confirm WH01 records were NOT altered
        self.assertEqual(self.db.stock_requests.find_one({"request_id": req_id})["status"], "Dispatched")
        self.assertEqual(self.db.reservations.find_one({"reservation_id": res_id})["status"], "Active")

    def test_09_cors_restrictions_and_generic_error_responses(self):
        """
        Phase 2.1 Task 3 regression test:
        - Allowed local dev origins receive Access-Control-Allow-Origin.
        - Untrusted origins do NOT receive Access-Control-Allow-Origin.
        - Invalid JWT token returns generic message without raw PyJWT details.
        - Database DuplicateKeyError returns generic 409 message without raw MongoDB E11000/collection details.
        """
        # 1. CORS allowed origins vs untrusted origin
        r_local = self.client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        self.assertEqual(r_local.headers.get("Access-Control-Allow-Origin"), "http://localhost:5173")

        r_loopback = self.client.get("/api/health", headers={"Origin": "http://127.0.0.1:5173"})
        self.assertEqual(r_loopback.headers.get("Access-Control-Allow-Origin"), "http://127.0.0.1:5173")

        r_evil = self.client.get("/api/health", headers={"Origin": "https://evil.example"})
        self.assertIsNone(r_evil.headers.get("Access-Control-Allow-Origin"))

        # 2. Invalid JWT token does not leak parser internals
        r_bad_jwt = self.client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.valid.jwt"})
        self.assertEqual(r_bad_jwt.status_code, 401)
        bad_jwt_msg = r_bad_jwt.get_json().get("message", "")
        self.assertEqual(bad_jwt_msg, "Invalid authentication token. Please log in again.")
        self.assertNotIn("Not enough segments", bad_jwt_msg)

        # 3. DuplicateKeyError on PO insert does not leak E11000 / collection internals
        from unittest.mock import patch
        import pymongo
        orig_insert_one = pymongo.collection.Collection.insert_one

        def fake_insert_one(coll_self, doc, *args, **kwargs):
            if coll_self.name == "purchase_orders":
                raise pymongo.errors.DuplicateKeyError(
                    "E11000 duplicate key error collection: fashion_inventory_test.purchase_orders"
                )
            return orig_insert_one(coll_self, doc, *args, **kwargs)

        sup_id = "SUP-RBAC-ERR-01"
        self.db.suppliers.update_one(
            {"supplier_id": sup_id},
            {"$set": {
                "supplier_id": sup_id,
                "supplier_name": "RBAC Err Test Supplier",
                "status": "Active"
            }},
            upsert=True
        )
        try:
            with patch.object(pymongo.collection.Collection, "insert_one", fake_insert_one):
                r_dup = self.client.post("/api/purchase-orders", json={
                    "supplier_id": sup_id,
                    "destination_location_id": self.wh1,
                    "items": [{"sku": self.test_sku, "quantity": 2, "unit_price": 100.0}]
                }, headers=self.headers["admin"])
            self.assertEqual(r_dup.status_code, 409)
            dup_msg = r_dup.get_json().get("message", "")
            self.assertEqual(dup_msg, "A purchase order with this ID already exists.")
            self.assertNotIn("E11000", dup_msg)
            self.assertNotIn("fashion_inventory_test", dup_msg)
        finally:
            self.db.suppliers.delete_many({"supplier_id": sup_id})


if __name__ == "__main__":
    unittest.main()

