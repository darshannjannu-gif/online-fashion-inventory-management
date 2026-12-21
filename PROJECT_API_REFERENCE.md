# Didoxx Inventory (AtelierIMS) — Complete API Reference Manual

**Application Name:** Didoxx Inventory (Codebase identifier: `AtelierIMS`, Team 9)  
**Base URL:** `http://127.0.0.1:5000` (Dev proxy: `/api`)  
**Specification Date:** November 23, 2026  
**Total Endpoints Discovered & Documented:** 74  

All endpoints communicate via JSON (`Content-Type: application/json`, `Accept: application/json`). Authenticated endpoints strictly require a Bearer token in the request header:
```http
Authorization: Bearer <JWT_ACCESS_TOKEN>
```

---

## 1. Master API Endpoint Index (All 74 Endpoints)

| # | HTTP Method | API Endpoint | Purpose | Request Data / Query Params | Response Summary | Authentication | Roles Allowed |
|:---:|:---:|:---|:---|:---|:---|:---:|:---:|
| 1 | `GET` | `/` | API Root / Welcome | None | `{message, version, docs}` | Public | Anyone |
| 2 | `GET` | `/api/health` | Service & Database Health | None | `{status, service, database}` | Public | Anyone |
| 3 | `POST` | `/api/auth/login` | User Login & JWT Issuance | `{username, password}` | `{token, user}` | Public | Anyone |
| 4 | `GET` | `/api/auth/me` | Current Profile Verification | None | `{user: AuthUser}` | Bearer JWT | All Authenticated |
| 5 | `GET` | `/api/auth/users` | List All User Accounts | None | `{users: AuthUser[]}` | Bearer JWT | Admin |
| 6 | `POST` | `/api/auth/users` | Create New User Account | `{username, password, role, facility_id, ...}` | `{user: AuthUser}` | Bearer JWT | Admin |
| 7 | `PATCH` | `/api/auth/users/<user_id>/status` | Update User Account Status | `{status: 'Active'\|'Inactive'\|'Suspended'}` | `{user: AuthUser}` | Bearer JWT | Admin |
| 8 | `POST` | `/api/auth/provision-admin` | Initial Admin Provisioning | None / `{username, password, ...}` | `{user, temporary_password}` | Public (Guarded) | First Admin Only |
| 9 | `POST` | `/api/auth/change-password` | Self-Service Password Change | `{current_password, new_password}` | `{message, user}` | Bearer JWT | All Authenticated |
| 10 | `POST` | `/api/auth/users/<user_id>/reset-password` | Admin Reset User Password | Optional: `{new_password}` | `{message, user, temporary_password}` | Bearer JWT | Admin |
| 11 | `GET` | `/api/suppliers` | List Suppliers | `?status=Active&search=...` | `{suppliers: Supplier[]}` | Bearer JWT | Admin, Warehouse Mgr |
| 12 | `GET` | `/api/suppliers/<supplier_id>` | Single Supplier Detail | None | `{supplier: Supplier}` | Bearer JWT | Admin, Warehouse Mgr |
| 13 | `POST` | `/api/suppliers` | Register New Supplier | `{supplier_name, gst_number, contact_person, ...}` | `{supplier: Supplier}` | Bearer JWT | Admin, Warehouse Mgr |
| 14 | `PATCH` | `/api/suppliers/<supplier_id>` | Update Supplier Details | `{contact_person, email, phone, ...}` | `{supplier: Supplier}` | Bearer JWT | Admin, Warehouse Mgr |
| 15 | `PATCH` | `/api/suppliers/<supplier_id>/status` | Toggle Supplier Status | `{status: 'Active'\|'Inactive'}` | `{supplier: Supplier}` | Bearer JWT | Admin, Warehouse Mgr |
| 16 | `GET` | `/api/purchase-orders` | List Purchase Orders | `?status=...&supplier_id=...&destination_location_id=...` | `{purchase_orders: PurchaseOrder[]}` | Bearer JWT | Admin, Warehouse Mgr |
| 17 | `GET` | `/api/purchase-orders/<po_id>` | Single PO Detail | None | `{purchase_order: PurchaseOrder}` | Bearer JWT | Admin, Warehouse Mgr |
| 18 | `POST` | `/api/purchase-orders` | Create Purchase Order | `{supplier_id, destination_location_id, items, ...}` | `{purchase_order: PurchaseOrder}` | Bearer JWT | Admin, Warehouse Mgr |
| 19 | `PATCH` | `/api/purchase-orders/<po_id>` | Edit Draft Purchase Order | Partial PO fields | `{purchase_order: PurchaseOrder}` | Bearer JWT | Admin, Warehouse Mgr |
| 20 | `POST` | `/api/purchase-orders/<po_id>/submit` | Submit Draft PO | None | `{message, status: "Pending Approval"}` | Bearer JWT | Admin, Warehouse Mgr |
| 21 | `POST` | `/api/purchase-orders/<po_id>/approve` | Approve Purchase Order | None | `{message, status: "Approved"}` | Bearer JWT | Admin, Warehouse Mgr |
| 22 | `POST` | `/api/purchase-orders/<po_id>/reject` | Reject Purchase Order | `{rejection_reason: string}` | `{message, status: "Rejected"}` | Bearer JWT | Admin, Warehouse Mgr |
| 23 | `POST` | `/api/purchase-orders/<po_id>/cancel` | Cancel Purchase Order | Optional: `{reason: string}` | `{message, status: "Cancelled"}` | Bearer JWT | Admin, Warehouse Mgr |
| 24 | `GET` | `/api/goods-receipts/eligible-pos` | Eligible POs for Receiving | `?warehouse_id=...` | `{eligible_purchase_orders: []}` | Bearer JWT | Admin, Warehouse Mgr |
| 25 | `GET` | `/api/goods-receipts` | List Goods Receipts (GRN) | `?warehouse_id=...&purchase_order_id=...` | `{goods_receipts: GoodsReceipt[]}` | Bearer JWT | Admin, Warehouse Mgr |
| 26 | `GET` | `/api/goods-receipts/<receipt_id>` | Single Goods Receipt Detail | None | `{goods_receipt: GoodsReceipt}` | Bearer JWT | Admin, Warehouse Mgr |
| 27 | `POST` | `/api/goods-receipts` | Receive Inward Stock (GRN) | `{purchase_order_id, warehouse_id, items: [{sku, received_quantity}]}` | `{goods_receipt, message}` | Bearer JWT | Admin, Warehouse Mgr |
| 28 | `GET` | `/api/supplier-invoices/candidates`| PO Candidates for Invoicing| `?supplier_id=...&warehouse_id=...` | `{candidates: []}` | Bearer JWT | Admin, Warehouse Mgr |
| 29 | `GET` | `/api/supplier-invoices` | List Supplier Invoices | `?supplier_id=...&purchase_order_id=...&payment_status=...` | `{supplier_invoices: SupplierInvoice[]}` | Bearer JWT | Admin, Warehouse Mgr |
| 30 | `GET` | `/api/supplier-invoices/<inv_id>` | Single Invoice Detail | None | `{invoice: SupplierInvoice}` | Bearer JWT | Admin, Warehouse Mgr |
| 31 | `POST` | `/api/supplier-invoices` | Create Supplier AP Invoice | `{supplier_id, purchase_order_id, supplier_invoice_number, invoice_date, due_date, items}` | `{invoice, absorbed_credit_amount}` | Bearer JWT | Admin, Warehouse Mgr |
| 32 | `GET` | `/api/supplier-payments` | List Supplier Payments | `?invoice_id=...&supplier_id=...` | `{payments: SupplierPayment[]}` | Bearer JWT | Admin, Warehouse Mgr |
| 33 | `GET` | `/api/supplier-payments/<pay_id>` | Single Payment Detail | None | `{payment: SupplierPayment}` | Bearer JWT | Admin, Warehouse Mgr |
| 34 | `POST` | `/api/supplier-payments` | Record Payment to Supplier | `{invoice_id, amount_paid, payment_date, payment_method, ...}` | `{payment, invoice}` | Bearer JWT | Admin, Warehouse Mgr |
| 35 | `GET` | `/api/suppliers/<sup_id>/financial-summary` | Single Supplier Spend Summary | None | `{summary: SupplierFinancialSummary}` | Bearer JWT | Admin, Warehouse Mgr |
| 36 | `GET` | `/api/suppliers/<sup_id>/purchase-history` | Single Supplier Order History | None | `{purchase_history: []}` | Bearer JWT | Admin, Warehouse Mgr |
| 37 | `GET` | `/api/supplier-financial-summary`| Global Supplier AP Summary | None | `{suppliers: [], global_metrics: {}}` | Bearer JWT | Admin, Warehouse Mgr |
| 38 | `GET` | `/api/supplier-credits` | List Supplier Credit Notes | `?supplier_id=...&status=...` | `{credits: SupplierCredit[]}` | Bearer JWT | Admin, Warehouse Mgr |
| 39 | `GET` | `/api/supplier-returns` | List Supplier Returns | `?status=...&warehouse_id=...&supplier_id=...` | `{returns: SupplierReturn[]}` | Bearer JWT | Admin, Warehouse Mgr |
| 40 | `GET` | `/api/supplier-returns/history` | Return Global Audit Log | `?limit=100` | `{audit_events: []}` | Bearer JWT | Admin, Warehouse Mgr |
| 41 | `GET` | `/api/supplier-returns/summary` | Return Metrics Summary | `?warehouse_id=...&supplier_id=...` | `{summary: SupplierReturnsSummary}` | Bearer JWT | Admin, Warehouse Mgr |
| 42 | `GET` | `/api/supplier-returns/<ret_id>` | Single Return Detail | None | `{return: SupplierReturn}` | Bearer JWT | Admin, Warehouse Mgr |
| 43 | `GET` | `/api/supplier-returns/<ret_id>/audit-history` | Single Return Audit Trail | None | `{history: []}` | Bearer JWT | Admin, Warehouse Mgr |
| 44 | `GET` | `/api/supplier-returns/<ret_id>/tracking` | Return Carrier Tracking | None | `{tracking: SupplierReturnTracking}`| Bearer JWT | Admin, Warehouse Mgr |
| 45 | `POST` | `/api/supplier-returns` | Create Supplier Return | `{supplier_id, warehouse_id, purchase_order_id, reason, items}` | `{return: SupplierReturn}` | Bearer JWT | Admin, Warehouse Mgr |
| 46 | `PATCH` | `/api/supplier-returns/<ret_id>`| Edit Draft Return | Partial return fields | `{return: SupplierReturn}` | Bearer JWT | Admin, Warehouse Mgr |
| 47 | `POST` | `/api/supplier-returns/<ret_id>/submit` | Submit Draft Return | None | `{message, status: "Pending Approval"}` | Bearer JWT | Admin, Warehouse Mgr |
| 48 | `POST` | `/api/supplier-returns/<ret_id>/approve` | Approve Return | None | `{message, status: "Approved"}` | Bearer JWT | Admin, Warehouse Mgr |
| 49 | `POST` | `/api/supplier-returns/<ret_id>/reject` | Reject Return | `{rejection_reason: string}` | `{message, status: "Rejected"}` | Bearer JWT | Admin, Warehouse Mgr |
| 50 | `POST` | `/api/supplier-returns/<ret_id>/cancel` | Cancel Return | Optional: `{reason: string}` | `{message, status: "Cancelled"}` | Bearer JWT | Admin, Warehouse Mgr |
| 51 | `POST` | `/api/supplier-returns/<ret_id>/dispatch` | Dispatch Return & Deduct Stock | `{carrier_name, tracking_number}` | `{return, credit, message}` | Bearer JWT | Admin, Warehouse Mgr |
| 52 | `GET` | `/api/dashboard/summary` | Dashboard KPI Summary | `?location_id=all\|WH01\|ST01` | `{kpis, category_distribution, velocity, capacity}` | Public | Anyone |
| 53 | `GET` | `/api/locations` | List All Network Facilities | None | `{locations: Location[]}` | Public | Anyone |
| 54 | `GET` | `/api/products` | SKU Catalog Search/Filter | `?category=...&search=...&limit=350` | `{products: ProductSKU[]}` | Public | Anyone |
| 55 | `POST` | `/api/products` | Register New SKU Variant | `{sku, product_name, category, brand, size, colour, price_inr, ...}` | `{product, inventory_records}` | Bearer JWT | Admin, Warehouse Mgr |
| 56 | `GET` | `/api/inventory/matrix` | Cross-Facility Stock Matrix | `?search=...&category=...` | `{matrix: []}` | Public | Anyone |
| 57 | `GET` | `/api/inventory/excess-stock` | Excess Stock Analysis Engine | `?location_id=...&category=...` | `{items, total_excess_valuation, ...}`| Bearer JWT | All Authenticated |
| 58 | `GET` | `/api/inventory` | Inventory Detailed Items | `?sku=...&location_id=...&limit=500` | `{inventory: InventoryItem[]}` | Public | Anyone |
| 59 | `POST` | `/api/inventory/adjust` | Manual Inventory Adjustment | `{sku, location_id, delta, reason}` | `{inventory, transaction}` | Bearer JWT | Admin, WH Mgr, Store Mgr |
| 60 | `DELETE`| `/api/inventory/<sku>/<loc_id>` | Retire Zero-Stock Record | Optional: `{reason: string}` | `{message, sku, location_id}` | Bearer JWT | Admin, Warehouse Mgr |
| 61 | `GET` | `/api/stock-requests` | List Replenishment Requests | `?location_id=...&status=...` | `{stock_requests: StockRequest[]}` | Public | Anyone |
| 62 | `GET` | `/api/stock-requests/<req_id>` | Single Stock Request Detail | None | `{stock_request: StockRequest}` | Public | Anyone |
| 63 | `POST` | `/api/stock-requests` | Create Replenishment Request| `{sku, from_location_id, to_location_id, requested_quantity, priority, reason}` | `{stock_request: StockRequest}` | Bearer JWT | Store Manager, Admin |
| 64 | `POST` | `/api/stock-requests/<req_id>/approve` | Approve Request & Reserve Stock | Optional: `{notes: string}` | `{message, reservation, stock_request}` | Bearer JWT | Warehouse Manager, Admin |
| 65 | `POST` | `/api/stock-requests/<req_id>/reject` | Reject Replenishment Request | `{reason: string}` | `{message, stock_request}` | Bearer JWT | Warehouse Manager, Admin |
| 66 | `POST` | `/api/stock-requests/<req_id>/dispatch` | Dispatch Transfer Manifest | `{carrier_name, tracking_number}` | `{transfer, stock_request, message}` | Bearer JWT | Warehouse Manager, Admin |
| 67 | `GET` | `/api/transfers` | List Transfer Manifests | `?location_id=...&status=...` | `{transfers: StockTransfer[]}` | Public | Anyone |
| 68 | `GET` | `/api/transfers/<transfer_id>`| Single Transfer Detail | None | `{transfer: StockTransfer}` | Public | Anyone |
| 69 | `POST` | `/api/transfers/<transfer_id>/receive` | Confirm Transfer Receipt | Optional: `{notes: string}` | `{message, transfer, inventory}` | Bearer JWT | Store Mgr, Admin, WH Mgr |
| 70 | `GET` | `/api/reservations` | List Stock Reservations | `?request_id=...&status=...` | `{reservations: Reservation[]}` | Public | Anyone |
| 71 | `GET` | `/api/transactions` | Inventory Audit Ledger | `?type=...&location_id=...&limit=100`| `{transactions: StockTransaction[]}`| Public | Anyone |
| 72 | `GET` | `/api/low-stock` | Low Stock Radar Alerts | `?location_id=...` | `{low_stock_items: LowStockItem[]}` | Public | Anyone |
| 73 | `GET,POST`| `/api/consistency/audit` | Run Consistency Audit | `?category=all` | `{audit_report: ConsistencyAuditReport}` | Bearer JWT | Admin, WH Mgr, Store Mgr |
| 74 | `POST` | `/api/consistency/repair` | Execute Automated Repairs | `{inconsistency_id, action, params}` | `{success, repaired_count, message}`| Bearer JWT | Admin, Warehouse Mgr |

