# Didoxx Inventory (AtelierIMS) — End-to-End Business Workflows & Verification

**Application:** Online Fashion Inventory & Warehouse Management System  
**System Identifier:** Didoxx Inventory (AtelierIMS, Team 9)  
**Date:** November 23, 2026  

---

## Complete Module-by-Module Technical Tracing (18 Modules)

---

### Module 1: Operations Dashboard & Metrics Control Center
- **Purpose:** Central operational overview providing live KPIs, volumetric capacity gauges, velocity movement trends, and low-stock radar.
- **User Roles:** Accessible to all authenticated users (`Admin`, `Warehouse Manager`, `Store Manager`, `Store Staff`).
- **Frontend Page & Components:** `src/components/views/DashboardView.tsx`, `src/components/mac/MetricCard.tsx`, `src/components/mac/InventoryCharts.tsx`.
- **Backend API Endpoints:** `GET /api/dashboard/summary` (supports `?location_id=all|WH01|ST01`).
- **Database Collections:** Aggregates data dynamically across `inventory`, `products`, `stock_requests`, `transfers`, `locations`, `transactions`, and `low_stock`.
- **Business Rules:**
  - Scoping: Selecting a specific facility in `MacWindowHeader.tsx` re-queries the backend and recalculates KPIs strictly for that facility.
  - KPI Computations: Total SKUs on-hand, Total Physical Stock Units, Low Stock Alert Count, Pending Reorder Requests, Active In-Transit Transfers, and Gross Retail Inventory Valuation ($\sum (\text{QOH} \times \text{retail price})$).
- **Workflow:**
  1. Component mounts -> calls `api.getDashboardSummary(selectedLocationId)`.
  2. Flask calculates real-time MongoDB aggregations and returns structured JSON.
  3. `InventoryContext` stores `dashboardData` and updates UI.
- **Implementation Status:** Implemented and Verified (`PASS`).

---

### Module 2: User Account Management & RBAC Administration
- **Purpose:** Full lifecycle administration of employee user accounts, role permissions, and facility restrictions.
- **User Roles:** Restricted strictly to **Platform Administrators** (`Admin`).
- **Frontend Page & Components:** `src/components/views/UsersView.tsx`, `src/components/modals/AuthModal.tsx`.
- **Backend API Endpoints:**
  - `GET /api/auth/users`: List users.
  - `POST /api/auth/users`: Register user.
  - `PATCH /api/auth/users/<user_id>/status`: Set Active, Inactive, or Suspended.
  - `POST /api/auth/users/<user_id>/reset-password`: Reset password.
- **Database Collections:** `users`.
- **Business Rules:**
  - Mandatory fields: Username (>= 3 chars), Password (>= 8 chars), Role (`Admin`, `Warehouse Manager`, `Store Manager`, `Store Staff`), Facility ID (`all`, `WH01`, `ST01`, `ST02`, `ST03`).
  - Self-deactivation prevention: An Admin cannot deactivate or suspend their own account.
  - Suspended accounts are immediately rejected with `403 Forbidden` on subsequent API requests.
- **Implementation Status:** Implemented and Verified (`PASS`).
- **Related Tests:** `backend/tests/test_auth_foundation.py` (12 tests passed).

---

### Module 3: Product Catalog & SKU Management
- **Purpose:** Register and browse master garment SKU variants, colorways, sizes, style codes, wholesale costs, and retail prices.
- **User Roles:** Viewing is public/all roles; Registration is restricted to `Admin` and `Warehouse Manager`.
- **Frontend Page & Components:** `src/components/views/ProductsView.tsx`, `src/components/modals/AddProductModal.tsx`.
- **Backend API Endpoints:**
  - `GET /api/products`: Filterable by category and search.
  - `POST /api/products`: Register new SKU variant with initial facility allocations.
