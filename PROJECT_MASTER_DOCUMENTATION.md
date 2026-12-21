# Didoxx Inventory (AtelierIMS) — Master Technical Documentation & Architecture Specification

**Project:** Online Fashion Inventory & Warehouse Management System  
**Current Application Name:** Didoxx Inventory (Codebase identifier: `AtelierIMS`, Academic Group: `Team 9`)  
**Workspace Root:** `F:\final notes\FashionInventory`  
**Document Classification:** Comprehensive Technical Architecture & Engineering Specification  
**Verification Date:** November 23, 2026  

---

## 1. Executive Summary & System Identity

**Didoxx Inventory** is an enterprise-grade, multi-facility, transaction-based fashion retail inventory and warehouse management system. It models the entire lifecycle of multi-echelon retail fashion distribution:
1. **Upstream Procurement & Supply Chain:** Supplier registration, GST compliance, Purchase Orders (`PO`), Inward Goods Receipts (`GRN`) at Central Distribution Centers (`CDC`), AP Supplier Invoices (`INV`), Supplier Payments (`PAY`), and Supplier Returns (`RET`) with automated credit note generation (`CRD`).
2. **Central Warehousing & Logistics:** Multi-facility stock matrix, automated reorder radar, excess stock optimization, inter-facility transfer manifests (`TRF`), and carrier airway bill tracking.
3. **Downstream Retail Store Replenishment:** Boutique replenishment requests (`REQ`), real-time stock allocation/reservation (`RSV`), store dispatching, receipt confirmation, and physical audit adjustments.
4. **Data Integrity & Governance:** Immutable double-entry style audit transaction ledger (`TXN`), server-side inventory mathematical invariants (strict prevention of negative stock, over-receipt, and duplicate operations), and a 1-click consistency audit & automated repair engine.

---

## 2. Technology Stack & Exact Dependency Matrix

All version specifications are verified directly against `package.json`, `package-lock.json`, and `backend/requirements.txt`:

### 2.1 Frontend Stack
- **Framework:** React 19 (`19.3.1`) — Modern component model utilizing concurrent rendering, standard hooks (`useState`, `useEffect`, `useCallback`, `useMemo`), and decoupled context state management.
- **Language:** TypeScript (`~7.0.2`) — Strict type safety across all entity schemas, payload interfaces, and API contracts.
- **Build Tool & Dev Server:** Vite (`8.3.5`) with `@vitejs/plugin-react` (`6.1.2`) — Lightning-fast HMR and optimized production rollup bundling with proxy routing to Flask backend.
- **Styling & Design System:** 
  - Tailwind CSS (`3.4.19`) with PostCSS (`8.5.32`) and Autoprefixer (`10.6.2`).
  - Custom macOS-inspired warm-white glassmorphic palette (`#F5F5F7`, `#FBFBFD`, translucent frosted panels `bg-white/80 backdrop-blur-xl`, subtle macOS elevation shadows `shadow-mac-card`, `shadow-mac-pop`).
- **Icons & Visuals:** `lucide-react` (`^1.63.0`) — Feather-weight SVG icon library for enterprise controls.
- **Linter & Code Quality:** `oxlint` (`^1.89.0`) — Rust-based high-performance static analysis tool configured via `.oxlintrc.json`.

### 2.2 Backend Stack
- **Framework:** Python Flask (`>=3.0.0`) — Lightweight WSGI web framework implementing RESTful JSON APIs, strict request validation, and modular route handlers.
- **Database Driver:** PyMongo (`>=4.6.0`) — Native low-level MongoDB driver providing thread-safe connection pooling, atomic updates (`$inc`, `$set`, `$push`), compound index management, and multi-document transactions.
- **Authentication & Cryptography:**
  - `PyJWT` (`>=2.8.0`) — Cryptographically signed JSON Web Tokens using HMAC SHA-256 (`HS256`).
  - `werkzeug.security` (`>=3.0.0`) — Secure password hashing using PBKDF2 with SHA-256 and automatic cryptographic salt generation.
