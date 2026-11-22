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

from app import app, get_database, validate_inventory_invariants, run_consistency_audit
from auth import generate_access_token


class ConsistencyEngineTestCase(unittest.TestCase):
    """
    Test suite for E3 - Stock Consistency Engine (E4 Stage 2 Authenticated):
    1. Stock invariant enforcement (quantity_on_hand >= reserved_quantity >= 0).
    2. Over-reservation prevention via API.
    3. Duplicate lifecycle records prevention (duplicate approval, dispatch, receipt).
    4. Non-destructive consistency audit endpoint (GET /api/consistency/audit) requiring verified auth.
    5. Repair guardrails: Authorization (403), confirmation (400), reason (400).
    6. Unambiguous reservation reconciliation repair execution with audit ledger.
    7. Unambiguous stale reservation release repair execution.
    8. Ambiguous repair rejection (422 Unprocessable Entity).
    9. Concurrency safety verifying invariants under race conditions.
    """

    @classmethod
    def clean_test_records(cls):
        """Unconditionally clean up all test documents created for dedicated test SKUs using exact identifiers."""
        if cls.db is not None:
            # Clean up all created test documents using exact known fixture SKUs and tracked IDs
            known_fixtures = [
                cls.catalog_sku,
                "TEST-SKU-RECON-01",
                "TEST-SKU-STALE-02",
                "TEST-SKU-AMBIG-03",
                "TEST-SKU-CONC-04"
            ]
            all_test_skus = list(set(cls.created_skus + known_fixtures))
            cls.db.products.delete_many({"sku": {"$in": all_test_skus}})
            cls.db.inventory.delete_many({"sku": {"$in": all_test_skus}})
            cls.db.low_stock.delete_many({"sku": {"$in": all_test_skus}})
            cls.db.stock_requests.delete_many({
                "$or": [{"sku": {"$in": all_test_skus}}, {"request_id": {"$in": cls.created_req_ids}}]
            })
            cls.db.reservations.delete_many({
                "$or": [{"sku": {"$in": all_test_skus}}, {"reservation_id": {"$in": cls.created_res_ids}}]
            })
            cls.db.transfers.delete_many({
                "$or": [{"sku": {"$in": all_test_skus}}, {"transfer_id": {"$in": cls.created_trf_ids}}]
            })
            cls.db.transactions.delete_many({
                "$or": [
                    {"sku": {"$in": all_test_skus}},
                    {"transaction_id": {"$in": cls.created_txn_ids}},
                    {"reference_id": {"$in": cls.created_req_ids + cls.created_res_ids + cls.created_trf_ids}}
                ]
            })
            cls.db.users.delete_many({
                "username": {"$in": [
                    "test_ce_admin", "test_ce_wh_mgr",
                    "test_ce_store_mgr", "test_ce_staff"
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
        cls.catalog_sku = "TEST-CE-CATALOG-SKU"
        cls.source_loc = "WH01"
        cls.dest_loc = "ST01"

        # Track all created test IDs for clean teardown
        cls.created_skus = [cls.catalog_sku]
        cls.created_req_ids = []
        cls.created_res_ids = []
        cls.created_trf_ids = []
        cls.created_txn_ids = []

        # Pre-clean any leftover test artifacts from prior runs
        cls.clean_test_records()

        # Seed test users for E4 Stage 2 token authentication
        cls.test_users = [
            {"user_id": "USR_TEST_CE_ADM", "username": "test_ce_admin", "role": "Admin", "facility_id": "all", "status": "Active"},
            {"user_id": "USR_TEST_CE_WM", "username": "test_ce_wh_mgr", "role": "Warehouse Manager", "facility_id": cls.source_loc, "status": "Active"},
            {"user_id": "USR_TEST_CE_SM", "username": "test_ce_store_mgr", "role": "Store Manager", "facility_id": cls.dest_loc, "status": "Active"},
            {"user_id": "USR_TEST_CE_STF", "username": "test_ce_staff", "role": "Store Staff", "facility_id": cls.dest_loc, "status": "Active"}
        ]
        for u in cls.test_users:
            cls.db.users.delete_many({"username": u["username"]})
            cls.db.users.insert_one(dict(u))

        cls.admin_token = generate_access_token(cls.test_users[0])
        cls.admin_headers = {"Authorization": f"Bearer {cls.admin_token}"}

        cls.wh_token = generate_access_token(cls.test_users[1])
        cls.wh_headers = {"Authorization": f"Bearer {cls.wh_token}"}

        cls.store_token = generate_access_token(cls.test_users[2])
        cls.store_headers = {"Authorization": f"Bearer {cls.store_token}"}

        cls.staff_token = generate_access_token(cls.test_users[3])
        cls.staff_headers = {"Authorization": f"Bearer {cls.staff_token}"}

        # Seed dedicated test product in catalog
        cls.db.products.update_one(
            {"sku": cls.catalog_sku},
            {"$set": {
                "sku": cls.catalog_sku,
                "name": "Test Consistency Engine Product",
                "category": "Shirts",
                "price": 34.99,
                "brand": "TestBrand",
                "variants": [{"variant_id": "V-TEST-CE-01", "color": "White", "size": "L"}]
            }},
            upsert=True
        )

        # Seed dedicated source warehouse inventory
        cls.src_qoh = 50
        cls.src_reserved = 0
        cls.db.inventory.update_one(
            {"sku": cls.catalog_sku, "location_id": cls.source_loc},
            {"$set": {
                "inventory_id": f"INV-{cls.catalog_sku}-{cls.source_loc}",
                "sku": cls.catalog_sku,
                "variant_id": "V-TEST-CE-01",
                "location_id": cls.source_loc,
                "location_name": "Central Warehouse",
                "location_type": "Warehouse",
                "city": "Bengaluru",
                "quantity_on_hand": cls.src_qoh,
                "reserved_quantity": cls.src_reserved,
                "reorder_level": 10,
                "last_updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            }},
            upsert=True
        )

        # Seed dedicated destination store inventory
        cls.dst_qoh = 5
        cls.dst_reserved = 0
        cls.db.inventory.update_one(
            {"sku": cls.catalog_sku, "location_id": cls.dest_loc},
            {"$set": {
                "inventory_id": f"INV-{cls.catalog_sku}-{cls.dest_loc}",
                "sku": cls.catalog_sku,
                "variant_id": "V-TEST-CE-01",
                "location_id": cls.dest_loc,
                "location_name": "Hubli Store",
                "location_type": "Store",
                "city": "Hubli",
                "quantity_on_hand": cls.dst_qoh,
                "reserved_quantity": cls.dst_reserved,
                "reorder_level": 5,
                "last_updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            }},
            upsert=True
        )

    @classmethod
    def tearDownClass(cls):
        """Restore exact baseline inventory state and clean up test records."""
        cls.clean_test_records()

    def test_01_stock_invariant_validator(self):
        """Enforce stock invariant: quantity_on_hand >= reserved_quantity >= 0."""
        # Valid inventory doc
        valid_doc = {"sku": "V1", "location_id": "WH01", "quantity_on_hand": 10, "reserved_quantity": 4}
        self.assertEqual(validate_inventory_invariants(valid_doc), [])

        # Violation: reserved > on_hand
        inv_over_reserved = {"sku": "V2", "location_id": "WH01", "quantity_on_hand": 5, "reserved_quantity": 10}
        v1 = validate_inventory_invariants(inv_over_reserved)
        self.assertTrue(len(v1) > 0)
        self.assertIn("Over-reserved stock", v1[0])

        # Violation: negative reserved
        inv_neg_res = {"sku": "V3", "location_id": "WH01", "quantity_on_hand": 5, "reserved_quantity": -1}
        v2 = validate_inventory_invariants(inv_neg_res)
        self.assertTrue(len(v2) > 0)
        self.assertIn("Negative reserved stock", v2[0])

        # Violation: negative on_hand
        inv_neg_qoh = {"sku": "V4", "location_id": "WH01", "quantity_on_hand": -5, "reserved_quantity": 0}
        v3 = validate_inventory_invariants(inv_neg_qoh)
        self.assertTrue(len(v3) > 0)
        self.assertIn("Negative stock on hand", v3[0])

    def test_02_prevent_over_reservation_api(self):
        """API must prevent reservations from exceeding available stock."""
        inv = self.db.inventory.find_one({"sku": self.catalog_sku, "location_id": self.source_loc})
        avail = int(inv["quantity_on_hand"]) - int(inv.get("reserved_quantity", 0))

        # Request more than available
        over_qty = avail + 20
        create_res = self.client.post("/api/stock-requests", json={
            "sku": self.catalog_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "quantity": over_qty,
            "priority": "High",
            "reason": "Test over-reservation prevention"
        }, headers=self.store_headers)
        self.assertEqual(create_res.status_code, 201)
        req_id = create_res.get_json()["request"]["request_id"]
        self.created_req_ids.append(req_id)

        # Warehouse Manager approval must fail with 400
        appr_res = self.client.post(
            f"/api/stock-requests/{req_id}/approve",
            json={},
            headers=self.wh_headers
        )
        self.assertEqual(appr_res.status_code, 400)
        self.assertIn("Insufficient available stock", appr_res.get_json()["message"])

        # Inventory invariant unchanged
        inv_after = self.db.inventory.find_one({"sku": self.catalog_sku, "location_id": self.source_loc})
        self.assertEqual(int(inv_after["quantity_on_hand"]), int(inv["quantity_on_hand"]))
        self.assertEqual(int(inv_after.get("reserved_quantity", 0)), int(inv.get("reserved_quantity", 0)))
        self.assertEqual(validate_inventory_invariants(inv_after), [])

    def test_03_prevent_duplicate_lifecycle_records(self):
        """Prevent duplicate approvals, duplicate active reservations, and duplicate dispatches."""
        # Create request within available stock
        create_res = self.client.post("/api/stock-requests", json={
            "sku": self.catalog_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "quantity": 2,
            "priority": "Normal",
            "reason": "Duplicate lifecycle prevention test"
        }, headers=self.store_headers)
        self.assertEqual(create_res.status_code, 201)
        req_id = create_res.get_json()["request"]["request_id"]
        self.created_req_ids.append(req_id)

        # 1. First approval succeeds
        appr1 = self.client.post(
            f"/api/stock-requests/{req_id}/approve",
            json={},
            headers=self.wh_headers
        )
        self.assertEqual(appr1.status_code, 200)
        res_id = appr1.get_json()["reservation"]["reservation_id"]
        self.created_res_ids.append(res_id)
        self.created_txn_ids.append(appr1.get_json()["transaction"]["transaction_id"])

        # 2. Duplicate approval must be rejected with 409
        appr2 = self.client.post(
            f"/api/stock-requests/{req_id}/approve",
            json={},
            headers=self.wh_headers
        )
        self.assertEqual(appr2.status_code, 409)

        # Verify only 1 active reservation exists
        active_count = self.db.reservations.count_documents({"request_id": req_id, "status": "Active"})
        self.assertEqual(active_count, 1)

        # 3. First dispatch succeeds
        disp1 = self.client.post(
            f"/api/stock-requests/{req_id}/dispatch",
            json={},
            headers=self.wh_headers
        )
        self.assertEqual(disp1.status_code, 200)
        trf_id = disp1.get_json()["transfer"]["transfer_id"]
        self.created_trf_ids.append(trf_id)
        self.created_txn_ids.append(disp1.get_json()["transaction"]["transaction_id"])

        # 4. Duplicate dispatch must be rejected with 409
        disp2 = self.client.post(
            f"/api/stock-requests/{req_id}/dispatch",
            json={},
            headers=self.wh_headers
        )
        self.assertEqual(disp2.status_code, 409)

        # 5. First receipt succeeds
        rec1 = self.client.post(
            f"/api/transfers/{trf_id}/receive",
            json={},
            headers=self.store_headers
        )
        self.assertEqual(rec1.status_code, 200)
        self.created_txn_ids.append(rec1.get_json()["transaction"]["transaction_id"])

        # 6. Duplicate receipt must be rejected with 409
        rec2 = self.client.post(
            f"/api/transfers/{trf_id}/receive",
            json={},
            headers=self.store_headers
        )
        self.assertEqual(rec2.status_code, 409)

    def test_04_consistency_audit_endpoint(self):
        """GET /api/consistency/audit reports violations without modifying any records."""
        inv_count_before = self.db.inventory.count_documents({})
        req_count_before = self.db.stock_requests.count_documents({})
        res_count_before = self.db.reservations.count_documents({})
        trf_count_before = self.db.transfers.count_documents({})

        # Call with verified admin credentials
        audit_res = self.client.get("/api/consistency/audit?limit=200", headers=self.admin_headers)
        self.assertEqual(audit_res.status_code, 200)
        data = audit_res.get_json()

        self.assertIn("status", data)
        self.assertIn("summary", data)
        self.assertIn("violations", data)

        summary = data["summary"]
        self.assertEqual(summary["total_inventory_audited"], inv_count_before)
        self.assertEqual(summary["total_requests_audited"], req_count_before)
        self.assertEqual(summary["critical_invariant_violations"], 0)
        self.assertTrue(summary["is_invariant_clean"])

        # Verify database counts are strictly unchanged (read-only audit)
        self.assertEqual(self.db.inventory.count_documents({}), inv_count_before)
        self.assertEqual(self.db.stock_requests.count_documents({}), req_count_before)
        self.assertEqual(self.db.reservations.count_documents({}), res_count_before)
        self.assertEqual(self.db.transfers.count_documents({}), trf_count_before)

    def test_05_repair_authorization_and_confirmation_guardrails(self):
        """Repair API must require authorization, confirmation, and explicit reason."""
        sku = self.catalog_sku

        # 1. Unauthorized role (Store Staff) -> 403
        unauth_res = self.client.post("/api/consistency/repair", json={
            "action": "reconcile_reserved_stock",
            "sku": sku,
            "location_id": self.source_loc,
            "confirm": True,
            "reason": "Staff attempt"
        }, headers=self.staff_headers)
        self.assertEqual(unauth_res.status_code, 403)

        # 2. Missing explicit confirmation ('confirm: true' missing or false) -> 400
        no_confirm_res = self.client.post("/api/consistency/repair", json={
            "action": "reconcile_reserved_stock",
            "sku": sku,
            "location_id": self.source_loc,
            "confirm": False,
            "reason": "Testing confirmation requirement"
        }, headers=self.admin_headers)
        self.assertEqual(no_confirm_res.status_code, 400)
        self.assertIn("Confirmation Required", no_confirm_res.get_json()["error"])

        # 3. Missing reason -> 400
        no_reason_res = self.client.post("/api/consistency/repair", json={
            "action": "reconcile_reserved_stock",
            "sku": sku,
            "location_id": self.source_loc,
            "confirm": True,
            "reason": "   "
        }, headers=self.admin_headers)
        self.assertEqual(no_reason_res.status_code, 400)
        self.assertIn("Validation Error", no_reason_res.get_json()["error"])

    def test_06_execute_unambiguous_reservation_repair(self):
        """Unambiguous repair: reconcile reserved stock to match sum of active reservations."""
        test_sku = "TEST-SKU-RECON-01"
        test_var = "V_TEST_RECON_01"
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        # Create test product and inventory
        self.db.products.insert_one({
            "sku": test_sku,
            "variant_id": test_var,
            "name": "Test Recon Shirt",
            "category": "Tops",
            "price_inr": 999.0
        })
        self.created_skus.append(test_sku)

        self.db.inventory.insert_one({
            "inventory_id": f"INV_{test_sku}_{self.source_loc}",
            "sku": test_sku,
            "variant_id": test_var,
            "location_id": self.source_loc,
            "location_name": "Central Warehouse",
            "location_type": "Warehouse",
            "city": "Bengaluru",
            "quantity_on_hand": 40,
            "reserved_quantity": 5, # Drift: 5 != 0
            "reorder_level": 5,
            "last_updated": now_iso
        })

        # Execute explicit repair with authorized Warehouse Manager
        repair_res = self.client.post("/api/consistency/repair", json={
            "action": "reconcile_reserved_stock",
            "sku": test_sku,
            "location_id": self.source_loc,
            "confirm": True,
            "reason": "Reconcile synthetic reservation drift during automated audit"
        }, headers=self.wh_headers)

        self.assertEqual(repair_res.status_code, 200)
        data = repair_res.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["inventory"]["reserved_quantity"], 0)

        # Verify audit transaction was recorded in transactions ledger
        txn = data["transaction"]
        self.created_txn_ids.append(txn["transaction_id"])
        self.assertEqual(txn["transaction_type"], "Consistency Repair")
        self.assertEqual(txn["sku"], test_sku)
        self.assertEqual(txn["quantity_change"], -5)
        self.assertEqual(txn["performed_by"], "test_ce_wh_mgr")

        # Verify invariant holds
        inv = self.db.inventory.find_one({"sku": test_sku, "location_id": self.source_loc})
        self.assertEqual(inv["reserved_quantity"], 0)
        self.assertEqual(validate_inventory_invariants(inv), [])

    def test_07_execute_unambiguous_stale_reservation_release(self):
        """Unambiguous repair: release stale reservation associated with a Rejected request."""
        test_sku = "TEST-SKU-STALE-02"
        test_var = "V_TEST_STALE_02"
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        self.db.products.insert_one({
            "sku": test_sku,
            "variant_id": test_var,
            "name": "Test Stale Shirt",
            "category": "Tops",
            "price_inr": 1299.0
        })
        self.created_skus.append(test_sku)

        self.db.inventory.insert_one({
            "inventory_id": f"INV_{test_sku}_{self.source_loc}",
            "sku": test_sku,
            "variant_id": test_var,
            "location_id": self.source_loc,
            "location_name": "Central Warehouse",
            "location_type": "Warehouse",
            "city": "Bengaluru",
            "quantity_on_hand": 30,
            "reserved_quantity": 6,
            "reorder_level": 5,
            "last_updated": now_iso
        })

        req_id = "REQ-TEST-REJ-99"
        res_id = "RES-TEST-STALE-99"
        self.db.stock_requests.insert_one({
            "request_id": req_id,
            "sku": test_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": 6,
            "status": "Rejected",
            "request_date": now_iso
        })
        self.created_req_ids.append(req_id)

        self.db.reservations.insert_one({
            "reservation_id": res_id,
            "request_id": req_id,
            "sku": test_sku,
            "warehouse_id": self.source_loc,
            "reserved_quantity": 6,
            "status": "Active",
            "reserved_date": now_iso
        })
        self.created_res_ids.append(res_id)

        # Release stale reservation via repair with Admin credentials
        repair_res = self.client.post("/api/consistency/repair", json={
            "action": "release_stale_reservation",
            "reservation_id": res_id,
            "confirm": True,
            "reason": "Releasing active reservation orphaned by rejected stock request"
        }, headers=self.admin_headers)

        self.assertEqual(repair_res.status_code, 200)
        data = repair_res.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["transaction"]["performed_by"], "test_ce_admin")
        self.created_txn_ids.append(data["transaction"]["transaction_id"])

        # Verify reservation status is Cancelled
        res_after = self.db.reservations.find_one({"reservation_id": res_id})
        self.assertEqual(res_after["status"], "Cancelled")

        # Verify inventory reserved stock safely restored
        inv_after = self.db.inventory.find_one({"sku": test_sku, "location_id": self.source_loc})
        self.assertEqual(inv_after["reserved_quantity"], 0)
        self.assertEqual(validate_inventory_invariants(inv_after), [])

    def test_08_reject_ambiguous_repairs(self):
        """Ambiguous repair attempts must be rejected with 422 Unprocessable Entity."""
        # 1. Unsupported or arbitrary action
        res = self.client.post("/api/consistency/repair", json={
            "action": "auto_repair_unknown_anomaly",
            "confirm": True,
            "reason": "Attempting arbitrary repair"
        }, headers=self.admin_headers)
        self.assertEqual(res.status_code, 422)
        self.assertIn("Ambiguous Violation", res.get_json()["error"])

        # 2. Releasing reservation for a still-pending or active request
        test_sku = "TEST-SKU-AMBIG-03"
        test_var = "V_TEST_AMBIG_03"
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        req_id = "REQ-TEST-ACTIVE-99"
        res_id = "RES-TEST-ACTIVE-99"

        self.db.products.insert_one({
            "sku": test_sku,
            "variant_id": test_var,
            "name": "Test Ambig Product",
            "price_inr": 899.0
        })
        self.created_skus.append(test_sku)

        self.db.stock_requests.insert_one({
            "request_id": req_id,
            "sku": test_sku,
            "from_location_id": self.source_loc,
            "to_location_id": self.dest_loc,
            "requested_quantity": 4,
            "status": "Approved", # Active!
            "request_date": now_iso
        })
        self.created_req_ids.append(req_id)

        self.db.reservations.insert_one({
            "reservation_id": res_id,
            "request_id": req_id,
            "sku": test_sku,
            "warehouse_id": self.source_loc,
            "reserved_quantity": 4,
            "status": "Active",
            "reserved_date": now_iso
        })
        self.created_res_ids.append(res_id)

        ambig_res = self.client.post("/api/consistency/repair", json={
            "action": "release_stale_reservation",
            "reservation_id": res_id,
            "confirm": True,
            "reason": "Attempting to release legitimate active reservation"
        }, headers=self.admin_headers)
        self.assertEqual(ambig_res.status_code, 422)

    def test_09_concurrent_operations_invariant_safety(self):
        """Under concurrent mutations, the stock invariant QOH >= Reserved >= 0 must hold."""
        test_sku = "TEST-SKU-CONC-04"
        test_var = "V_TEST_CONC_04"
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        # Create test product
        self.db.products.insert_one({
            "sku": test_sku,
            "variant_id": test_var,
            "name": "Test Concurrent Product",
            "price_inr": 1499.0
        })
        self.created_skus.append(test_sku)

        # Initialize with 20 units on hand, 0 reserved
        self.db.inventory.insert_one({
            "inventory_id": f"INV_{test_sku}_{self.source_loc}",
            "sku": test_sku,
            "variant_id": test_var,
            "location_id": self.source_loc,
            "location_name": "Central Warehouse",
            "location_type": "Warehouse",
            "city": "Bengaluru",
            "quantity_on_hand": 20,
            "reserved_quantity": 0,
            "reorder_level": 5,
            "last_updated": now_iso
        })

        # Create 4 pending requests for 10 units each (Total 40 requested, only 20 available)
        req_ids = []
        for i in range(4):
            res = self.client.post("/api/stock-requests", json={
                "sku": test_sku,
                "from_location_id": self.source_loc,
                "to_location_id": self.dest_loc,
                "quantity": 10,
                "priority": "Normal",
                "reason": f"Concurrent invariant test {i}"
            }, headers=self.store_headers)
            self.assertEqual(res.status_code, 201)
            rid = res.get_json()["request"]["request_id"]
            req_ids.append(rid)
            self.created_req_ids.append(rid)

        # Concurrently attempt approval across multiple threads with warehouse headers
        def try_approve(rid):
            with self.app.test_client() as cl:
                return cl.post(
                    f"/api/stock-requests/{rid}/approve",
                    json={},
                    headers=self.wh_headers
                )

        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [executor.submit(try_approve, rid) for rid in req_ids]
            results = [f.result() for f in as_completed(futures)]

        # Immediately track created reservations and transactions BEFORE assertions
        for r in results:
            if r.status_code == 200 and r.is_json:
                body = r.get_json()
                if "reservation" in body and "reservation_id" in body["reservation"]:
                    self.created_res_ids.append(body["reservation"]["reservation_id"])
                if "transaction" in body and "transaction_id" in body["transaction"]:
                    self.created_txn_ids.append(body["transaction"]["transaction_id"])

        success_count = sum(1 for r in results if r.status_code == 200)
        rejected_count = sum(1 for r in results if r.status_code in [400, 409])

        # Exactly 2 approvals can succeed (2 x 10 = 20 units), and at least 2 must be rejected
        self.assertLessEqual(success_count, 2)
        self.assertGreaterEqual(rejected_count, 2)

        # Verify invariant strictly holds on the final inventory document
        final_inv = self.db.inventory.find_one({"sku": test_sku, "location_id": self.source_loc})
        self.assertEqual(validate_inventory_invariants(final_inv), [])
        self.assertGreaterEqual(final_inv["quantity_on_hand"], final_inv["reserved_quantity"])
        self.assertGreaterEqual(final_inv["reserved_quantity"], 0)


if __name__ == "__main__":
    unittest.main()