- **Database Collections:** `products`, `inventory`, `transactions`.
- **Business Rules:**
  - Uniqueness: SKU and Variant ID must be unique across the entire catalog.
  - Initial Stock Allocations: Creating a product with initial inventory creates records in `inventory` and generates `RECEIPT` transactions in `transactions`.
- **Implementation Status:** Implemented and Verified (`PASS`).
- **Related Tests:** `backend/tests/test_core_compliance.py` (8 tests passed).

---

### Module 4: Multi-Facility Inventory Matrix
- **Purpose:** Unified cross-facility grid displaying on-hand stock for all SKUs across Central Distribution Center and Retail Boutiques.
- **User Roles:** Accessible to all authenticated users.
- **Frontend Page & Components:** `src/components/views/InventoryView.tsx`.
- **Backend API Endpoints:** `GET /api/inventory/matrix`, `GET /api/inventory`.
- **Database Collections:** `inventory`, `products`, `locations`.
- **Business Rules:**
  - Pivot table mapping: SKUs along rows, Facilities along columns.
  - Displays instantaneous stock counts and quick action buttons (`+1` / `-1`).
  - Supports instant client-side CSV matrix download.
- **Implementation Status:** Implemented and Verified (`PASS`).

---

### Module 5: Direct Stock Adjustment & Write-Offs
- **Purpose:** Real-time stock corrections for cycle counts, damaged items, write-offs, or unexpected receipts.
- **User Roles:** `Admin` (any facility), `Warehouse Manager` (assigned facility), `Store Manager` (assigned store).
- **Frontend Page & Components:** `src/components/modals/AdjustStockModal.tsx`, quick buttons in `InventoryView.tsx`.
- **Backend API Endpoints:** `POST /api/inventory/adjust`.
- **Database Collections:** `inventory`, `transactions`, `low_stock`.
- **Mathematical Invariant & Calculation:**
  $$\text{New QOH} = \text{Current QOH} + \Delta$$
  $$\text{Precondition: } \text{Current QOH} + \Delta \ge 0$$
  - If $\Delta < 0$, the server enforces:
    ```python
    res = db.inventory.update_one(
        {"sku": sku, "location_id": loc_id, "quantity_on_hand": {"$gte": abs(delta)}},
        {"$inc": {"quantity_on_hand": delta}, "$set": {"last_updated": now_iso}}
    )
    if res.matched_count == 0:
        return jsonify({"error": "Results in negative inventory"}), 400
    ```
  - An immutable transaction record (`ADJUSTMENT`) is appended to `db.transactions`.
  - `db.low_stock` is updated synchronously: upserted if $\text{QOH} \le \text{reorder\_level}$, deleted if $\text{QOH} > \text{reorder\_level}$.
- **Implementation Status:** Implemented and Verified (`PASS`).
- **Related Tests:** `backend/tests/test_inventory_engine.py` (8 tests), `backend/tests/test_stock_engine.py` (8 tests).

---

### Module 6: Low Stock Safety Radar
- **Purpose:** Continuous surveillance of inventory items falling below safety threshold.
- **User Roles:** All roles can view; Managers can trigger replenishment requests directly from radar pills.
- **Frontend Page & Components:** `DashboardView.tsx` (Safety Radar Card), `InventoryView.tsx` (low stock filter).
- **Backend API Endpoints:** `GET /api/low-stock` (`?location_id=...`).
- **Database Collections:** `low_stock`, `inventory`, `products`.
- **Business Rules:**
  - Item qualifies as low stock when $\text{QOH} \le \text{reorder\_level}$.
  - One-click action opens `NewRequestModal.tsx` prefilled with SKU, location, and recommended replenishment quantity.
- **Implementation Status:** Implemented and Verified (`PASS`).

---

### Module 7 & 8: Store Replenishment Requests & Stock Reservations
- **Purpose:** Structured reorder requests from boutique stores to the Central Distribution Center (CDC) and atomic warehouse stock reservation.
- **User Roles:**
  - Create: `Store Manager` (for their store), `Admin`.
  - Approve / Reject: `Warehouse Manager` (for their warehouse), `Admin`.