- **Environment & Configuration:** `python-dotenv` (`>=1.0.0`) — Explicit path-aware environment variable loading from `backend/.env`.
- **TLS/SSL Certificates:** `certifi` (`>=2023.7.22`) — Mozilla CA bundle for validated TLS handshakes with MongoDB Atlas.
- **CORS Management:** `flask-cors` (`>=4.0.0`) — Cross-Origin Resource Sharing handling with explicit origin whitelisting.

### 2.3 Database Cluster
- **Database Engine:** MongoDB Atlas (Cloud Cluster, MongoDB 7.0/8.0 compatible).
- **Target Production Database:** `fashion_inventory`
- **Target Test Database:** `fashion_inventory_test` (Enforced with mandatory abort guards across all automated test suites).

---

## 3. High-Level System Architecture

```mermaid
flowchart TD
    subgraph Client["Frontend Client (Browser: localhost:5173)"]
        UI["React 19 macOS UI<br/>(Tailwind CSS + Lucide)"]
        Ctx["InventoryContext<br/>(Central State & Cache)"]
        Perm["Permissions & RBAC Helper<br/>(permissions.ts)"]
        ClientAPI["API Client (src/services/api.ts)<br/>Dual Fallback & Auth Injection"]
        Storage[("localStorage<br/>atelier_auth_token<br/>atelier_auth_user")]
    end

    subgraph Network["Network & Reverse Proxy Layer"]
        ViteProxy["Vite Dev Server Proxy<br/>/api -> http://127.0.0.1:5000"]
        DirectURL["Direct Fallback Route<br/>http://127.0.0.1:5000/api"]
    end

    subgraph Server["Flask Backend Server (127.0.0.1:5000)"]
        App["Flask WSGI Engine (backend/app.py)<br/>74 Endpoints"]
        AuthMiddleware["@require_auth Decorator<br/>(backend/auth.py)"]
        ExcessEngine["Excess Stock Engine<br/>(backend/excess_stock.py)"]
        AuditEngine["Consistency Engine<br/>(backend/app.py)"]
        DBLayer["PyMongo Client Wrapper<br/>(backend/db.py)"]
    end

    subgraph Database["MongoDB Atlas Cloud Cluster"]
        ProdDB[("Production Database:<br/>fashion_inventory<br/>(17 Collections)")]
        TestDB[("Isolated Test Database:<br/>fashion_inventory_test")]
    end

    UI --> Ctx
    Ctx --> Perm
    Ctx --> ClientAPI
    ClientAPI <--> Storage
    ClientAPI -->|Primary: /api| ViteProxy
    ClientAPI -.->|Fallback on error| DirectURL
    ViteProxy --> App
    DirectURL --> App
    App --> AuthMiddleware
    AuthMiddleware --> App
    App --> ExcessEngine
    App --> AuditEngine
    App --> DBLayer
    DBLayer -->|Normal Execution| ProdDB
    DBLayer -.->|Test Suites Only| TestDB
```

---

## 4. Complete Project Directory Structure

