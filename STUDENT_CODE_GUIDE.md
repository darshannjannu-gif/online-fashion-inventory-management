# AtelierIMS — Student Code Guide

A beginner-friendly guide to understanding the **Online Fashion Inventory & Stock Management System (AtelierIMS)** without getting lost in technical jargon.

---

## 1. Big Picture: How the Project Works

AtelierIMS is a **full-stack web application** with three main layers:

1. **Frontend (`src/`)**: Built with **React 19 + TypeScript + Vite + Tailwind CSS**. It draws the screens (Dashboard, Products, Inventory, Stock Requests, Transfers, Suppliers, Purchase Orders, Goods Receipts, Returns, Invoices, Payments, Financial Summary, Locations, History, Users).
2. **Backend (`backend/`)**: Built with **Python Flask**. It receives HTTP requests from the frontend, checks who the user is (JWT + role), enforces business rules, and talks to the database.
3. **Database (MongoDB Atlas)**: Stores all permanent records as JSON-like documents inside collections (`products`, `inventory`, `locations`, `users`, `stock_requests`, `reservations`, `transfers`, `transactions`, `low_stock`, `suppliers`, `purchase_orders`, `goods_receipts`, `supplier_invoices`, `supplier_payments`, `supplier_returns`, `supplier_return_audits`, `supplier_credits`).

```mermaid
flowchart LR
    U["User (Browser)"] --> FE["React Frontend<br/>(localhost:5173)"]
    FE -->|"fetch /api/* (Vite proxy)"| BE["Flask Backend<br/>(127.0.0.1:5000)"]
    BE -->|"PyMongo"| DB[("MongoDB Atlas<br/>fashion_inventory")]
```