---

## 2. Core Endpoint Specifications & JSON Payloads

### 2.1 Authentication: `POST /api/auth/login`
- **Purpose:** Verifies username and password, returns signed HS256 JWT access token.
- **Request Headers:** `Content-Type: application/json`
- **Request Body:**
  ```json
  {
    "username": "admin",
    "password": "[REDACTED]"
  }
  ```
- **Success Response (200 OK):**
  ```json
  {
    "success": true,
    "message": "Authentication successful",
    "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.[REDACTED].[REDACTED]",
    "user": {
      "user_id": "USR0001",
      "username": "admin",
      "full_name": "Team 9 System Administrator",
      "email": "admin@atelier.ims",
      "role": "Admin",
      "facility_id": "all",
      "status": "Active",
      "created_at": "2026-10-30T01:00:00Z"
    }
  }
  ```
- **Error Response (401 Unauthorized):**
  ```json
  {
    "error": "Unauthorized",
    "message": "Invalid username or password."
  }
  ```

---

### 2.2 Inventory Stock Adjustment: `POST /api/inventory/adjust`
- **Purpose:** Manually increment or decrement quantity on hand for a SKU at a facility, enforcing non-negative stock and appending to the audit ledger.
- **Authentication:** Bearer JWT (Roles: `Admin`, `Warehouse Manager`, `Store Manager` scoped).
- **Request Body:**
  ```json
  {
    "sku": "DRS-S-BL-01",
    "location_id": "WH01",
    "delta": -5,
    "reason": "Cycle Count Damage Write-Off"
  }
  ```