```
FashionInventory/
├── .gitignore                                   # Workspace-level Git ignore rules
├── .oxlintrc.json                               # Oxlint configuration (correctness, react rules)
├── index.html                                   # Single-page HTML entry point
├── package.json                                 # Node dependencies, build & lint scripts
├── package-lock.json                            # Pinned npm dependency lockfile
├── postcss.config.js                            # PostCSS configuration for Tailwind
├── tailwind.config.js                           # Tailwind design theme, macOS colors & shadows
├── tsconfig.json                                # TypeScript base project configuration
├── tsconfig.app.json                            # Client source TypeScript compiler settings
├── tsconfig.node.json                           # Vite node tooling TypeScript compiler settings
├── vite.config.ts                               # Vite configuration with /api reverse proxy
├── README.md                                    # Introductory project documentation
│
├── backend/                                     # Python Flask REST API & Backend Services
│   ├── .env                                     # Backend configuration (MONGODB_URI, JWT keys)
│   ├── .env.example                             # Sanitized template for environment variables
│   ├── .gitignore                               # Backend virtualenv & bytecode ignore rules
│   ├── app.py                                   # Main Flask application (74 API endpoints, 7,268 lines)
│   ├── auth.py                                  # Authentication, PBKDF2 hashing, JWT & @require_auth
│   ├── db.py                                    # MongoDB Atlas client, indexes, health check
│   ├── excess_stock.py                          # Deterministic excess stock calculation engine
│   ├── import_dataset.py                        # Dataset ZIP ingestion & idempotent MongoDB seed script
│   ├── provision_admin.py                       # CLI initial Admin account provisioner
│   ├── requirements.txt                         # Python package dependencies
│   ├── README.md                                # Backend specific documentation
│   └── tests/                                   # Automated Test Suites (16 test files, 212 tests)
│       ├── test_auth_foundation.py              # JWT, PBKDF2, account lifecycle (12 tests)
│       ├── test_consistency_engine.py           # Integrity audit & repair engine (9 tests)
│       ├── test_core_compliance.py              # SKU registration & zero-stock retirement (8 tests)
│       ├── test_excess_stock.py                 # Excess stock formulas & filters (12 tests)
│       ├── test_goods_receipts.py               # Inward stock & PO delivery updates (20 tests)
│       ├── test_inventory_engine.py             # Atomic adjustments & negative stock guards (8 tests)
│       ├── test_po_to_gr_integration.py         # Purchase Order to Goods Receipt workflow (4 tests)
│       ├── test_purchase_orders.py              # Purchase Order lifecycle & calculations (16 tests)
│       ├── test_rbac_facility_scoping.py        # Multi-facility isolation & permissions (6 tests)
│       ├── test_stage3_e2e_workflow.py          # End-to-end multi-facility replenishment (6 tests)
│       ├── test_stock_engine.py                 # Stock reservations, deductions & dispatches (8 tests)
│       ├── test_supplier_invoices.py            # AP Invoices & 3-way matching (15 tests)
│       ├── test_supplier_module.py              # Supplier directory & GST validation (16 tests)
│       ├── test_supplier_payments.py            # Payments, balance updates & overdue flags (16 tests)
│       ├── test_supplier_return_credit_integration.py # Return dispatch & credit absorption (6 tests)
│       └── test_supplier_returns.py             # Supplier returns lifecycle & audit logs (50 tests)
│
└── src/                                         # Frontend React 19 Client Codebase
    ├── App.tsx                                  # App root component, view router, toast host
    ├── App.css                                  # Application layout styling overrides
    ├── index.css                                # Tailwind directives & macOS frosted styling
    ├── main.tsx                                 # React 19 DOM bootstrap mounting #root
    │
    ├── assets/                                  # Static media assets
    │   ├── hero.png                             # Fashion header artwork
    │   ├── react.svg                            # React logo
    │   └── vite.svg                             # Vite logo
    │
    ├── components/
    │   ├── common/
    │   │   └── ErrorBoundary.tsx                # Class error boundary preventing whole-tree unmount
    │   ├── mac/
    │   │   ├── InventoryCharts.tsx              # SVG category distribution & velocity charts
    │   │   ├── MacWindowHeader.tsx              # Window titlebar, facility switcher, search, profile
    │   │   ├── MetricCard.tsx                   # Glassmorphic KPI card with trend pills
    │   │   └── Sidebar.tsx                      # Collapsible macOS sidebar navigation
    │   ├── modals/
    │   │   ├── AddProductModal.tsx              # SKU catalog registration modal
    │   │   ├── AdjustStockModal.tsx             # Direct manual inventory adjustment modal
    │   │   ├── AuthModal.tsx                    # Profile inspection, facility scope, password change
    │   │   ├── ConsistencyAuditModal.tsx        # Real-time inventory audit & repair dialog
    │   │   ├── Modal.tsx                        # Accessible portal modal wrapper with ESC binding
    │   │   ├── NewRequestModal.tsx              # Retail replenishment request creation modal
    │   │   └── NewTransferModal.tsx             # Direct inter-facility freight transfer modal
    │   └── views/
    │       ├── AuthLoadingScreen.tsx            # Initial auth check splash screen with spinner
    │       ├── LoginView.tsx                    # Ultra-minimal centered login card (macOS style)
    │       ├── DashboardView.tsx                # Operations control center & radar
    │       ├── ProductsView.tsx                 # SKU catalog table/grid with filters
    │       ├── InventoryView.tsx                # Multi-facility stock matrix with quick adjust
    │       ├── StockRequestsView.tsx            # Store replenishment workflow management
    │       ├── TransfersView.tsx                # Inter-facility logistics & AWB tracking
    │       ├── LocationsView.tsx                # Facility network profiles & capacity utilization
    │       ├── TransactionHistoryView.tsx       # Immutable audit ledger with CSV download
    │       ├── UsersView.tsx                    # Admin user directory & account management
    │       ├── SuppliersView.tsx                # Supplier directory & GST validation
    │       ├── PurchaseOrdersView.tsx           # Procurement PO lifecycle & Receive Goods link
    │       ├── GoodsReceiptsView.tsx            # Inward stock receipt against approved POs
    │       ├── SupplierReturnsView.tsx          # Supplier return manifests & dispatch
    │       ├── SupplierInvoicesView.tsx         # AP Invoices, credit deduction & 3-way match
    │       ├── SupplierPaymentsView.tsx         # Payment recording & disbursement ledger
    │       └── SupplierFinancialSummaryView.tsx # Spend analytics & supplier ledger balances
    │
    ├── context/
    │   └── InventoryContext.tsx                 # Central state store, live caches, action dispatchers
    ├── data/
    │   └── mockData.ts                          # Fallback constants, initial categories & facilities
    ├── services/
    │   └── api.ts                               # Unified API client with dual fallback & JWT injection
    ├── types/
    │   └── inventory.ts                         # Complete TypeScript schema definitions
    └── utils/
        └── permissions.ts                       # Client-side RBAC & facility scoping rules
```

