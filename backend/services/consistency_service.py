"""Inventory & lifecycle consistency audit service (E3)."""

import datetime
from collections import defaultdict


def validate_inventory_invariants(inv_doc):
    """
    E3 - Validate the core stock invariant:
    quantity_on_hand >= reserved_quantity >= 0.
    Returns a list of violation messages, or empty list if valid.
    """
    violations = []
    if not inv_doc:
        return ["Inventory record is missing"]

    qoh = inv_doc.get("quantity_on_hand", 0)
    reserved = inv_doc.get("reserved_quantity", 0)

    if not isinstance(qoh, (int, float)) or qoh < 0:
        violations.append(f"Negative stock on hand: quantity_on_hand={qoh} < 0")
    if not isinstance(reserved, (int, float)) or reserved < 0:
        violations.append(f"Negative reserved stock: reserved_quantity={reserved} < 0")
    if isinstance(qoh, (int, float)) and isinstance(reserved, (int, float)) and qoh < reserved:
        violations.append(
            f"Over-reserved stock: quantity_on_hand={qoh} < reserved_quantity={reserved} (available={qoh - reserved} < 0)"
        )

    return violations


def run_consistency_audit(db, category_filter=None, limit=500):
    """
    E3 - Core Consistency Audit Engine.
    Executes a comprehensive non-destructive audit across:
      1. Inventory Invariants (quantity_on_hand >= reserved_quantity >= 0)
      2. Reservation vs Inventory Drift (inventory.reserved_quantity == sum(active reservations))
      3. Orphaned Records (reservations/transfers missing parent request or catalog references)
      4. Duplicate Lifecycle Records (multiple active reservations or transfers per request)
      5. Quantity Mismatches (request vs reservation vs transfer quantities)
      6. Lifecycle Status Anomalies (state machine transition inconsistencies)
      7. Referential Integrity (SKUs and facilities missing in catalog/locations)

    Returns structured report without modifying any database records.
    """
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # In-memory bulk lookups for high performance (<1s)
    products = {p["sku"]: p for p in db.products.find({}, {"sku": 1, "name": 1, "_id": 0})}
    locations = {l["location_id"]: l for l in db.locations.find({}, {"location_id": 1, "name": 1, "type": 1, "_id": 0})}
    requests = {r["request_id"]: r for r in db.stock_requests.find({}, {"_id": 0})}
    reservations = list(db.reservations.find({}, {"_id": 0}))
    transfers = list(db.transfers.find({}, {"_id": 0}))
    inventory = list(db.inventory.find({}, {"_id": 0}))

    violations = []

    # 1. Map active reservations by request_id and (sku, warehouse_id)
    active_res_by_sku_loc = defaultdict(int)
    res_by_req = defaultdict(list)
    for r in reservations:
        req_id = r.get("request_id")
        if req_id:
            res_by_req[req_id].append(r)
        if r.get("status") == "Active":
            sku = r.get("sku")
            wh = r.get("warehouse_id")
            if sku and wh:
                active_res_by_sku_loc[(sku, wh)] += int(r.get("reserved_quantity", 0))

    # Map transfers by request_id
    trf_by_req = defaultdict(list)
    for t in transfers:
        req_id = t.get("request_id")
        if req_id:
            trf_by_req[req_id].append(t)

    # 2. Check Inventory Invariants & Reservation Drift
    critical_invariant_count = 0
    reservation_drift_count = 0
    ref_integrity_count = 0

    for inv in inventory:
        sku = inv.get("sku")
        loc_id = inv.get("location_id")
        qoh = int(inv.get("quantity_on_hand", 0))
        curr_res = int(inv.get("reserved_quantity", 0))

        # Invariant check: QOH >= Reserved >= 0
        inv_errors = validate_inventory_invariants(inv)
        if inv_errors:
            critical_invariant_count += len(inv_errors)
            for err in inv_errors:
                violations.append({
                    "id": f"VIOL-INV-{sku}-{loc_id}",
                    "category": "INVENTORY_INVARIANT",
                    "severity": "CRITICAL",
                    "entity_type": "inventory",
                    "entity_id": f"{sku}@{loc_id}",
                    "sku": sku,
                    "location_id": loc_id,
                    "description": f"Stock invariant breached for SKU '{sku}' at '{loc_id}': {err}",
                    "details": {"quantity_on_hand": qoh, "reserved_quantity": curr_res},
                    "repairable": False,
                    "repair_action": None
                })

        # Referential integrity check
        if sku not in products:
            ref_integrity_count += 1
            violations.append({
                "id": f"VIOL-REF-SKU-{sku}-{loc_id}",
                "category": "REFERENTIAL_INTEGRITY",
                "severity": "HIGH",
                "entity_type": "inventory",
                "entity_id": f"{sku}@{loc_id}",
                "sku": sku,
                "location_id": loc_id,
                "description": f"Inventory references SKU '{sku}' which is absent in catalog.",
                "repairable": False,
                "repair_action": None
            })
        if loc_id not in locations:
            ref_integrity_count += 1
            violations.append({
                "id": f"VIOL-REF-LOC-{sku}-{loc_id}",
                "category": "REFERENTIAL_INTEGRITY",
                "severity": "HIGH",
                "entity_type": "inventory",
                "entity_id": f"{sku}@{loc_id}",
                "sku": sku,
                "location_id": loc_id,
                "description": f"Inventory references location '{loc_id}' which is absent in locations table.",
                "repairable": False,
                "repair_action": None
            })

        # Reservation drift check: reserved_quantity == active reservations sum
        active_sum = active_res_by_sku_loc.get((sku, loc_id), 0)
        if curr_res != active_sum:
            reservation_drift_count += 1
            drift_diff = curr_res - active_sum
            violations.append({
                "id": f"VIOL-DRIFT-{sku}-{loc_id}",
                "category": "RESERVATION_DRIFT",
                "severity": "MEDIUM",
                "entity_type": "inventory",
                "entity_id": f"{sku}@{loc_id}",
                "sku": sku,
                "location_id": loc_id,
                "description": f"Reserved stock on inventory record ({curr_res}) drifts from active reservations sum ({active_sum}) by {drift_diff:+d} units.",
                "details": {
                    "inventory_reserved_quantity": curr_res,
                    "active_reservations_sum": active_sum,
                    "drift_delta": drift_diff,
                    "quantity_on_hand": qoh
                },
                "repairable": True,
                "repair_action": "reconcile_reserved_stock"
            })

    # 3. Check Orphaned Records
    orphaned_count = 0
    for r in reservations:
        res_id = r.get("reservation_id")
        req_id = r.get("request_id")
        if req_id not in requests:
            orphaned_count += 1
            violations.append({
                "id": f"VIOL-ORPH-RES-{res_id}",
                "category": "ORPHANED_RECORD",
                "severity": "HIGH",
                "entity_type": "reservation",
                "entity_id": res_id,
                "sku": r.get("sku"),
                "location_id": r.get("warehouse_id"),
                "description": f"Reservation '{res_id}' references non-existent stock request '{req_id}'.",
                "repairable": False,
                "repair_action": None
            })

    for t in transfers:
        trf_id = t.get("transfer_id")
        req_id = t.get("request_id")
        if req_id not in requests:
            orphaned_count += 1
            violations.append({
                "id": f"VIOL-ORPH-TRF-{trf_id}",
                "category": "ORPHANED_RECORD",
                "severity": "HIGH",
                "entity_type": "transfer",
                "entity_id": trf_id,
                "sku": t.get("sku"),
                "location_id": t.get("from_location_id"),
                "description": f"Transfer '{trf_id}' references non-existent stock request '{req_id}'.",
                "repairable": False,
                "repair_action": None
            })

    # 4. Check Duplicate Lifecycle Records
    duplicate_count = 0
    for req_id, rlist in res_by_req.items():
        active_list = [r for r in rlist if r.get("status") == "Active"]
        if len(active_list) > 1:
            duplicate_count += 1
            violations.append({
                "id": f"VIOL-DUP-RES-{req_id}",
                "category": "DUPLICATE_LIFECYCLE",
                "severity": "CRITICAL",
                "entity_type": "stock_request",
                "entity_id": req_id,
                "description": f"Request '{req_id}' has {len(active_list)} duplicate active reservations: {[r.get('reservation_id') for r in active_list]}.",
                "repairable": False,
                "repair_action": None
            })

    for req_id, tlist in trf_by_req.items():
        if len(tlist) > 1:
            duplicate_count += 1
            violations.append({
                "id": f"VIOL-DUP-TRF-{req_id}",
                "category": "DUPLICATE_LIFECYCLE",
                "severity": "CRITICAL",
                "entity_type": "stock_request",
                "entity_id": req_id,
                "description": f"Request '{req_id}' has {len(tlist)} duplicate transfer manifests: {[t.get('transfer_id') for t in tlist]}.",
                "repairable": False,
                "repair_action": None
            })

    # 5. Check Quantity Mismatches
    qty_mismatch_count = 0
    for req_id, req in requests.items():
        req_qty = int(req.get("requested_quantity", 0))
        for r in res_by_req.get(req_id, []):
            res_qty = int(r.get("reserved_quantity", 0))
            if res_qty != req_qty:
                qty_mismatch_count += 1
                violations.append({
                    "id": f"VIOL-QTY-RES-{r.get('reservation_id')}",
                    "category": "QUANTITY_MISMATCH",
                    "severity": "HIGH",
                    "entity_type": "reservation",
                    "entity_id": r.get("reservation_id"),
                    "description": f"Reservation '{r.get('reservation_id')}' quantity ({res_qty}) does not match request '{req_id}' quantity ({req_qty}).",
                    "repairable": False,
                    "repair_action": None
                })
        for t in trf_by_req.get(req_id, []):
            trf_qty = int(t.get("quantity", 0))
            if trf_qty != req_qty:
                qty_mismatch_count += 1
                violations.append({
                    "id": f"VIOL-QTY-TRF-{t.get('transfer_id')}",
                    "category": "QUANTITY_MISMATCH",
                    "severity": "HIGH",
                    "entity_type": "transfer",
                    "entity_id": t.get("transfer_id"),
                    "description": f"Transfer '{t.get('transfer_id')}' quantity ({trf_qty}) does not match request '{req_id}' quantity ({req_qty}).",
                    "repairable": False,
                    "repair_action": None
                })

    # 6. Check Lifecycle Status Anomalies
    lifecycle_anomaly_count = 0
    for req_id, req in requests.items():
        st = req.get("status")
        rlist = res_by_req.get(req_id, [])
        tlist = trf_by_req.get(req_id, [])
        active_res = [r for r in rlist if r.get("status") == "Active"]

        if st == "Pending":
            if active_res:
                lifecycle_anomaly_count += 1
                violations.append({
                    "id": f"VIOL-LIFECYCLE-PEND-RES-{req_id}",
                    "category": "LIFECYCLE_ANOMALY",
                    "severity": "HIGH",
                    "entity_type": "stock_request",
                    "entity_id": req_id,
                    "description": f"Request '{req_id}' is Pending but has active reservation '{active_res[0].get('reservation_id')}'.",
                    "repairable": False,
                    "repair_action": None
                })
            if tlist:
                lifecycle_anomaly_count += 1
                violations.append({
                    "id": f"VIOL-LIFECYCLE-PEND-TRF-{req_id}",
                    "category": "LIFECYCLE_ANOMALY",
                    "severity": "HIGH",
                    "entity_type": "stock_request",
                    "entity_id": req_id,
                    "description": f"Request '{req_id}' is Pending but has transfer manifest '{tlist[0].get('transfer_id')}'.",
                    "repairable": False,
                    "repair_action": None
                })
        elif st == "Approved":
            if not active_res and not tlist:
                lifecycle_anomaly_count += 1
                violations.append({
                    "id": f"VIOL-LIFECYCLE-APP-NORES-{req_id}",
                    "category": "LIFECYCLE_ANOMALY",
                    "severity": "HIGH",
                    "entity_type": "stock_request",
                    "entity_id": req_id,
                    "description": f"Request '{req_id}' is marked Approved but lacks an active reservation document.",
                    "details": {"status": st, "reservations": len(rlist), "transfers": len(tlist)},
                    "repairable": False,
                    "repair_action": None
                })
        elif st in ["Dispatched", "In Transit"]:
            if not tlist:
                lifecycle_anomaly_count += 1
                violations.append({
                    "id": f"VIOL-LIFECYCLE-DISP-NOTRF-{req_id}",
                    "category": "LIFECYCLE_ANOMALY",
                    "severity": "HIGH",
                    "entity_type": "stock_request",
                    "entity_id": req_id,
                    "description": f"Request '{req_id}' is marked Dispatched/In Transit but has no transfer manifest.",
                    "repairable": False,
                    "repair_action": None
                })
        elif st == "Received":
            if not tlist or not any(t.get("status") == "Received" for t in tlist):
                lifecycle_anomaly_count += 1
                violations.append({
                    "id": f"VIOL-LIFECYCLE-REC-NOTRF-{req_id}",
                    "category": "LIFECYCLE_ANOMALY",
                    "severity": "HIGH",
                    "entity_type": "stock_request",
                    "entity_id": req_id,
                    "description": f"Request '{req_id}' is marked Received but has no corresponding Received transfer manifest.",
                    "repairable": False,
                    "repair_action": None
                })
        elif st == "Rejected":
            if active_res:
                lifecycle_anomaly_count += 1
                violations.append({
                    "id": f"VIOL-LIFECYCLE-REJ-ACTIVE-RES-{req_id}",
                    "category": "LIFECYCLE_ANOMALY",
                    "severity": "HIGH",
                    "entity_type": "stock_request",
                    "entity_id": req_id,
                    "description": f"Request '{req_id}' is Rejected but still retains an active reservation '{active_res[0].get('reservation_id')}'.",
                    "repairable": True,
                    "repair_action": "release_stale_reservation"
                })

    for t in transfers:
        trf_id = t.get("transfer_id")
        req_id = t.get("request_id")
        req = requests.get(req_id)
        if req and t.get("status") == "Received" and req.get("status") not in ["Received", "Completed"]:
            lifecycle_anomaly_count += 1
            violations.append({
                "id": f"VIOL-LIFECYCLE-TRF-REC-REQ-NOT-{trf_id}",
                "category": "LIFECYCLE_ANOMALY",
                "severity": "MEDIUM",
                "entity_type": "stock_request",
                "entity_id": req_id,
                "description": f"Transfer '{trf_id}' is Received, but linked request '{req_id}' is '{req.get('status')}'.",
                "repairable": True,
                "repair_action": "sync_request_received"
            })

    total_violations = len(violations)
    repairable_count = sum(1 for v in violations if v.get("repairable"))
    unrepairable_count = total_violations - repairable_count

    # Optional category filter
    filtered_violations = violations
    if category_filter and category_filter != "all":
        cat_upper = category_filter.upper().strip()
        filtered_violations = [v for v in violations if v["category"] == cat_upper]

    limited_violations = filtered_violations[:limit]

    return {
        "status": "healthy" if total_violations == 0 else "violations_detected",
        "timestamp": now_iso,
        "summary": {
            "total_inventory_audited": len(inventory),
            "total_requests_audited": len(requests),
            "total_reservations_audited": len(reservations),
            "total_transfers_audited": len(transfers),
            "total_violations": total_violations,
            "critical_invariant_violations": critical_invariant_count,
            "reservation_drift_count": reservation_drift_count,
            "lifecycle_anomalies": lifecycle_anomaly_count,
            "orphaned_records": orphaned_count,
            "duplicate_lifecycle_records": duplicate_count,
            "quantity_mismatches": qty_mismatch_count,
            "referential_integrity_violations": ref_integrity_count,
            "repairable_violations_count": repairable_count,
            "unrepairable_violations_count": unrepairable_count,
            "is_invariant_clean": critical_invariant_count == 0,
            "is_consistent": total_violations == 0
        },
        "violations_returned": len(limited_violations),
        "violations": limited_violations
    }