### How the Frontend Talks to the Backend
- When React runs in development (`npm.cmd run dev`), `vite.config.ts` proxies every `/api/...` request to `http://127.0.0.1:5000`.
- All API calls go through one file: [src/services/api.ts](file:///d:/MINIPRO/Fashioninventory/src/services/api.ts).
- If the user is logged in, `api.ts` automatically attaches the header:
  ```
  Authorization: Bearer <JWT_TOKEN>
  ```
- If the Vite proxy call fails (network error, 404, or abort), `api.ts` tries calling `http://127.0.0.1:5000/api/...` directly as a fallback.

---

## 2. Backend Modules Explained

### [backend/db.py](file:///d:/MINIPRO/Fashioninventory/backend/db.py)
- **What it does**: Connects Flask to MongoDB Atlas, checks database health, and creates unique/search indexes for enterprise collections.
- **Why it exists**: Keeps connection setup and credentials in one place so every route simply calls `get_database()`.
- **Inputs**: Environment variables `MONGODB_URI`, `MONGODB_DB`, and `MONGODB_TIMEOUT_MS` loaded from `backend/.env`.
- **Outputs**: A PyMongo `MongoClient` / database object, or a safe health dictionary from `check_database_health()` (never exposes passwords or URIs).
- **Communicates with**: `app.py`, `auth.py`, `provision_admin.py`.
- **Main functions**:
  - `get_mongo_client()` / `get_database()`: Lazily creates and reuses one MongoDB client across requests.
  - `check_database_health()`: Sends a MongoDB `ping` command and translates errors into friendly messages.
  - `ensure_*_indexes(db)`: Creates unique and sort indexes for suppliers, POs, goods receipts, invoices, payments, returns, return audits, and credits.

### [backend/auth.py](file:///d:/MINIPRO/Fashioninventory/backend/auth.py)
- **What it does**: Handles password hashing, JWT login tokens, user account creation, password changes/resets, and route protection (`@require_auth`).
- **Why it exists**: Ensures nobody can fake their identity or role from the browser. Every protected API route trusts only the verified JWT + active database user record.
- **Inputs**: Username/password (for login/account creation), `Authorization: Bearer <token>` header (for protected routes), environment variables `JWT_SECRET_KEY` and `JWT_EXPIRATION_HOURS`.
- **Outputs**: Password hashes (`pbkdf2:sha256`), signed HS256 JWT tokens, sanitized user dictionaries (with `password_hash` and `_id` stripped), or HTTP `401` / `403` JSON errors.
- **Communicates with**: `db.py`, `app.py`, `provision_admin.py`.
- **How `@require_auth(allowed_roles=...)` executes**:
  1. Reads the `Authorization` header and extracts the Bearer token.
  2. Verifies token signature and expiration using `decode_and_verify_token()`.
  3. Looks up the user in `db.users` and confirms `status == "Active"`.
  4. Checks that `user.role` is inside `allowed_roles`.
  5. If `require_facility_match=True`, ensures non-Admin users only touch their assigned facility.
  6. Stores the sanitized user on Flask's `g.current_user` and runs the route function.

### [backend/excess_stock.py](file:///d:/MINIPRO/Fashioninventory/backend/excess_stock.py)
- **What it does**: Pure math module that detects overstocked (excess) SKUs and calculates how many units can safely be transferred elsewhere.
- **Why it exists**: Keeps the excess stock formula isolated, easy to read, and easy to unit-test without needing a database.
- **Inputs**: `quantity_on_hand`, `reorder_level`, and `reserved_quantity` (or full inventory + product lists).
- **Outputs**: Dictionary containing `reorder_level`, `excess_threshold`, `is_excess`, `excess_quantity`, `available_quantity`, `transferable_excess`, plus Rupee valuations in `enrich_inventory_item()`.
- **Communicates with**: Imported by `app.py` for `/api/inventory/excess-stock` and `/api/dashboard/summary`.
- **Simple formula**:
  - `excess_threshold = ceil(reorder_level × 2.5)` (defaults `reorder_level` to `10` if missing/zero).
  - Item is excess only if `quantity_on_hand > excess_threshold`.
  - `excess_quantity = quantity_on_hand - excess_threshold` (if excess, else `0`).
  - `available_quantity = max(0, quantity_on_hand - reserved_quantity)`.
  - `transferable_excess = min(excess_quantity, available_quantity)`.

### [backend/app.py](file:///d:/MINIPRO/Fashioninventory/backend/app.py)
- **What it does**: The main Flask REST API server containing **82 route registrations** (74 handlers + 8 alias routes), helper functions, and error handlers.
- **Why it exists**: Coordinates every business workflow between React and MongoDB.
- **Inputs**: HTTP requests (JSON bodies, query strings, URL path params) and verified user info from `g.current_user`.
- **Outputs**: JSON responses with appropriate HTTP status codes (`200`, `201`, `400`, `401`, `403`, `404`, `409`, `500`, `503`).
- **Communicates with**: `db.py`, `auth.py`, `excess_stock.py`, and MongoDB Atlas.
- **Major sections inside `app.py`**:
  1. **Helpers & Health** (`sanitize_doc`, `generate_next_id`, `/`, `/api/health`)
  2. **Authentication & Users** (`/api/auth/*`)
  3. **Suppliers** (`/api/suppliers/*`)
  4. **Purchase Orders** (`/api/purchase-orders/*`)
  5. **Goods Receipts** (`/api/goods-receipts/*`)
  6. **Supplier Invoices, Payments, Credits & Financial Summary** (`/api/supplier-invoices/*`, `/api/supplier-payments/*`, `/api/supplier-credits`, `/api/supplier-financial-summary`)
  7. **Supplier Returns & Audit Logs** (`/api/supplier-returns/*`)
  8. **Dashboard, Locations, Products & Inventory** (`/api/dashboard/summary`, `/api/locations`, `/api/products`, `/api/inventory/*`)
  9. **Stock Requests, Reservations & Transfers** (`/api/stock-requests/*`, `/api/transfers/*`, `/api/reservations`)
  10. **Transactions, Low Stock & Consistency Engine** (`/api/transactions`, `/api/low-stock`, `/api/consistency/*`)
  11. **Global Error Handlers** (`PyMongoError`, `404`, `500`)

> **Why do some routes in `app.py` look long (300–500 lines)?**
> Critical multi-step operations (receiving goods, dispatching supplier returns, approving/dispatching stock requests, receiving transfers, recording payments, repairing consistency) contain **two execution paths**:
> 1. **MongoDB session transaction path**: Used when MongoDB supports multi-document ACID transactions (like Atlas replica sets). If anything fails, MongoDB automatically rolls back everything.
> 2. **Compensation rollback fallback path**: Used if transactions are unavailable. Code manually reverts earlier updates (restores deducted stock, deletes created transaction/credit records, resets status) if a later step fails.
>
> Both paths are kept intentionally so inventory counts and audit trails never get out of sync.

### [backend/provision_admin.py](file:///d:/MINIPRO/Fashioninventory/backend/provision_admin.py)
- **What it does**: One-time CLI script to safely create the initial `Admin` user.
- **Why it exists**: Prevents hardcoding admin passwords inside source code.
- **Safety feature**: If an active Admin already exists in `db.users`, it exits safely without overwriting credentials.

### [backend/import_dataset.py](file:///d:/MINIPRO/Fashioninventory/backend/import_dataset.py)
- **What it does**: Loads initial CSV datasets from a ZIP archive into MongoDB using unique indexes and idempotent `UpdateOne(..., upsert=True)` operations.
- **Why it exists**: Lets you seed or re-run dataset imports without creating duplicate records.
- **Note**: Uses a hardcoded `ZIP_PATH` from the original author's machine (`F:\final notes\mini\...`); update this path if running locally.

---

## 3. Frontend Modules Explained

### [src/main.tsx](file:///d:/MINIPRO/Fashioninventory/src/main.tsx) & [src/App.tsx](file:///d:/MINIPRO/Fashioninventory/src/App.tsx)
- **What they do**: Entry point (`main.tsx`) mounts `<App />`. `App.tsx` wraps the app in `ErrorBoundary` and `InventoryProvider`, then renders:
  1. `AuthLoadingScreen` while checking a saved JWT token.
  2. `LoginView` if not signed in.
  3. `MainLayout` (`MacWindowHeader` + `Sidebar` + active page + `AuthModal` + toast notification) if signed in.

### [src/context/InventoryContext.tsx](file:///d:/MINIPRO/Fashioninventory/src/context/InventoryContext.tsx)
- **What it does**: Shared global state store using React Context (`useInventory()` hook).
- **Why it exists**: Avoids passing dozens of props manually down through every component.
- **What it holds**:
  - Live data from backend: `locations`, `products`, `requests`, `transfers`, `transactions`, `lowStockItems`, `dashboardData`, `matrixData`, `detailedInventory`.
  - UI navigation state: `activePage`, `selectedLocationId`, `globalSearch`, `isSidebarCollapsed`, `activePOForReceipt`, `toast`.
  - Auth state: `currentUser`, `isAuthenticated`, `isAuthChecking`, `login`, `logout`, `isAuthModalOpen`.
  - Action helpers: `addProduct`, `adjustStock`, `deleteInventoryRecord`, `createStockRequest`, `approveStockRequest`, `rejectStockRequest`, `dispatchStockRequest`, `receiveTransfer`, `runConsistencyAudit`, `repairConsistency`.
- **Execution flow on login**:
  1. `login()` calls `api.login()`, saves JWT & user to `localStorage`, sets `currentUser`.
  2. `useEffect` notices `isAuthenticated === true` and calls `loadBackendData(selectedLocationId)`.
  3. Whenever a user changes the global facility dropdown, `loadBackendData()` re-runs to refresh scoped data.

### [src/services/api.ts](file:///d:/MINIPRO/Fashioninventory/src/services/api.ts)
- **What it does**: Central HTTP client + `tokenStorage` wrapper around `localStorage`.
- **Why it exists**: Keeps `fetch`, JWT headers, timeouts (10s), query string building (`buildQueryString`), and error formatting (`createHttpError`) in one place instead of duplicating them in every view.

### [src/utils/permissions.ts](file:///d:/MINIPRO/Fashioninventory/src/utils/permissions.ts)
- **What it does**: Client-side RBAC and facility-scope helper functions (25 exported `can*` functions).
- **Why it exists**: Shows/hides buttons and displays helpful "Access Denied" messages that match the backend's rules. (Remember: the backend is always the real security gatekeeper.)
- **How it was simplified**: Uses two small internal helpers — `checkRoles()` and `checkScopedPermission()` — instead of repeating identical `if` checks 25 times.

### [src/types/inventory.ts](file:///d:/MINIPRO/Fashioninventory/src/types/inventory.ts)
- **What it does**: TypeScript interfaces describing every data shape (products, inventory, requests, transfers, suppliers, POs, goods receipts, invoices, payments, credits, returns, audit events).
- **Why it exists**: Catches typos and mismatched field names at compile time (`tsc -b`).

### Views (`src/components/views/`) & Layout (`src/components/mac/`)
- **Layout**:
  - `MacWindowHeader.tsx`: Top bar with traffic lights, global search, facility switcher, auth status button.
  - `Sidebar.tsx`: Collapsible navigation organized into Core Operations and Enterprise Extensions.
  - `MetricCard.tsx` & `InventoryCharts.tsx`: Reusable KPI cards and inline SVG charts for Dashboard.
- **Core Views**:
  - `LoginView.tsx`, `AuthLoadingScreen.tsx`, `DashboardView.tsx`, `ProductsView.tsx`, `InventoryView.tsx` (also includes Excess Stock tab), `StockRequestsView.tsx`, `TransfersView.tsx`, `LocationsView.tsx`, `TransactionHistoryView.tsx`, `UsersView.tsx`.
- **Enterprise Procurement Views** (Admin & Warehouse Manager):
  - `SuppliersView.tsx` → `PurchaseOrdersView.tsx` → `GoodsReceiptsView.tsx` → `SupplierInvoicesView.tsx` → `SupplierPaymentsView.tsx` / `SupplierFinancialSummaryView.tsx` and `SupplierReturnsView.tsx`.
- **Modals (`src/components/modals/`)**:
  - `Modal.tsx` (portal wrapper), `AuthModal.tsx`, `AddProductModal.tsx`, `AdjustStockModal.tsx`, `NewRequestModal.tsx`, `NewTransferModal.tsx`, `ConsistencyAuditModal.tsx`.

---

## 4. End-to-End Execution Flows

### A. Store Replenishment Flow (Core Inventory)
1. **Store Manager** creates a stock request (`POST /api/stock-requests`) — stock is **not** changed yet.
2. **Warehouse Manager** approves it (`POST /api/stock-requests/<id>/approve`) — creates a `reservation` and increases `reserved_quantity` at the warehouse (`quantity_on_hand` unchanged).
3. **Warehouse Manager** dispatches it (`POST /api/stock-requests/<id>/dispatch`) — deducts both `quantity_on_hand` and `reserved_quantity` at the warehouse, creates a `transfer` in transit, closes reservation, logs transaction.
4. **Store Manager** receives the transfer (`POST /api/transfers/<id>/receive`) — adds `quantity_on_hand` at the store, marks transfer and request as received, logs transaction, updates `low_stock`.

### B. Procurement & Supplier Return Flow (Enterprise)
1. Register active **Supplier** (`SuppliersView`).
2. Create → Submit → Approve **Purchase Order** (`PurchaseOrdersView`) — stock untouched.
3. Receive goods against approved PO (**Goods Receipt**, `GoodsReceiptsView`) — increments warehouse `quantity_on_hand`; `reserved_quantity` untouched.
4. Record **Supplier Invoice** (3-way match against PO + GR) and settle with **Supplier Payments** (`SupplierInvoicesView` / `SupplierPaymentsView`).
5. If damaged goods must go back: Create → Submit → Approve → Dispatch **Supplier Return** (`SupplierReturnsView`).
   - Physical stock is deducted **only at Dispatch**.
   - Dispatch also creates a **Supplier Credit** (`CRD0001`): applied automatically to an existing linked invoice, or stored as `Unallocated` and absorbed automatically when an invoice is created later.

---

## 5. Golden Rules for Explaining This Code in a Viva

- **Available Stock Formula**: `available_quantity = quantity_on_hand - reserved_quantity`. Reserved stock cannot be sold, adjusted away, or returned to a supplier.
- **Immutable Audit Trail**: Every stock change writes a record to `transactions` (and supplier return actions write to `supplier_return_audits`).
- **Frontend vs Backend Security**: Frontend `permissions.ts` improves user experience; backend `@require_auth` enforces real security using PBKDF2-SHA256 hashed passwords and signed HS256 JWT tokens.
- **Consistency Engine**: `/api/consistency/audit` scans inventory invariants, reservation drift, orphaned records, duplicate lifecycles, and quantity mismatches. `/api/consistency/repair` fixes repairable drift safely with audit logging.