---

## 5. File & Folder Functional Mapping Table

| File / Folder Path | Architectural Role | Key Functions / Components | Interconnected Layers |
|:---|:---|:---|:---|
| `backend/app.py` | Primary WSGI Application Server | 74 REST endpoints, `validate_and_calculate_po_items`, `compute_invoice_payment_status`, `sync_low_stock`, `run_consistency_audit` | Connects `backend/auth.py`, `backend/db.py`, `backend/excess_stock.py` to MongoDB |
| `backend/auth.py` | Cryptographic Authentication & RBAC | `hash_password`, `verify_password`, `generate_access_token`, `decode_and_verify_token`, `require_auth`, `create_user_account` | Imported by `backend/app.py`, `backend/provision_admin.py`, and test suites |
| `backend/db.py` | MongoDB Connection & Index Manager | `get_database`, `get_mongo_client`, `check_database_health`, `ensure_*_indexes` | Connects Python backend to MongoDB Atlas cluster |
| `backend/excess_stock.py` | Mathematical Optimization Module | `calculate_excess_stock`, `enrich_inventory_item`, `evaluate_excess_stock_dataset` | Invoked by `/api/inventory/excess-stock` in `backend/app.py` |
| `backend/import_dataset.py` | Data Migration & Ingestion | `run_import`, `bulk_write` with `UpdateOne(..., upsert=True)` | Seeds 8 CSV datasets from ZIP archive into MongoDB |
| `backend/provision_admin.py` | Bootstrap Provisioning Script | `main`, parses CLI flags, invokes `auth.provision_initial_admin` | Standalone operational tool for setting up root admin account |
| `src/main.tsx` | Frontend DOM Bootstrap | Mounts `<App />` into document element `#root` | Entry point connecting `index.html` to React component tree |
| `src/App.tsx` | View Routing & Main Layout Container | `AppContent`, `MainLayout`, `renderActiveView`, floating toast host | Renders `Sidebar`, `MacWindowHeader`, `AuthModal`, and selected view |
| `src/context/InventoryContext.tsx` | React Central State Store | `InventoryProvider`, `useInventory`, session restoration, `login`, `logout`, CRUD handlers | Consumed by all views, modals, and header controls |
| `src/services/api.ts` | HTTP API Client | `request<T>`, `tokenStorage`, 77 typed API methods, dual URL fallback | Connects frontend React components to Flask backend API |
| `src/types/inventory.ts` | TypeScript Type Contracts | Interfaces for all 17 database entities, payloads, API responses | Imported by API client, Context, Views, and Modals |
| `src/utils/permissions.ts` | Client-Side RBAC Guard Engine | `canAdjustStock`, `canCreateStockRequest`, `canApproveRequest`, `canDispatchTransfer`, etc. | Dictates UI visibility, disabled states, and button locks |
| `src/components/views/LoginView.tsx` | Ultra-Minimal Login Interface | Form state, password visibility toggle, error alert, loading spinner | Triggers `useInventory().login` -> `api.login` |
| `src/components/mac/MacWindowHeader.tsx` | macOS Header Bar | Window controls, global facility switcher, search bar, profile badge | Controls global facility scoping in `InventoryContext` |
| `src/components/mac/Sidebar.tsx` | Responsive Collapsible Navigation | Navigation items grouped into 4 functional zones, active indicator | Dispatches `setActivePage` in `InventoryContext` |

