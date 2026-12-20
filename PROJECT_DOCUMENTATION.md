# AtelierIMS — Project Documentation (S1–S7)

**Project**: Online Fashion Inventory & Stock Management System (**AtelierIMS**)  
**Academic Context**: College Mini Project — Team 9  
**Stack**: React 19, TypeScript, Vite, Tailwind CSS | Python Flask, PyMongo, PyJWT | MongoDB Atlas  
**Last Verified**: December 20, 2026

---

## S1: Project Domain & Requirements

Fashion retailers operate across multiple facilities (warehouses and retail boutiques). Without centralized, transaction-safe stock control, stores suffer stockouts, warehouses accumulate excess inventory, reservations collide, and supplier procurement records drift from physical stock.

**AtelierIMS** addresses these problems by providing:
- Multi-facility real-time inventory visibility (warehouses + retail stores).
- Role-based access control across 4 roles (`Admin`, `Warehouse Manager`, `Store Manager`, `Store Staff`).
- Controlled replenishment workflows (Request → Approve/Reserve → Dispatch/Transfer → Receive).
- Excess stock identification to spot overstocked SKUs and transferable surplus.
- Procurement & vendor accounting (Suppliers → Purchase Orders → Goods Receipts → Invoices → Payments → Supplier Returns & Credit Notes).
- Automated consistency auditing and repair tools with immutable transaction logs.

---

## S2: Functional Requirements & Business Rules

### User Roles & Access Scope
| Role | Primary Capabilities | Facility Scope |
|---|---|---|
| **Admin** | Full platform access, user lifecycle management, all inventory & procurement actions, audit & repair | `all` |
| **Warehouse Manager** | SKU creation, stock adjustment/retirement, approve/reject/dispatch requests, full supplier/PO/GR/invoice/payment/return management, audit & repair | Assigned warehouse (or `all`) |
| **Store Manager** | Stock adjustment, create replenishment requests, confirm transfer receipts, read consistency audit | Assigned store (or `all`) |
| **Store Staff** | Read-only catalog, inventory, excess stock, requests, transfers, locations, history | Assigned store |

### Core Business Rules & Invariants
1. **Inventory Invariant**: `quantity_on_hand >= 0`, `reserved_quantity >= 0`, and `reserved_quantity <= quantity_on_hand`.
2. **Available Stock**: `available_quantity = quantity_on_hand - reserved_quantity`. Reserved stock cannot be consumed by adjustments or supplier returns.
3. **Mandatory Audit Reason**: Manual stock adjustments require a non-empty reason and write an entry to `transactions`.
4. **Safe Deletion (FR-04)**: Inventory records can only be retired by Admin/Warehouse Manager when zero-stock safety checks pass.
5. **Excess Stock Formula**:
   - `EXCESS_STOCK_MULTIPLIER = 2.5`
   - `DEFAULT_FALLBACK_REORDER_LEVEL = 10` (used if reorder level is missing or `<= 0`)
   - `excess_threshold = ceil(reorder_level × 2.5)`
   - Excess only when `quantity_on_hand > excess_threshold`
   - `transferable_excess = min(excess_quantity, available_quantity)`
6. **Procurement Stock Timing**:
   - Purchase Orders (`Draft` → `Pending Approval` → `Approved`/`Rejected`/`Cancelled`) do **not** modify stock.
   - Goods Receipts (`POST /api/goods-receipts`) **increment** `quantity_on_hand` without touching `reserved_quantity`.
   - Supplier Returns modify physical stock **only at Dispatch** (`POST /api/supplier-returns/<id>/dispatch`), checking `available_quantity >= return_quantity` and cumulative returned bounds against the Goods Receipt.
7. **Supplier Credit Notes**: Dispatching a supplier return generates a unique credit note (`CRD0001`, unique on `return_id`). If an invoice already exists for the PO/GR, the credit is immediately `Applied` to reduce `outstanding_amount`. Otherwise it is stored as `Unallocated` and absorbed automatically when an invoice is later created.
8. **Invoice Payment Status**:
   - `outstanding = max(0, round(total_amount - paid_amount - credit_amount, 2))`
   - `Paid` when `outstanding <= 0.005`
   - `Overdue` when balance remains and `today > due_date`
   - `Partially Paid` when `(paid + credit) > 0.005` and not overdue
   - `Unpaid` otherwise

---

## S3: System Architecture & Module Decomposition