- **Frontend Page & Components:** `src/components/views/StockRequestsView.tsx`, `src/components/modals/NewRequestModal.tsx`.
- **Backend API Endpoints:**
  - `GET /api/stock-requests`
  - `POST /api/stock-requests`: Creates request (`status = "PENDING"`).
  - `POST /api/stock-requests/<id>/approve`: Transitions to `"APPROVED"`, creates reservation in `db.reservations`, and increments `reserved_quantity` in `db.inventory`.
  - `POST /api/stock-requests/<id>/reject`: Transitions to `"REJECTED"`, records mandatory rejection reason.
- **Stock Math & Invariants:**
  - Before approving request for quantity $Q$:
    $$\text{Available Warehouse Stock} = \text{QOH} - \text{Reserved Quantity}$$
    $$\text{Precondition: } \text{Available Warehouse Stock} \ge Q$$
  - On approval, atomic update:
    ```python
    db.inventory.update_one(
        {"sku": sku, "location_id": wh_id},
        {"$inc": {"reserved_quantity": Q}}
    )
    ```
  - Physical QOH remains untouched at approval time.
- **Implementation Status:** Implemented and Verified (`PASS`).
- **Related Tests:** `backend/tests/test_stock_engine.py` (8 tests passed).

---

### Module 9 & 10: Warehouse Transfers, Dispatch & Receipt
- **Purpose:** Inter-facility freight movements between Central Distribution Center and Retail Stores.
- **User Roles:**
  - Dispatch: `Warehouse Manager` (source warehouse), `Admin`.
  - Receive: `Store Manager` (destination store), `Admin`.
- **Frontend Page & Components:** `src/components/views/TransfersView.tsx`, `src/components/views/StockRequestsView.tsx`.
- **Backend API Endpoints:**
  - `POST /api/stock-requests/<id>/dispatch`: Dispatches approved request, creates freight transfer record, deducts warehouse stock and releases reservation.
  - `GET /api/transfers`: Lists transfer manifests.
  - `POST /api/transfers/<id>/receive`: Confirms arrival at destination store, increments store inventory, completes request.
- **Complete End-to-End Workflow & Calculations:**
  1. **Dispatch Stage:**
     - Warehouse Manager specifies carrier name and tracking number.
     - Server atomically deducts warehouse physical stock and clears reservation:
       ```python
       db.inventory.update_one(
           {"sku": sku, "location_id": source_wh, "reserved_quantity": {"$gte": Q}},
           {"$inc": {"quantity_on_hand": -Q, "reserved_quantity": -Q}}
       )
       ```
     - Creates transfer record in `db.transfers` (`status = "DISPATCHED"`).
     - Inserts transaction: `TRANSFER_OUT` (-Q units at source warehouse).
  2. **Receipt Stage:**
     - Store Manager clicks "Confirm Receipt" in `TransfersView.tsx`.
     - Server atomically increments destination store stock:
       ```python
       db.inventory.update_one(
           {"sku": sku, "location_id": dest_store},
           {"$inc": {"quantity_on_hand": Q}},
           upsert=True
       )
       ```
     - Transfer transitions to `"RECEIVED"`.
     - Linked stock request transitions to `"RECEIVED"`.
     - Inserts transaction: `TRANSFER_IN` (+Q units at destination store).
- **Implementation Status:** Implemented and Verified (`PASS`).
- **Related Tests:** `backend/tests/test_stock_engine.py`, `backend/tests/test_stage3_e2e_workflow.py`.

---

### Module 11: Transaction History & Audit Ledger
- **Purpose:** Immutable audit trail recording every inventory movement across all facilities.
- **User Roles:** All authenticated users can view; CSV export available.
- **Frontend Page & Components:** `src/components/views/TransactionHistoryView.tsx`.
- **Backend API Endpoints:** `GET /api/transactions` (`?type=...&location_id=...&search=...`).
- **Database Collections:** `transactions`.
- **Business Rules:**
  - Transactions are strictly **INSERT-ONLY**. No route allows updating or deleting transaction records.
  - Generates sequential IDs (`TXN0001`, `TXN0002`...).