---

## 6. Frontend Architecture Deep Dive

### 6.1 View Routing and State Flow
The application utilizes a single-page view router governed by `activePage: NavigationPage` inside `InventoryContext.tsx`. Rather than using heavy URL routers, it optimizes memory and state persistence across tabs:
- **Session Check (`isAuthChecking`):** Displays `AuthLoadingScreen.tsx` with animated macOS indicator.
- **Unauthenticated State (`!isAuthenticated`):** Renders dedicated `LoginView.tsx`.
- **Authenticated State:** Renders `MainLayout` wrapping `MacWindowHeader`, `Sidebar`, and `renderActiveView()`.

### 6.2 View Matrix (15 Primary Views)
1. **`DashboardView`:** Control center displaying 6 live KPI cards (Total SKUs, Stock on Hand, Low Stock SKUs, Pending Requests, Active Transfers, Total Valuation), SVG category distribution bar chart, 7-day movement velocity chart, capacity utilization gauges, low stock safety radar, and recent audit activity ledger.
2. **`ProductsView`:** Full SKU catalog with category filter pills (Tailoring, Knitwear, Outerwear, Trousers & Denim, Dresses, Footwear, Leather Goods), search input, Table vs. Card grid toggle, stock availability badge, and the "Register SKU" trigger modal.
3. **`InventoryView`:** Multi-facility stock matrix mapping SKUs across all 5 physical facilities with dynamic `+1` / `-1` quick adjustment controls, direct Stock Adjustment Modal, real-time CSV export, and safe zero-stock record retirement.
4. **`StockRequestsView`:** Central replenishment request queue showing priority badges (`URGENT`, `HIGH`, `NORMAL`, `LOW`), approval status pills, and contextual workflow action buttons:
   - *Store Manager:* "New Request" button.
   - *Warehouse Manager / Admin:* "Approve", "Reject", "Dispatch" buttons with modal confirmations.
5. **`TransfersView`:** Freight logistics tracker displaying carrier airway bill (AWB) numbers, vehicle tags, origin/destination facilities, and 4-step visual progress stepper (`Manifest Draft` → `Dispatched` → `In Transit` → `Received & Stocked`), featuring the "Confirm Receipt" action.
6. **`LocationsView`:** Directory of all 5 physical network facilities (1 Central Distribution Center, 3 Boutiques, 1 Logistics Outlet Hub) displaying facility managers, full addresses, contact phones, and real-time volumetric capacity utilization gauges with a 1-click "Scope Dashboard" action.
7. **`TransactionHistoryView`:** Immutable audit ledger displaying all inventory movement transactions (`RECEIPT`, `ADJUSTMENT`, `TRANSFER_IN`, `TRANSFER_OUT`, `SUPPLIER_RETURN`), with type filtering, search, and a direct client-side CSV download generator.
8. **`UsersView`:** Administrator control panel displaying user accounts, role badges, facility restrictions, active/suspended status toggles, user account registration modal, and administrative password reset triggers.
9. **`SuppliersView`:** Master supplier directory showing GSTIN numbers, contact details, active status toggles, registration modal with real-time regex GST validation, and deep-link shortcuts to create Purchase Orders and Returns.
10. **`PurchaseOrdersView`:** Procurement purchase order manager showing Draft, Pending Approval, Approved, Partially Received, and Received orders with line item breakdowns, tax calculations, approval/rejection workflows, and the 1-click "Receive Goods" integration button.
11. **`GoodsReceiptsView`:** Inward stock receiving dock displaying eligible POs, outstanding balance calculations, partial receipt entry, auto-fill outstanding buttons, and receipt history audit sheets.
12. **`SupplierReturnsView`:** Vendor return manifest console supporting Defective, Excess, and Seasonal returns, approval workflows, carrier tracking, physical dispatch stock deduction, and automatic credit note generation.
13. **`SupplierInvoicesView`:** Accounts Payable invoice tracking featuring 3-way matching, credit note absorption from pending supplier credits, payment status indicators (`Pending`, `Partially Paid`, `Paid`, `Overdue`), and invoice creation.
14. **`SupplierPaymentsView`:** Cash disbursement ledger allowing recording payments against open invoices, computing remaining balances, and preventing overpayment.
15. **`SupplierFinancialSummaryView`:** Financial intelligence overview showing gross spend per supplier, total invoice amounts, paid amounts, outstanding payables, and return credits breakdown.