- **Success Response (200 OK):**
  ```json
  {
    "success": true,
    "message": "Inventory successfully adjusted by -5 units.",
    "inventory": {
      "sku": "DRS-S-BL-01",
      "location_id": "WH01",
      "quantity_on_hand": 95,
      "reserved_quantity": 10,
      "reorder_level": 20,
      "last_updated": "2026-11-23T10:15:00Z"
    },
    "transaction": {
      "transaction_id": "TXN001206",
      "timestamp": "2026-11-23T10:15:00Z",
      "sku": "DRS-S-BL-01",
      "location_id": "WH01",
      "transaction_type": "ADJUSTMENT",
      "quantity_change": -5,
      "reference_id": "MANUAL-ADJ",
      "performed_by": "USR0001"
    }
  }
  ```
- **Error Response (400 Bad Request / 409 Conflict):**
  ```json
  {
    "error": "Conflict",
    "message": "Adjustment rejected: Results in negative quantity on hand (-5 requested, current on hand is 2)."
  }
  ```

---

### 2.3 Store Stock Request: `POST /api/stock-requests`
- **Purpose:** Retail store manager requests stock replenishment from Central Distribution Center.
- **Authentication:** Bearer JWT (Roles: `Store Manager`, `Admin`).
- **Request Body:**
  ```json
  {
    "sku": "DRS-S-BL-01",
    "from_location_id": "WH01",
    "to_location_id": "ST01",
    "requested_quantity": 25,
    "priority": "HIGH",
    "reason": "Weekend Eveningwear Promotion"
  }
  ```
