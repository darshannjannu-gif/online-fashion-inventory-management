import os
import sys
import unittest
import json
import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

# Ensure backend root is in Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Enforce isolated test database
os.environ["MONGODB_DB"] = "fashion_inventory_test"

from app import app, get_database
from auth import generate_access_token


class StockEngineTestCase(unittest.TestCase):
    """
    Test suite for E2 - Stock Request & Transfer Engine (E4 Stage 2 Authenticated):
    1. Create request: positive quantity, valid SKU, source/dest, priority, reason. Status starts Pending.
    2. Approve & reserve: atomically check available stock, reserve quantity, create reservation.
    3. Reject request: reject pending request with reason, stock unchanged.
    4. Dispatch: only approved request with active reservation, prevent duplicate dispatch, deduct source stock.
    5. Receive: only dispatched transfer, update destination inventory, close reservation, prevent duplicate receipt.
    6. Failure handling: negative stock, over-reservation, duplicate approvals, invalid transitions.
    7. Concurrency safety: atomic $expr and transaction/compensation under concurrent approvals.
    8. Audit history: transactions logged for every stock-changing action with authenticated actor.
    9. Role authorization & facility scope: verified token-based checks for request, approve, dispatch, and receive.
    """

    @classmethod
    def clean_test_records(cls):
        """Unconditionally clean up all test documents created for dedicated test SKU and test users."""
        if cls.db is not None:
            cls.db.stock_requests.delete_many({
                "$or": [{"sku": cls.test_sku}, {"request_id": {"$in": cls.created_req_ids}}]
            })
            cls.db.reservations.delete_many({
                "$or": [{"sku": cls.test_sku}, {"reservation_id": {"$in": cls.created_res_ids}}]
            })
            cls.db.transfers.delete_many({
                "$or": [{"sku": cls.test_sku}, {"transfer_id": {"$in": cls.created_trf_ids}}]
            })
            cls.db.transactions.delete_many({
                "$or": [
                    {"sku": cls.test_sku},
                    {"transaction_id": {"$in": cls.created_txn_ids}},
                    {"reference_id": {"$in": cls.created_req_ids + cls.created_res_ids + cls.created_trf_ids}}
                ]
            })
            cls.db.inventory.delete_many({"sku": cls.test_sku})
            cls.db.products.delete_many({"sku": cls.test_sku})
            cls.db.low_stock.delete_many({"sku": cls.test_sku})
            cls.db.users.delete_many({
                "username": {"$in": [
                    "test_se_store_mgr", "test_se_store_mgr2",
                    "test_se_wh_mgr", "test_se_wh_mgr2",
                    "test_se_admin", "test_se_staff"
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
            raise RuntimeError("Database connection unavailable for running tests.")

        # Dedicated, isolated test SKU (never uses shared production baseline records)
        cls.test_sku = "TEST-SE-SKU-01"
        cls.source_loc = "WH01"
        cls.dest_loc = "ST01"

        # Track all created IDs for pristine teardown
        cls.created_req_ids = []
        cls.created_res_ids = []
        cls.created_trf_ids = []
        cls.created_txn_ids = []

        # Pre-clean any leftover test artifacts from prior runs
        cls.clean_test_records()

        # Seed test users for E4 Stage 2 verified token authentication
        cls.test_users = [
            {"user_id": "USR_TEST_SE_SM1", "username": "test_se_store_mgr", "role": "Store Manager", "facility_id": cls.dest_loc, "status": "Active"},
            {"user_id": "USR_TEST_SE_SM2", "username": "test_se_store_mgr2", "role": "Store Manager", "facility_id": "ST02", "status": "Active"},
            {"user_id": "USR_TEST_SE_WM1", "username": "test_se_wh_mgr", "role": "Warehouse Manager", "facility_id": cls.source_loc, "status": "Active"},
            {"user_id": "USR_TEST_SE_WM2", "username": "test_se_wh_mgr2", "role": "Warehouse Manager", "facility_id": "WH02", "status": "Active"},
            {"user_id": "USR_TEST_SE_ADM", "username": "test_se_admin", "role": "Admin", "facility_id": "all", "status": "Active"},
            {"user_id": "USR_TEST_SE_STF", "username": "test_se_staff", "role": "Store Staff", "facility_id": cls.dest_loc, "status": "Active"},
        ]
        for u in cls.test_users:
            cls.db.users.delete_many({"username": u["username"]})
            cls.db.users.insert_one(dict(u))

        cls.store_token = generate_access_token(cls.test_users[0])
        cls.store_headers = {"Authorization": f"Bearer {cls.store_token}"}

        cls.store2_token = generate_access_token(cls.test_users[1])
        cls.store2_headers = {"Authorization": f"Bearer {cls.store2_token}"}

        cls.wh_token = generate_access_token(cls.test_users[2])
        cls.wh_headers = {"Authorization": f"Bearer {cls.wh_token}"}

        cls.wh2_token = generate_access_token(cls.test_users[3])
        cls.wh2_headers = {"Authorization": f"Bearer {cls.wh2_token}"}

        cls.admin_token = generate_access_token(cls.test_users[4])
        cls.admin_headers = {"Authorization": f"Bearer {cls.admin_token}"}

        cls.staff_token = generate_access_token(cls.test_users[5])
        cls.staff_headers = {"Authorization": f"Bearer {cls.staff_token}"}

        # Ensure required test locations exist without altering other records
        for loc_id, loc_name, loc_type in [
            ("WH01", "Central Warehouse", "Warehouse"),
            ("WH02", "West Hub Warehouse", "Warehouse"),
            ("ST01", "Indiranagar Store", "Store"),
            ("ST02", "Koramangala Store", "Store")
        ]:
            cls.db.locations.update_one(
                {"location_id": loc_id},
                {"$setOnInsert": {"location_id": loc_id, "location_name": loc_name, "location_type": loc_type, "city": "Bengaluru"}},
                upsert=True
            )

        # Seed dedicated test product in catalog
        cls.db.products.update_one(
            {"sku": cls.test_sku},
            {"$set": {
                "sku": cls.test_sku,
                "name": "Test Stock Engine Apparel",
                "category": "Shirts",
                "price": 49.99,
                "brand": "TestBrand",
                "variants": [{"variant_id": "V-TEST-SE-01", "color": "Navy", "size": "M"}]
            }},
            upsert=True
        )

        # Seed dedicated source warehouse inventory
        cls.src_qoh = 60
        cls.src_reserved = 0
        cls.db.inventory.update_one(
            {"sku": cls.test_sku, "location_id": cls.source_loc},
            {"$set": {
                "inventory_id": f"INV-{cls.test_sku}-{cls.source_loc}",
                "sku": cls.test_sku,
                "variant_id": "V-TEST-SE-01",
                "location_id": cls.source_loc,
                "location_name": "Central Warehouse",
                "location_type": "Warehouse",
                "city": "Bengaluru",
                "quantity_on_hand": cls.src_qoh,
                "reserved_quantity": cls.src_reserved,
                "reorder_level": 12,
                "last_updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            }},
            upsert=True
        )

        # Seed dedicated destination store inventory
        cls.dst_qoh = 10
        cls.dst_reserved = 0
        cls.db.inventory.update_one(
            {"sku": cls.test_sku, "location_id": cls.dest_loc},
            {"$set": {
                "inventory_id": f"INV-{cls.test_sku}-{cls.dest_loc}",
                "sku": cls.test_sku,
                "variant_id": "V-TEST-SE-01",
                "location_id": cls.dest_loc,
                "location_name": "Hubli Store",
                "location_type": "Store",
                "city": "Hubli",
                "quantity_on_hand": cls.dst_qoh,
                "reserved_quantity": cls.dst_reserved,
                "reorder_level": 12,
                "last_updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            }},
            upsert=True
        )

    @classmethod
    def tearDownClass(cls):
        """Restore exact baseline inventory state and clean up test records."""
        cls.clean_test_records()

    def test_01_create_request_success(self):
        """Test Store Manager creating a valid stock request in Pending status."""
        payload = {
            "sku": self.test_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": 3,
            "priority": "High",
            "reason": "Weekend fashion promotion replenishment"
        }
        resp = self.client.post("/api/stock-requests", json=payload, headers=self.store_headers)
        self.assertEqual(resp.status_code, 201)
        data = json.loads(resp.data)
        self.assertTrue(data["success"])
        req = data["request"]
        self.assertEqual(req["status"], "Pending")
        self.assertEqual(req["sku"], self.test_sku)
        self.assertEqual(req["requested_quantity"], 3)
        self.assertEqual(req["priority"], "High")
        self.assertEqual(req["requested_by"], "test_se_store_mgr")
        self.assertIn("request_id", req)
        self.created_req_ids.append(req["request_id"])

        # Confirm stock has NOT changed at creation time
        inv = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.source_loc})
        self.assertEqual(inv["quantity_on_hand"], self.src_qoh)
        self.assertEqual(inv["reserved_quantity"], self.src_reserved)

    def test_02_create_request_validations(self):
        """Test validation rules for request creation."""
        # A. Missing reason
        resp = self.client.post("/api/stock-requests", json={
            "sku": self.test_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": 2,
            "reason": "   "
        }, headers=self.store_headers)
        self.assertEqual(resp.status_code, 400)
        self.assertIn("reason is strictly required", json.loads(resp.data)["message"].lower())

        # B. Non-positive quantity
        resp = self.client.post("/api/stock-requests", json={
            "sku": self.test_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": 0,
            "reason": "Invalid qty test"
        }, headers=self.store_headers)
        self.assertEqual(resp.status_code, 400)

        # C. Identical source and destination
        resp = self.client.post("/api/stock-requests", json={
            "sku": self.test_sku,
            "from_location_id": self.dest_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": 2,
            "reason": "Same facility test"
        }, headers=self.store_headers)
        self.assertEqual(resp.status_code, 400)

        # D. Non-existent SKU
        resp = self.client.post("/api/stock-requests", json={
            "sku": "NON-EXISTENT-SKU-999",
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": 2,
            "reason": "Non-existent SKU test"
        }, headers=self.store_headers)
        self.assertEqual(resp.status_code, 404)

        # E. Unauthorized role (Warehouse Manager cannot create store requests)
        resp = self.client.post("/api/stock-requests", json={
            "sku": self.test_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": 2,
            "reason": "Unauthorized test"
        }, headers=self.wh_headers)
        self.assertEqual(resp.status_code, 403)

        # F. Facility Scope Mismatch (Store Manager at ST02 cannot request stock for ST01)
        resp_scope = self.client.post("/api/stock-requests", json={
            "sku": self.test_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,  # ST01
            "requested_quantity": 2,
            "reason": "Cross-facility violation test"
        }, headers=self.store2_headers)  # ST02 token
        self.assertEqual(resp_scope.status_code, 403)
        self.assertIn("Facility scope mismatch", json.loads(resp_scope.data)["message"])

    def test_03_insufficient_stock_approval_rejection(self):
        """Test approval is rejected when requested quantity exceeds available stock."""
        # Create request asking for 99,999 units
        create_resp = self.client.post("/api/stock-requests", json={
            "sku": self.test_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": 99999,
            "reason": "Huge replenishment request"
        }, headers=self.store_headers)
        self.assertEqual(create_resp.status_code, 201)
        req_id = json.loads(create_resp.data)["request"]["request_id"]
        self.created_req_ids.append(req_id)

        # Warehouse Manager attempts to approve
        approve_resp = self.client.post(
            f"/api/stock-requests/{req_id}/approve",
            json={"notes": "Attempting approval"},
            headers=self.wh_headers
        )
        self.assertEqual(approve_resp.status_code, 400)
        err = json.loads(approve_resp.data)
        self.assertEqual(err["error"], "Insufficient Stock")

        # Confirm request remains Pending and no reservations or stock changes occurred
        req_in_db = self.db.stock_requests.find_one({"request_id": req_id})
        self.assertEqual(req_in_db["status"], "Pending")
        res_count = self.db.reservations.count_documents({"request_id": req_id})
        self.assertEqual(res_count, 0)

    def test_04_reject_pending_request(self):
        """Test Warehouse Manager rejecting a pending request with a mandatory reason."""
        create_resp = self.client.post("/api/stock-requests", json={
            "sku": self.test_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": 2,
            "reason": "Test request to be rejected"
        }, headers=self.store_headers)
        req_id = json.loads(create_resp.data)["request"]["request_id"]
        self.created_req_ids.append(req_id)

        # 1. Attempt rejection without reason -> 400
        reject_fail = self.client.post(
            f"/api/stock-requests/{req_id}/reject",
            json={"reason": "   "},
            headers=self.wh_headers
        )
        self.assertEqual(reject_fail.status_code, 400)

        # 2. Reject with valid reason -> 200
        rejection_reason = "Allocated for VIP store promotion in Bengaluru"
        reject_resp = self.client.post(
            f"/api/stock-requests/{req_id}/reject",
            json={"reason": rejection_reason},
            headers=self.wh_headers
        )
        self.assertEqual(reject_resp.status_code, 200)
        data = json.loads(reject_resp.data)
        self.assertTrue(data["success"])
        self.assertEqual(data["request"]["status"], "Rejected")
        self.assertEqual(data["request"]["rejection_reason"], rejection_reason)
        self.assertEqual(data["request"]["rejected_by"], "test_se_wh_mgr")

        # 3. Attempting to approve rejected request -> 409
        appr_after_reject = self.client.post(
            f"/api/stock-requests/{req_id}/approve",
            json={},
            headers=self.wh_headers
        )
        self.assertEqual(appr_after_reject.status_code, 409)

        # 4. Attempting to reject again -> 409
        reject_again = self.client.post(
            f"/api/stock-requests/{req_id}/reject",
            json={"reason": "Duplicate reject"},
            headers=self.wh_headers
        )
        self.assertEqual(reject_again.status_code, 409)

    def test_05_invalid_status_transitions(self):
        """Test rejection of illegal status transitions."""
        create_resp = self.client.post("/api/stock-requests", json={
            "sku": self.test_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": 1,
            "reason": "Transition test request"
        }, headers=self.store_headers)
        req_id = json.loads(create_resp.data)["request"]["request_id"]
        self.created_req_ids.append(req_id)

        # Attempt to dispatch Pending request before approval -> 400
        disp_resp = self.client.post(
            f"/api/stock-requests/{req_id}/dispatch",
            json={},
            headers=self.wh_headers
        )
        self.assertEqual(disp_resp.status_code, 400)
        self.assertIn("must be approved", json.loads(disp_resp.data)["message"].lower())

        # Attempt to receive Pending request before dispatch -> 404 / 400
        rec_resp = self.client.post(
            f"/api/stock-requests/{req_id}/receive",
            json={},
            headers=self.store_headers
        )
        self.assertIn(rec_resp.status_code, [400, 404])

    def test_06_complete_lifecycle_workflow(self):
        """
        Test the entire E2 lifecycle end-to-end:
        Create (Pending) -> Approve (Approved + Active Reservation + Audit)
        -> Dispatch (Dispatched + Deducted Stock + Transfer Manifest + Audit)
        -> Receive (Received + Destination Stock Added + Closed Reservation + Audit).
        """
        qty = 2
        src_inv_before = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.source_loc})
        dst_inv_before = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.dest_loc})
        src_qoh_0 = src_inv_before["quantity_on_hand"]
        src_res_0 = src_inv_before["reserved_quantity"]
        dst_qoh_0 = dst_inv_before["quantity_on_hand"] if dst_inv_before else 0

        # 1. CREATE REQUEST
        c_resp = self.client.post("/api/stock-requests", json={
            "sku": self.test_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": qty,
            "priority": "Normal",
            "reason": "Complete lifecycle test run"
        }, headers=self.store_headers)
        self.assertEqual(c_resp.status_code, 201)
        req_id = json.loads(c_resp.data)["request"]["request_id"]
        self.created_req_ids.append(req_id)

        # 2. APPROVE & RESERVE
        a_resp = self.client.post(
            f"/api/stock-requests/{req_id}/approve",
            json={"notes": "Approved for transfer"},
            headers=self.wh_headers
        )
        self.assertEqual(a_resp.status_code, 200)
        a_data = json.loads(a_resp.data)
        self.assertTrue(a_data["success"])
        self.assertEqual(a_data["request"]["status"], "Approved")
        self.assertEqual(a_data["transaction"]["performed_by"], "test_se_wh_mgr")

        res_id = a_data["reservation"]["reservation_id"]
        self.created_res_ids.append(res_id)
        self.created_txn_ids.append(a_data["transaction"]["transaction_id"])

        # Check inventory at source: reserved increased, on-hand unchanged
        src_inv_after_appr = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.source_loc})
        self.assertEqual(src_inv_after_appr["reserved_quantity"], src_res_0 + qty)
        self.assertEqual(src_inv_after_appr["quantity_on_hand"], src_qoh_0)

        # Verify duplicate approval is prevented -> 409
        dup_appr = self.client.post(
            f"/api/stock-requests/{req_id}/approve",
            json={},
            headers=self.wh_headers
        )
        self.assertEqual(dup_appr.status_code, 409)

        # 3. DISPATCH
        d_resp = self.client.post(f"/api/stock-requests/{req_id}/dispatch", json={
            "carrier": "BlueDart Express",
            "tracking_number": "BD-TEST-001"
        }, headers=self.wh_headers)
        self.assertEqual(d_resp.status_code, 200)
        d_data = json.loads(d_resp.data)
        self.assertTrue(d_data["success"])
        self.assertEqual(d_data["request"]["status"], "Dispatched")
        self.assertEqual(d_data["transaction"]["performed_by"], "test_se_wh_mgr")

        trf_id = d_data["transfer"]["transfer_id"]
        self.created_trf_ids.append(trf_id)
        self.created_txn_ids.append(d_data["transaction"]["transaction_id"])

        # Check inventory at source: on-hand and reserved both decremented by qty
        src_inv_after_disp = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.source_loc})
        self.assertEqual(src_inv_after_disp["quantity_on_hand"], src_qoh_0 - qty)
        self.assertEqual(src_inv_after_disp["reserved_quantity"], src_res_0)

        # Verify duplicate dispatch is prevented -> 409
        dup_disp = self.client.post(
            f"/api/stock-requests/{req_id}/dispatch",
            json={},
            headers=self.wh_headers
        )
        self.assertEqual(dup_disp.status_code, 409)

        # 4. RECEIVE
        r_resp = self.client.post(
            f"/api/transfers/{trf_id}/receive",
            json={"notes": "Arrived in good condition"},
            headers=self.store_headers
        )
        self.assertEqual(r_resp.status_code, 200)
        r_data = json.loads(r_resp.data)
        self.assertTrue(r_data["success"])
        self.assertEqual(r_data["transfer"]["status"], "Received")
        self.assertEqual(r_data["request"]["status"], "Received")
        self.assertEqual(r_data["transaction"]["performed_by"], "test_se_store_mgr")
        self.created_txn_ids.append(r_data["transaction"]["transaction_id"])

        # Destination inventory incremented
        dst_inv_after_rec = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.dest_loc})
        self.assertEqual(dst_inv_after_rec["quantity_on_hand"], dst_qoh_0 + qty)

        # Reservation closed (status: Released)
        res_after_rec = self.db.reservations.find_one({"reservation_id": res_id})
        self.assertEqual(res_after_rec["status"], "Released")

        # Verify duplicate receipt is prevented -> 409
        dup_rec = self.client.post(
            f"/api/transfers/{trf_id}/receive",
            json={},
            headers=self.store_headers
        )
        self.assertEqual(dup_rec.status_code, 409)

        # Audit History Verification: confirm all 3 transactions exist and match
        txns = list(self.db.transactions.find({"reference_id": {"$in": [req_id, trf_id]}}))
        types = [t["transaction_type"] for t in txns]
        self.assertIn("Reservation", types)
        self.assertIn("Transfer Out", types)
        self.assertIn("Transfer In", types)

    def test_07_role_authorization_enforcement(self):
        """Test backend authorization rejects unauthorized roles and facility mismatches."""
        # 1. Create request with Store Staff -> 403
        resp1 = self.client.post("/api/stock-requests", json={
            "sku": self.test_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": 1,
            "reason": "Unauthorized store staff"
        }, headers=self.staff_headers)
        self.assertEqual(resp1.status_code, 403)

        # Create valid pending request for approval test
        c_resp = self.client.post("/api/stock-requests", json={
            "sku": self.test_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": 1,
            "reason": "Role auth test"
        }, headers=self.store_headers)
        self.assertEqual(c_resp.status_code, 201)
        req_id = json.loads(c_resp.data)["request"]["request_id"]
        self.created_req_ids.append(req_id)

        # 2. Store Manager attempting to approve request -> 403
        resp2 = self.client.post(
            f"/api/stock-requests/{req_id}/approve",
            json={},
            headers=self.store_headers
        )
        self.assertEqual(resp2.status_code, 403)

        # 3. Store Staff attempting to reject request -> 403
        resp3 = self.client.post(
            f"/api/stock-requests/{req_id}/reject",
            json={"reason": "Staff unauthorized"},
            headers=self.staff_headers
        )
        self.assertEqual(resp3.status_code, 403)

        # 3b. Facility Mismatch: Warehouse Manager at WH02 attempting to approve request from WH01 -> 403
        resp_wh2 = self.client.post(
            f"/api/stock-requests/{req_id}/approve",
            json={},
            headers=self.wh2_headers
        )
        self.assertEqual(resp_wh2.status_code, 403)
        self.assertIn("Facility scope mismatch", json.loads(resp_wh2.data)["message"])

        # Approve properly with authorized WH01 Warehouse Manager
        a_resp = self.client.post(
            f"/api/stock-requests/{req_id}/approve",
            json={},
            headers=self.wh_headers
        )
        self.assertEqual(a_resp.status_code, 200)
        self.created_res_ids.append(json.loads(a_resp.data)["reservation"]["reservation_id"])
        self.created_txn_ids.append(json.loads(a_resp.data)["transaction"]["transaction_id"])

        # 4. Store Staff attempting to dispatch -> 403
        resp4 = self.client.post(
            f"/api/stock-requests/{req_id}/dispatch",
            json={},
            headers=self.staff_headers
        )
        self.assertEqual(resp4.status_code, 403)

        # 4b. Facility Mismatch: Warehouse Manager at WH02 attempting to dispatch from WH01 -> 403
        resp_disp_wh2 = self.client.post(
            f"/api/stock-requests/{req_id}/dispatch",
            json={},
            headers=self.wh2_headers
        )
        self.assertEqual(resp_disp_wh2.status_code, 403)

        # Dispatch properly with authorized WH01 Warehouse Manager
        d_resp = self.client.post(
            f"/api/stock-requests/{req_id}/dispatch",
            json={},
            headers=self.wh_headers
        )
        self.assertEqual(d_resp.status_code, 200)
        trf_id = json.loads(d_resp.data)["transfer"]["transfer_id"]
        self.created_trf_ids.append(trf_id)
        self.created_txn_ids.append(json.loads(d_resp.data)["transaction"]["transaction_id"])

        # 5. Store Staff attempting to receive -> 403
        resp5 = self.client.post(
            f"/api/transfers/{trf_id}/receive",
            json={},
            headers=self.staff_headers
        )
        self.assertEqual(resp5.status_code, 403)

        # 5b. Facility Mismatch: Store Manager at ST02 attempting to receive ST01 transfer -> 403
        resp_rec_st2 = self.client.post(
            f"/api/transfers/{trf_id}/receive",
            json={},
            headers=self.store2_headers
        )
        self.assertEqual(resp_rec_st2.status_code, 403)
        self.assertIn("Facility scope mismatch", json.loads(resp_rec_st2.data)["message"])

        # Clean up by receiving properly with destination Store Manager (ST01)
        r_resp = self.client.post(
            f"/api/transfers/{trf_id}/receive",
            json={},
            headers=self.store_headers
        )
        self.assertEqual(r_resp.status_code, 200)
        self.created_txn_ids.append(json.loads(r_resp.data)["transaction"]["transaction_id"])

    def test_08_concurrent_approvals_atomic_protection(self):
        """
        Test atomic update precondition and transaction lock under concurrent approvals.
        Ensures that concurrent approvals cannot over-reserve stock or cause negative available stock.
        """
        inv = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.source_loc})
        avail = inv["quantity_on_hand"] - inv["reserved_quantity"]
        if avail < 2:
            self.skipTest("Not enough available stock to run concurrent approval test.")

        # Create 2 requests, each asking for `avail` units (together they demand 2 * avail > avail)
        req_ids = []
        for i in range(2):
            resp = self.client.post("/api/stock-requests", json={
                "sku": self.test_sku,
                "from_location_id": self.source_loc,
                "to_location_id": self.dest_loc,
                "requested_quantity": avail,
                "priority": "Urgent",
                "reason": f"Concurrent test request {i+1}"
            }, headers=self.store_headers)
            self.assertEqual(resp.status_code, 201)
            rid = json.loads(resp.data)["request"]["request_id"]
            req_ids.append(rid)
            self.created_req_ids.append(rid)

        # Concurrently attempt to approve both requests
        def attempt_approval(rid, worker_id):
            client = self.app.test_client()
            r = client.post(
                f"/api/stock-requests/{rid}/approve",
                json={"notes": f"Worker-{worker_id}"},
                headers=self.wh_headers
            )
            return r.status_code, json.loads(r.data)

        results = []
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(attempt_approval, req_ids[i], i) for i in range(2)]
            for future in as_completed(futures):
                results.append(future.result())

        # Immediately track all created reservation and transaction IDs BEFORE assertions
        for r_code, r_body in results:
            if r_code == 200 and isinstance(r_body, dict):
                if "reservation" in r_body and "reservation_id" in r_body["reservation"]:
                    self.created_res_ids.append(r_body["reservation"]["reservation_id"])
                if "transaction" in r_body and "transaction_id" in r_body["transaction"]:
                    self.created_txn_ids.append(r_body["transaction"]["transaction_id"])

        successes = [r for r in results if r[0] == 200]
        rejections = [r for r in results if r[0] in [400, 409]]

        # Exactly 1 request should have succeeded, and the second rejected due to insufficient available stock!
        self.assertEqual(len(successes), 1, f"Expected 1 success, got {len(successes)}")
        self.assertEqual(len(rejections), 1, f"Expected 1 rejection, got {len(rejections)}")

        # Check inventory: available stock must be >= 0 (never negative!)
        inv_after = self.db.inventory.find_one({"sku": self.test_sku, "location_id": self.source_loc})
        self.assertGreaterEqual(inv_after["quantity_on_hand"], inv_after["reserved_quantity"])

        # Release the reservation by rolling back reserved quantity
        self.db.inventory.update_one(
            {"sku": self.test_sku, "location_id": self.source_loc},
            {"$inc": {"reserved_quantity": -avail}}
        )


if __name__ == "__main__":
    unittest.main()