---

## 7. Backend Architecture Deep Dive

### 7.1 Flask Application Lifecycle & Modularity
- Initialized in `backend/app.py` via `app = Flask(__name__)`.
- Cross-Origin Resource Sharing configured via `CORS(app, resources={r"/api/*": {"origins": "*"}})`.
- Environment loading hardened via relative directory resolution (`os.path.join(os.path.dirname(__file__), ".env")`).
- Native JSON serialization helper functions (`sanitize_doc`, `sanitize_docs`) ensure MongoDB `ObjectId` instances are cleanly converted to string representations.

### 7.2 Complete Database Collections & Relationships
MongoDB database `fashion_inventory` encapsulates 17 distinct collections:

```mermaid
erDiagram
    LOCATIONS ||--o{ INVENTORY : "hosts stock"
    PRODUCTS ||--o{ INVENTORY : "variant allocation"
    LOCATIONS ||--o{ STOCK_REQUESTS : "origin & destination"
    PRODUCTS ||--o{ STOCK_REQUESTS : "requested SKU"
    STOCK_REQUESTS ||--o| RESERVATIONS : "locks warehouse stock"
    STOCK_REQUESTS ||--o| TRANSFERS : "freight manifest"
    INVENTORY ||--o{ TRANSACTIONS : "audit event"
    USERS ||--o{ TRANSACTIONS : "performer"
    USERS ||--o{ STOCK_REQUESTS : "requester / approver"
    SUPPLIERS ||--o{ PURCHASE_ORDERS : "vendor"
    LOCATIONS ||--o{ PURCHASE_ORDERS : "destination warehouse"
    PURCHASE_ORDERS ||--o{ GOODS_RECEIPTS : "inward deliveries"
    GOODS_RECEIPTS ||--o{ INVENTORY : "increments QOH"
    PURCHASE_ORDERS ||--o{ SUPPLIER_INVOICES : "billed order"
    SUPPLIER_INVOICES ||--o{ SUPPLIER_PAYMENTS : "settlement"
    SUPPLIERS ||--o{ SUPPLIER_RETURNS : "vendor return"
    SUPPLIER_RETURNS ||--o| SUPPLIER_CREDITS : "credit note"
    SUPPLIER_CREDITS ||--o| SUPPLIER_INVOICES : "absorbed credit"
    SUPPLIER_RETURNS ||--o{ SUPPLIER_RETURN_AUDITS : "status lifecycle"
    INVENTORY ||--o| LOW_STOCK : "sync cache"
```

---

## 8. Authentication & RBAC Architecture

### 8.1 Authentication Specifications
- **Algorithm:** PBKDF2 with SHA-256 password hashing; HS256 for signed JWT tokens.
- **Token Claims:** `sub` (user_id), `username`, `role`, `facility_id`, `full_name`, `iat`, `exp`, `jti`.
- **Token Lifetime:** Default 24 hours (`JWT_EXPIRATION_HOURS`).
- **Client Storage:** `localStorage.getItem('atelier_auth_token')` and `localStorage.getItem('atelier_auth_user')`.
- **Request Header:** Injected as standard `Authorization: Bearer <token>` on all API requests.

### 8.2 Role-Permission Matrix