```mermaid
flowchart TB
    subgraph Frontend["Frontend (React 19 + TypeScript + Vite)"]
        App["App.tsx"]
        Ctx["InventoryContext.tsx"]
        API["services/api.ts"]
        Perm["utils/permissions.ts"]
        Views["components/views/*"]
        Modals["components/modals/*"]
        Mac["components/mac/*"]
        App --> Ctx
        App --> Mac
        App --> Views
        Views --> Modals
        Views --> Perm
        Ctx --> API
    end

    subgraph Backend["Backend (Python Flask)"]
        FlaskApp["backend/app.py"]
        Auth["backend/auth.py"]
        DB["backend/db.py"]
        Excess["backend/excess_stock.py"]
        FlaskApp --> Auth
        FlaskApp --> DB
        FlaskApp --> Excess
        Auth --> DB
    end

    subgraph Database["MongoDB Atlas"]
        CoreCols["locations, products, inventory,<br/>stock_requests, reservations,<br/>transfers, transactions, low_stock, users"]
        EntCols["suppliers, purchase_orders,<br/>goods_receipts, supplier_invoices,<br/>supplier_payments, supplier_returns,<br/>supplier_return_audits, supplier_credits"]
    end

    API -->|"/api/* JSON + Bearer JWT"| FlaskApp
    DB --> CoreCols
    DB --> EntCols
```

### Module Summary
- **Backend**: `app.py` (REST API & orchestration), `auth.py` (PBKDF2 hashing, HS256 JWT, `@require_auth`), `db.py` (MongoDB client, health ping, indexes), `excess_stock.py` (pure calculation engine), `provision_admin.py` (initial Admin CLI), `import_dataset.py` (idempotent CSV ZIP importer).
- **Frontend**: `context/InventoryContext.tsx` (global state & actions), `services/api.ts` (HTTP client & token storage), `utils/permissions.ts` (client-side RBAC UX helpers), `types/inventory.ts` (TypeScript contracts), `components/mac/*` (window chrome, sidebar, charts, KPI cards), `components/views/*` (17 views), `components/modals/*` (7 modals), `components/common/ErrorBoundary.tsx`.

---

## S4: API Endpoints Reference

All protected routes require `Authorization: Bearer <token>`. Roles listed below come directly from `@require_auth(allowed_roles=[...])` decorators in `backend/app.py` (82 total route registrations).

### Health & Metadata
| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/` | Public | Service metadata and endpoint index |
| `GET` | `/api/health` | Public | Safe Flask & MongoDB ping status (no credentials) |

### Authentication & Users
| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `POST` | `/api/auth/login` | Public | Login with `{username, password}`; returns JWT + user |
| `GET` | `/api/auth/me` | Any authenticated | Verify token and return current user profile |
| `POST` | `/api/auth/provision-admin` | Public | One-time initial Admin setup (safe no-op if Admin exists) |
| `POST` | `/api/auth/change-password` | Any authenticated | Self-service password change |
| `GET` | `/api/auth/users` | Admin | List user accounts |
| `POST` | `/api/auth/users` | Admin | Create new user account |
| `PATCH` | `/api/auth/users/<user_id>/status` | Admin | Activate/suspend/deactivate user |
| `POST` | `/api/auth/users/<user_id>/reset-password` | Admin | Admin password reset |

### Core Inventory & Warehouse Operations
| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/dashboard/summary` | Public | KPI metrics, category distribution, utilization, recent activity |
| `GET` | `/api/locations` | Public | Warehouses and retail stores with stock totals |
| `GET` | `/api/products` | Public | Product SKU catalog with filters |
| `POST` | `/api/products` | Admin, Warehouse Manager | Register new SKU (+ optional initial stock) |
| `GET` | `/api/inventory` | Public | Detailed inventory allocations with available quantity |
| `GET` | `/api/inventory/matrix` | Public | Cross-facility SKU stock matrix |
| `GET` | `/api/inventory/excess-stock` | All 4 roles | Excess stock evaluation, filters, sorting, valuation |
| `POST` | `/api/inventory/adjust` | Admin, Warehouse Manager, Store Manager | Controlled stock adjustment with mandatory reason |
| `DELETE` | `/api/inventory/<sku>/<location_id>` | Admin, Warehouse Manager | Safe retirement of zero-stock record |
| `GET` | `/api/low-stock` | Public | Low stock alerts |
| `GET` | `/api/reservations` | Public | Warehouse stock reservations |
| `GET` | `/api/transactions` | Public | Immutable stock movement ledger |