- **Implementation Status:** Implemented and Verified (`PASS`).

---

### Module 12: Supplier Directory & GST Management
- **Purpose:** Maintain verified fashion apparel vendors, contact persons, phone/email, and GSTIN numbers.
- **User Roles:** `Admin`, `Warehouse Manager`.
- **Frontend Page & Components:** `src/components/views/SuppliersView.tsx`.
- **Backend API Endpoints:**
  - `GET /api/suppliers`
  - `POST /api/suppliers`
  - `PATCH /api/suppliers/<id>`
  - `PATCH /api/suppliers/<id>/status`
- **Database Collections:** `suppliers`.
- **Validations:**
  - Indian GST format: `^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$`
  - Unique supplier name and GST number.
- **Implementation Status:** Implemented and Verified (`PASS`).
- **Related Tests:** `backend/tests/test_supplier_module.py` (16 tests passed).

---

### Module 13: Purchase Orders (PO) Procurement
- **Purpose:** Commercial orders placed with suppliers for bulk inventory replenishments.
- **User Roles:** `Admin`, `Warehouse Manager`.
- **Frontend Page & Components:** `src/components/views/PurchaseOrdersView.tsx`.
- **Backend API Endpoints:**
  - `GET /api/purchase-orders`
  - `POST /api/purchase-orders` (Draft)
  - `PATCH /api/purchase-orders/<id>`
  - `POST /api/purchase-orders/<id>/submit` (`Pending Approval`)
  - `POST /api/purchase-orders/<id>/approve` (`Approved`)
  - `POST /api/purchase-orders/<id>/reject` (`Rejected`)
  - `POST /api/purchase-orders/<id>/cancel` (`Cancelled`)
- **Business Rules:**
  - Server recalculates line totals, subtotal, 18% GST tax, and total amount.
  - Zero inventory impact during PO lifecycle (stock is only modified when goods physically arrive at Goods Receipt).
- **Implementation Status:** Implemented and Verified (`PASS`).
- **Related Tests:** `backend/tests/test_purchase_orders.py` (16 tests passed).

---

### Module 14: Goods Receipts (GRN) & Inward Stock
- **Purpose:** Inward delivery verification against approved purchase orders at Central Warehouse.
- **User Roles:** `Admin`, `Warehouse Manager` (scoped to warehouse).
- **Frontend Page & Components:** `src/components/views/GoodsReceiptsView.tsx`, "Receive Goods" button in `PurchaseOrdersView.tsx`.
- **Backend API Endpoints:**
  - `GET /api/goods-receipts/eligible-pos`
  - `GET /api/goods-receipts`
  - `POST /api/goods-receipts`
- **Workflow & Inventory Invariants:**
  1. Warehouse manager selects approved PO.
  2. Input received quantities per SKU. Server enforces:
     $$\text{Received Qty} \le \text{Ordered Qty} - \text{Previously Received Qty}$$
  3. On confirmation:
     - Destination warehouse `quantity_on_hand` is incremented by received quantity.
     - `reserved_quantity` is untouched.
     - `INBOUND_RECEIPT` transaction appended to ledger.
     - PO line items update `received_quantity`.
     - PO status updates to `Partially Received` or `Received`.
- **Implementation Status:** Implemented and Verified (`PASS`).
- **Related Tests:** `backend/tests/test_goods_receipts.py` (20 tests passed), `backend/tests/test_po_to_gr_integration.py` (4 tests passed).

---