| Functional Capability | Admin | Warehouse Manager | Store Manager | Store Staff |
|:---|:---:|:---:|:---:|:---:|
| **View Dashboard & Catalog** | Yes (Global) | Yes (Global) | Yes (Global) | Yes (Global) |
| **Direct Stock Adjustment** | Yes | Yes (Assigned Facility) | Yes (Assigned Store) | No |
| **Retire Zero-Stock SKU** | Yes | Yes (Assigned Facility) | No | No |
| **Create Stock Request** | Yes | No | Yes (Assigned Store) | No |
| **Approve Stock Request** | Yes | Yes (Source Warehouse) | No | No |
| **Dispatch Stock Request** | Yes | Yes (Source Warehouse) | No | No |
| **Receive Stock Transfer** | Yes | Yes (Destination) | Yes (Destination Store) | No |
| **Manage Users & Reset Pwd** | Yes | No | No | No |
| **Manage Suppliers** | Yes | Yes | No | No |
| **Create/Approve POs** | Yes | Yes | No | No |
| **Receive Goods (GRN)** | Yes | Yes (Assigned Warehouse) | No | No |
| **Manage Vendor Returns** | Yes | Yes (Assigned Warehouse) | No | No |
| **Manage AP Invoices & Pay** | Yes | Yes | No | No |
| **Run Consistency Audit** | Yes | Yes | Yes | No |
| **Execute Consistency Repair**| Yes | Yes (Assigned Facility) | No | No |

---

## 9. Inventory Mathematics & Concurrency Guard Rails

### 9.1 Atomic Negative Stock Prevention
All direct deductions and dispatches use MongoDB atomic operators with precondition expressions:
```python
db.inventory.update_one(
    {
        "sku": sku,
        "location_id": location_id,
        "quantity_on_hand": {"$gte": quantity_to_deduct}
    },
    {
        "$inc": {"quantity_on_hand": -quantity_to_deduct},
        "$set": {"last_updated": now_iso}
    }
)
```
If `quantity_on_hand` is insufficient, the document match count is 0, halting the operation and returning `409 Conflict` or `400 Bad Request`.

### 9.2 Stock Allocation & Reservation Math
- When a Store replenishment request is approved for quantity $Q$:
  $$\text{Available} = \text{Quantity On Hand (QOH)} - \text{Reserved Quantity}$$
  $$\text{Precondition: } \text{Available} \ge Q$$
- On Approval: $\text{Reserved Quantity} \leftarrow \text{Reserved Quantity} + Q$
- On Dispatch: $\text{QOH} \leftarrow \text{QOH} - Q$, and $\text{Reserved Quantity} \leftarrow \text{Reserved Quantity} - Q$
- On Destination Receipt: $\text{QOH}_{\text{destination}} \leftarrow \text{QOH}_{\text{destination}} + Q$

### 9.3 Excess Stock Calculation Engine (`excess_stock.py`)
- Multiplier: $\kappa = 2.5$
- Fallback Reorder Level: $R = 10$ if missing or $\le 0$.
- Excess Threshold: $T = \lceil R \times \kappa \rceil$
- Excess Quantity: $E = \max(0, \text{QOH} - T)$ if $\text{QOH} > T$ else 0
- Physical Available: $A = \max(0, \text{QOH} - \text{Reserved})$
- Transferable Excess: $E_{\text{transferable}} = \min(E, A)$

---

## 10. Verification, Tests, and Build Status

- **Automated Test Discovery:** 16 test files containing **212 automated tests** in `backend/tests/`.
- **Direct Test Executions in Session:**
  - `test_excess_stock.py`: 12/12 Passed (12.15s)
  - `test_core_compliance.py`: 8/8 Passed (20.45s)
  - `test_auth_foundation.py`: 12/12 Passed (23.45s)
  - `test_stock_engine.py`: 8/8 Passed (69.80s)
  - **Session Total Executed:** **40 tests executed, 40 passed, 0 failed, 0 errors**.
- **Static Analysis (`oxlint`):** Executed across 39 client files with 116 rules: **0 errors**, 105 minor warnings (unused imports/variables).
- **TypeScript Typecheck (`npx tsc -b`):** **0 errors**.
- **Frontend Production Build (`npm run build`):** **1,986 modules transformed cleanly**, generating `dist/index.html`, `dist/assets/index-DUBGcf8s.css` (52.93 kB), and `dist/assets/index-BXE1bduo.js` (720.63 kB).
- **Production Database Safety:** 100% verified intact. Zero records altered in `fashion_inventory`. Root admin `USR0001` preserved.