### Stock Requests, Transfers & Consistency Engine
| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/stock-requests` | Public | List replenishment requests |
| `GET` | `/api/stock-requests/<request_id>` | Public | Single stock request details |
| `POST` | `/api/stock-requests` | Store Manager, Admin | Create replenishment request |
| `POST` | `/api/stock-requests/<request_id>/approve` *(alias: `/api/stock-requests/approve`)* | Warehouse Manager, Admin | Approve & reserve warehouse stock |
| `POST` | `/api/stock-requests/<request_id>/reject` *(alias: `/api/stock-requests/reject`)* | Warehouse Manager, Admin | Reject request with reason |
| `POST` | `/api/stock-requests/<request_id>/dispatch` *(alias: `/api/transfers/dispatch`)* | Warehouse Manager, Admin | Deduct warehouse stock & create transfer |
| `GET` | `/api/transfers` | Public | List inter-facility transfers |
| `GET` | `/api/transfers/<transfer_id>` | Public | Single transfer details |
| `POST` | `/api/transfers/<transfer_id>/receive` *(aliases: `/api/transfers/receive`, `/api/stock-requests/<request_id>/receive`)* | Store Manager, Admin, Warehouse Manager | Confirm receipt & add destination stock |
| `GET`/`POST` | `/api/consistency/audit` | Admin, Warehouse Manager, Store Manager | Scan inventory & lifecycle invariants |
| `POST` | `/api/consistency/repair` | Admin, Warehouse Manager | Execute confirmed consistency repairs |

### Enterprise Procurement, Finance & Returns *(all require Admin or Warehouse Manager)*
- **Suppliers**: `GET /api/suppliers`, `GET /api/suppliers/<supplier_id>`, `POST /api/suppliers`, `PATCH /api/suppliers/<supplier_id>`, `PATCH /api/suppliers/<supplier_id>/status`
- **Purchase Orders**: `GET /api/purchase-orders`, `GET /api/purchase-orders/<id>`, `POST /api/purchase-orders`, `PATCH /api/purchase-orders/<id>`, `POST .../submit`, `POST .../approve`, `POST .../reject`, `POST .../cancel`
- **Goods Receipts**: `GET /api/goods-receipts/eligible-pos`, `GET /api/goods-receipts`, `GET /api/goods-receipts/<receipt_id>`, `POST /api/goods-receipts`
- **Invoices**: `GET /api/supplier-invoices/candidates`, `GET /api/supplier-invoices`, `GET /api/supplier-invoices/<invoice_id>`, `POST /api/supplier-invoices`
- **Payments**: `GET /api/supplier-payments`, `GET /api/supplier-payments/<payment_id>`, `POST /api/supplier-payments`
- **Financial Reports & Credits**: `GET /api/supplier-financial-summary`, `GET /api/suppliers/<supplier_id>/financial-summary`, `GET /api/suppliers/<supplier_id>/purchase-history`, `GET /api/supplier-credits`
- **Supplier Returns**: `GET /api/supplier-returns`, `GET /api/supplier-returns/<return_id>`, `POST /api/supplier-returns`, `PATCH /api/supplier-returns/<return_id>`, `POST .../submit`, `POST .../approve`, `POST .../reject`, `POST .../cancel`, `POST .../dispatch`, `GET /api/supplier-returns/<return_id>/tracking`, `GET /api/supplier-returns/<return_id>/history` *(alias: `/audit-history`)*, `GET /api/supplier-returns/audit-events` *(alias: `/history`)*, `GET /api/supplier-returns/reports/summary` *(alias: `/summary`)*

---

## S5: Testing Strategy, Test Suites & Verification Results

### Existing Backend Test Suites (`backend/tests/`)
All 16 suites use `fashion_inventory_test` safety guards to avoid mutating production `fashion_inventory`:
- Auth & RBAC: `test_auth_foundation.py`, `test_rbac_facility_scoping.py`
- Inventory & Core: `test_core_compliance.py`, `test_inventory_engine.py`, `test_stock_engine.py`, `test_excess_stock.py`, `test_consistency_engine.py`
- Procurement & Finance: `test_supplier_module.py`, `test_purchase_orders.py`, `test_goods_receipts.py`, `test_po_to_gr_integration.py`, `test_supplier_invoices.py`, `test_supplier_payments.py`, `test_supplier_returns.py`, `test_supplier_return_credit_integration.py`, `test_stage3_e2e_workflow.py`

### Executed in This Session (Dec 20, 2026)
| Verification | Command / Method | Result |
|---|---|---|
| Frontend lint (before refactor) | `npm.cmd run lint` (`oxlint`) | **0 errors, 105 warnings** |
| Frontend lint (after refactor) | `npm.cmd run lint` (`oxlint`) | **0 errors, 38 warnings** |
| Frontend build (before refactor) | `npm.cmd run build` (`tsc -b && vite build`) | **PASS** — `index-DUBGcf8s.css` (52.93 kB), `index-BXE1bduo.js` (720.63 kB) |
| Frontend build (after refactor) | `npm.cmd run build` (`tsc -b && vite build`) | **PASS** — `index-DUBGcf8s.css` (52.93 kB, identical), `index-CFuaFnWS.js` (712.14 kB) |
| Frontend RBAC helper runtime checks | Node 24 script against `src/utils/permissions.ts` | **PASS** — 45/45 assertions passed |
| Backend syntax & bytecode compile | `python -m py_compile` on all 6 `backend/*.py` files | **PASS** |
| Pure-Python engine & ID helper tests | Direct checks on `excess_stock.py` & `generate_next_id` | **PASS** |
| Backend Flask/MongoDB `unittest` suites | *Not executed in this session* | Python env lacks `Flask`, `pymongo`, `PyJWT`, `python-dotenv`, `flask-cors`, and sandbox has no MongoDB Atlas network access |

> Earlier session results recorded in [ATELIERIMS_COMPLETE_REPAIR_REPORT.md](file:///d:/MINIPRO/Fashioninventory/ATELIERIMS_COMPLETE_REPAIR_REPORT.md) and [ATELIERIMS_ENTERPRISE_INTEGRATION_IMPROVEMENTS.md](file:///d:/MINIPRO/Fashioninventory/ATELIERIMS_ENTERPRISE_INTEGRATION_IMPROVEMENTS.md) are historical records from Nov 2026; re-run those suites locally once your venv and Atlas IP whitelist are active.

---

## S6: Deployment, Installation & Execution (Windows PowerShell)

### Prerequisites
- Node.js 18+ (tested here with Node `v24.14.1`)
- Python 3.10+ (add Python to PATH; `python3.11` or `python3.14`)
- MongoDB Atlas cluster with your IP added under **Network Access → IP Access List**

### 1. Backend Setup
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env with your MONGODB_URI, MONGODB_DB=fashion_inventory, and a secure JWT_SECRET_KEY
python provision_admin.py   # Only if no active Admin exists yet
python app.py               # Runs on http://127.0.0.1:5000
```

### 2. Frontend Setup
*(If PowerShell blocks `npm.ps1`, use `npm.cmd` instead.)*
```powershell
cd ..
npm.cmd install
npm.cmd run dev             # Runs on http://localhost:5173
```

### 3. Production Build & Lint
```powershell
npm.cmd run lint
npm.cmd run build
npm.cmd run preview
```

---

## S7: Final Verification & Maintenance

### Remaining Technical Issues / Notes
1. **No Git repository initialized**: No `.git` folder exists at `d:\MINIPRO\Fashioninventory`. Run `git init` and make clean logical commits when ready (do not commit `backend/.env` or `node_modules`).
2. **Backend Read Routes Auth Coverage**: Several read-only endpoints (`/api/dashboard/summary`, `/api/locations`, `/api/products`, `/api/inventory`, `/api/inventory/matrix`, `/api/stock-requests`, `/api/transfers`, `/api/reservations`, `/api/transactions`, `/api/low-stock`) are currently public while write/enterprise routes use `@require_auth`. Consider reviewing whether read endpoints should also require authentication before public deployment.
3. **CORS Wildcard**: `backend/app.py` configures `origins: "*"` on `/api/*`. Restrict to the deployed frontend origin in production.
4. **Hardcoded Dataset Path**: `backend/import_dataset.py` references `F:\final notes\mini\...`.
5. **Large Frontend Bundle & Route Splitting**: `dist/assets/index-*.js` is ~712 kB (155.89 kB gzip). Using `React.lazy()` for views would reduce initial load time if desired later.
6. **Unused Legacy Files**: `src/data/mockData.ts` and `src/App.css` are no longer imported anywhere in the active app (kept intact pending your confirmation to remove).
7. **Remaining `oxlint` Warnings (38)**: Mostly `react(set-state-in-effect)` data-fetching warnings, two `Math.random()` initializers, three `Date` initializers, and a few unused local state setters (`setStartDate`, `setEndDate`, `createStep`, `setWarehouseFilter`, `setExcessSortOrder`, `suppliers`, `error`). None block compilation or runtime.
8. **Legacy Test Suite Fixture Dependency**: As noted in `ATELIERIMS_ENTERPRISE_MODULE_VERIFICATION.md`, several older procurement tests expect pre-seeded `WH01` location/SKU fixtures.