### Module 15: Supplier Returns & Credit Integration
- **Purpose:** Returning damaged, defective, or overstocked garments to vendors and generating financial credit notes.
- **User Roles:** `Admin`, `Warehouse Manager`.
- **Frontend Page & Components:** `src/components/views/SupplierReturnsView.tsx`.
- **Backend API Endpoints:**
  - `GET /api/supplier-returns`
  - `POST /api/supplier-returns`
  - `POST /api/supplier-returns/<id>/submit`
  - `POST /api/supplier-returns/<id>/approve`
  - `POST /api/supplier-returns/<id>/dispatch`
  - `GET /api/supplier-credits`
- **Inventory & Accounting Rules:**
  - Physical stock is **only deducted upon Dispatch**:
    ```python
    db.inventory.update_one(
        {"sku": sku, "location_id": wh_id, "quantity_on_hand": {"$gte": ret_qty}},
        {"$inc": {"quantity_on_hand": -ret_qty}}
    )
    ```
  - Appends `SUPPLIER_RETURN` transaction.
  - Automatically creates a Credit Note in `db.supplier_credits`.
  - If a linked invoice exists, marks credit as `Applied` and reduces invoice balance; otherwise marks credit as `Unallocated` for future invoices.
- **Implementation Status:** Implemented and Verified (`PASS`).
- **Related Tests:** `backend/tests/test_supplier_returns.py` (50 tests), `backend/tests/test_supplier_return_credit_integration.py` (6 tests).

---

### Module 16: Supplier Invoices & Accounts Payable
- **Purpose:** Vendor invoice matching, credit note absorption, and payment tracking.
- **User Roles:** `Admin`, `Warehouse Manager`.
- **Frontend Page & Components:** `src/components/views/SupplierInvoicesView.tsx`.
- **Backend API Endpoints:** `GET /api/supplier-invoices`, `POST /api/supplier-invoices`.
- **Accounting Math:**
  $$\text{Outstanding Amount} = \max(0.0, \text{round}(\text{Total Amount} - \text{Paid Amount} - \text{Credit Amount}, 2))$$
  - Automatic absorption: On invoice creation, unallocated supplier credits are automatically absorbed up to the invoice total.
  - Payment status transitions: `Pending` -> `Partially Paid` -> `Paid` (or `Overdue` if current date > due date).
- **Implementation Status:** Implemented and Verified (`PASS`).
- **Related Tests:** `backend/tests/test_supplier_invoices.py` (15 tests passed).

---

### Module 17: Supplier Payments & Cash Disbursements
- **Purpose:** Recording vendor disbursements against outstanding invoices.
- **User Roles:** `Admin`, `Warehouse Manager`.
- **Frontend Page & Components:** `src/components/views/SupplierPaymentsView.tsx`.
- **Backend API Endpoints:** `GET /api/supplier-payments`, `POST /api/supplier-payments`.
- **Business Rules:**
  - Payment amount cannot exceed current `outstanding_amount`.
  - Atomically increments invoice `paid_amount` and recalculates status.
- **Implementation Status:** Implemented and Verified (`PASS`).
- **Related Tests:** `backend/tests/test_supplier_payments.py` (16 tests passed).

---

### Module 18: Consistency Audit Engine & Automated Repair
- **Purpose:** Real-time data integrity auditor detecting and automatically fixing drift, negative quantities, orphan reservations, or low stock desynchronizations.
- **User Roles:** Audit execution: `Admin`, `Warehouse Manager`, `Store Manager`. Repair: `Admin`, `Warehouse Manager`.
- **Frontend Page & Components:** `src/components/modals/ConsistencyAuditModal.tsx`.
- **Backend API Endpoints:** `GET, POST /api/consistency/audit`, `POST /api/consistency/repair`.
- **Audited Invariants:**
  1. Negative stock checks ($\text{QOH} < 0$).
  2. Over-reserved inventory ($\text{Reserved} > \text{QOH}$).
  3. Orphan reservations (Reservation exists with no corresponding stock request).
  4. Pending request stock desynchronization.
  5. Low stock radar cache integrity.
- **Implementation Status:** Implemented and Verified (`PASS`).
- **Related Tests:** `backend/tests/test_consistency_engine.py` (9 tests passed).