- **Success Response (201 Created):**
  ```json
  {
    "success": true,
    "message": "Stock replenishment request created successfully.",
    "stock_request": {
      "request_id": "REQ0045",
      "sku": "DRS-S-BL-01",
      "from_location_id": "WH01",
      "from_location": "Central Distribution Center",
      "to_location_id": "ST01",
      "to_location": "Downtown Flagship Boutique",
      "requested_quantity": 25,
      "available_at_request": 85,
      "priority": "HIGH",
      "status": "PENDING",
      "reason": "Weekend Eveningwear Promotion",
      "requested_by": "store_manager_st01",
      "request_date": "2026-11-23T10:18:00Z"
    }
  }
  ```

---

### 2.4 Goods Receipt (Inward Stock): `POST /api/goods-receipts`
- **Purpose:** Warehouse receives physical shipment against an Approved Purchase Order, increments inventory, and records `INBOUND_RECEIPT`.
- **Authentication:** Bearer JWT (Roles: `Admin`, `Warehouse Manager`).
- **Request Body:**
  ```json
  {
    "purchase_order_id": "PO0001",
    "warehouse_id": "WH01",
    "items": [
      {
        "sku": "DRS-S-BL-01",
        "received_quantity": 50
      }
    ]
  }
  ```
- **Success Response (201 Created):**
  ```json
  {
    "success": true,
    "message": "Goods receipt GR0001 recorded successfully. Inventory updated.",
    "goods_receipt": {
      "goods_receipt_id": "GR0001",
      "purchase_order_id": "PO0001",
      "warehouse_id": "WH01",
      "items": [
        {
          "sku": "DRS-S-BL-01",
          "received_quantity": 50
        }
      ],
      "receipt_date": "2026-11-23T10:20:00Z",
      "received_by": "admin"
    }
  }
  ```

---

### 2.5 Consistency Audit & Repair: `POST /api/consistency/repair`
- **Purpose:** Automatically repairs detected database discrepancies (orphan reservations, negative stock drifts, missing low stock sync).
- **Authentication:** Bearer JWT (Roles: `Admin`, `Warehouse Manager`).
- **Request Body:**
  ```json
  {
    "inconsistency_id": "INC-RES-0012",
    "repair_strategy": "RELEASE_ORPHAN_RESERVATION"
  }
  ```
- **Success Response (200 OK):**
  ```json
  {
    "success": true,
    "message": "Orphan reservation RSV0012 released and warehouse inventory reserved_quantity reconciled.",
    "repaired_records": 1
  }
  ```
