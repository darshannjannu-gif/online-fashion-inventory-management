# AI Assistant Technical Handover & System Onboarding Document

**Project:** Online Fashion Inventory & Warehouse Management System  
**Current Application Name:** Didoxx Inventory (Internal identifier: `AtelierIMS`, Academic Attribution: `Team 9`)  
**Workspace Root:** `F:\final notes\FashionInventory`  
**Target Audience:** AI Assistants, Senior Engineers, and System Architects continuing development or debugging this repository.  
**Date of Handover:** November 23, 2026  

> [!IMPORTANT]
> **READ THIS BEFORE MAKING ANY CHANGES:**  
> This file is the primary single source of truth for the Didoxx Inventory project. You do not need to scan the entire 7,000+ line repository to understand how this application works. Every key architectural pattern, folder location, API endpoint, database collection, business rule, and production database safeguard is documented here.

---

## 1. Exact Project Purpose & Domain

Didoxx Inventory is a complete multi-echelon fashion retail inventory and warehouse logistics management system. It models the real-world operational flows of a high-end fashion brand operating:
1. **Upstream Supply Chain:** Managing apparel suppliers, validating GSTIN numbers, raising bulk Purchase Orders (`PO`), receiving physical inventory at the Central Distribution Center (`CDC Alpha` / `WH01`) via Goods Receipts (`GRN`), managing Accounts Payable Invoices, processing cash disbursements, and handling vendor returns with automated credit notes.
2. **Central Warehousing & Logistics:** Multi-facility inventory matrix across 5 physical locations (Central Warehouse, Manhattan Flagship, SoHo Gallery, Paramus Outlet, and South Bay Promenade), computing safety reorder thresholds, identifying excess stock, generating inter-facility transfer manifests (`TRF`), and carrier AWB freight tracking.
3. **Downstream Store Replenishment:** Retail store managers request stock (`REQ`), warehouse managers approve and lock stock (`RSV`), warehouse dispatches goods, retail stores receive and verify arrivals, and staff record inventory cycle-count adjustments.
4. **Data Integrity & Governance:** Strict server-side prevention of negative stock, over-receipts, or duplicate approvals, backed by an immutable transaction ledger (`TXN`) and a 1-click Consistency Audit & Repair engine.

---

## 2. Technology Stack & Key Dependencies

| Component | Technology | Exact Version | Purpose in Project |
|:---|:---|:---|:---|
| **Frontend Framework** | React | `19.3.1` | Modern concurrent component model, clean state rendering |
| **Language** | TypeScript | `~7.0.2` | Strict end-to-end type safety for models, payloads, and APIs |
| **Build Tool & Proxy** | Vite | `8.3.5` | Instant HMR, `/api` proxy routing to Flask backend |
| **Styling & CSS** | Tailwind CSS | `3.4.19` | macOS-inspired warm-white glassmorphic palette (`#F5F5F7`, `#FBFBFD`) |
| **Icons** | Lucide React | `^1.63.0` | Lightweight SVG icons for dashboard and actions |
| **Linter** | Oxlint | `^1.89.0` | Fast Rust-based code and correctness linter |
| **Backend Web Server**| Python Flask | `>=3.0.0` | Modular RESTful JSON API server (74 endpoints in `backend/app.py`) |
| **Database Driver** | PyMongo | `>=4.6.0` | High-throughput, thread-safe MongoDB driver with atomic operators |
| **Auth & Cryptography**| PyJWT & Werkzeug | `>=2.8.0`, `>=3.0.0` | Signed HS256 JWT tokens + PBKDF2-SHA256 salted password hashing |
| **Configuration** | python-dotenv | `>=1.0.0` | Path-aware environment variable loader (`backend/.env`) |
| **Cloud Database** | MongoDB Atlas | Cluster 7.0/8.0 | Document database hosting `fashion_inventory` (17 collections) |

---

## 3. High-Level Folder Structure & Key Files

```
FashionInventory/
├── backend/                                     # Python Flask Server & Services
│   ├── .env                                     # Environment variables (MONGODB_URI, JWT keys)
│   ├── app.py                                   # Main Flask server (74 REST endpoints, 7,268 lines)
│   ├── auth.py                                  # Auth logic: PBKDF2 hashing, JWT signing, @require_auth
│   ├── db.py                                    # MongoDB client, connection ping, index creation
│   ├── excess_stock.py                          # Deterministic excess stock calculation formulas
│   ├── import_dataset.py                        # ZIP dataset ingestion & idempotent MongoDB seed script
│   ├── provision_admin.py                       # CLI script to bootstrap root administrator account
│   ├── requirements.txt                         # Python backend dependencies
│   └── tests/                                   # 16 test files (212 automated tests)
│       └── test_*.py                            # Every test file enforces 'fashion_inventory_test'
│
├── src/                                         # React 19 Frontend Codebase
│   ├── App.tsx                                  # Application root, view switcher, floating toast host
│   ├── index.css                                # Tailwind directives & macOS backdrop-blur styling
│   ├── main.tsx                                 # React DOM bootstrap mounting #root
│   ├── components/
│   │   ├── common/ErrorBoundary.tsx             # Global React ErrorBoundary catching render crashes
│   │   ├── mac/                                 # macOS aesthetics (Header, Collapsible Sidebar, Charts)
│   │   ├── modals/                              # Portaled action dialogs (Auth, AddProduct, AdjustStock, etc.)
│   │   └── views/                               # 15 distinct functional views (Dashboard, Products, etc.)
│   ├── context/InventoryContext.tsx             # Central state store (Auth, Live Data, Scoping, Handlers)
│   ├── services/api.ts                          # Unified API client with dual URL fallback & JWT injection
│   ├── types/inventory.ts                       # Complete TypeScript schemas for all 17 database entities
│   └── utils/permissions.ts                     # Client-side RBAC & facility scoping rules
│
├── vite.config.ts                               # Vite configuration with /api reverse proxy to Flask
├── package.json                                 # Scripts: dev, build, lint, preview
└── tailwind.config.js                           # Custom colors, shadows, and glassmorphic utilities
```

---

## 4. Frontend Architecture & State Management

### 4.1 State Management Pattern
The entire frontend state is held inside `src/context/InventoryContext.tsx`. There is no Redux or Zustand. The context provides:
- **Authentication State:** `currentUser: AuthUser | null`, `isAuthenticated: boolean`, `isAuthChecking: boolean`, `login()`, `logout()`.
- **Global Scoping:** `selectedLocationId: string` (`'all'`, `'WH01'`, `'ST01'`, etc.). When changed in the top header, `loadBackendData(selectedLocationId)` re-queries Flask and scopes all metrics and data.
- **View Navigation:** `activePage: NavigationPage` (`'dashboard'`, `'products'`, `'inventory'`, `'requests'`, `'transfers'`, `'suppliers'`, `'purchase_orders'`, `'goods_receipts'`, `'supplier_returns'`, `'supplier_invoices'`, `'supplier_payments'`, `'financial_summary'`, `'locations'`, `'history'`, `'users'`).
- **Live Collections & Caches:** `locations`, `products`, `requests`, `transfers`, `transactions`, `lowStockItems`, `dashboardData`, `matrixData`.
- **Action Handlers:** `addProduct()`, `adjustStock()`, `deleteInventoryRecord()`, `createStockRequest()`, `approveStockRequest()`, `rejectStockRequest()`, `dispatchStockRequest()`, `receiveTransfer()`, `runConsistencyAudit()`, `repairConsistency()`.

### 4.2 API Client & Dual Fallback Strategy (`src/services/api.ts`)
The API client features automatic dual-route fallback and token injection:
1. First attempts the standard relative path via Vite dev proxy: `fetch('/api' + endpoint)`.
2. If the proxy fails with network error, abort, or 404, it immediately falls back to direct connection: `fetch('http://127.0.0.1:5000/api' + endpoint)`.
3. If `localStorage.getItem('atelier_auth_token')` exists, it automatically sets `Authorization: Bearer <token>`.
4. If an endpoint returns 401 Unauthorized, it purges credentials and resets `currentUser` to force re-login.

---

## 5. Backend Architecture & Authentication Pipeline

### 5.1 Flask Initialization & Route Pattern
In `backend/app.py`:
- Routes follow standard REST patterns under `/api/*`.
- Standard decorators:
  ```python
  @app.route("/api/inventory/adjust", methods=["POST"])
  @require_auth(allowed_roles=["Admin", "Warehouse Manager", "Store Manager"])
  def adjust_inventory():
      # Current verified user is accessible via g.current_user
  ```

### 5.2 Authentication & Security Model (`backend/auth.py`)
1. **Password Hashing:** `werkzeug.security.generate_password_hash(password, method="pbkdf2:sha256")`. Salt is automatic and cryptographically random.
2. **Access Tokens:** Signed with HMAC-SHA256 (`HS256`) using `JWT_SECRET_KEY` from `.env`. Default expiration is 24 hours (`exp`).
3. **Claims:** `sub` (user_id), `username`, `role`, `facility_id`, `full_name`, `iat`, `exp`, `jti`.
4. **Middleware (`@require_auth`):**
   - Extracts Bearer token from `Authorization` header.
   - Decodes and verifies token signature and expiration.
   - Queries `db.users.find_one({"user_id": payload["sub"]})`.
   - Checks `user["status"] == "Active"`. Suspended accounts are immediately blocked with HTTP 403.
   - Enforces `allowed_roles`.
   - Enforces `facility_id` matching when `require_facility_match=True`.

---

## 6. Database Architecture (All 17 Collections)

Database: `fashion_inventory` (Test: `fashion_inventory_test`)

1. **`users`:** Staff credentials, role, facility assignment, and account status.
2. **`locations`:** Facilities (1 Central Distribution Center, 3 Boutiques, 1 Logistics Outlet Hub).
3. **`products`:** SKU variants, color, size, category, brand, style code, prices.
4. **`inventory`:** Live stock per SKU per facility (`quantity_on_hand`, `reserved_quantity`, `reorder_level`).
5. **`stock_requests`:** Store replenishment orders (`PENDING`, `APPROVED`, `REJECTED`, `DISPATCHED`, `RECEIVED`).
6. **`reservations`:** Stock reserved for approved requests to prevent double-allocation.
7. **`transfers`:** Physical freight transfer manifests and carrier tracking.
8. **`transactions`:** Immutable audit ledger of all stock movements (`RECEIPT`, `ADJUSTMENT`, `TRANSFER_IN`, `TRANSFER_OUT`, `INBOUND_RECEIPT`, `SUPPLIER_RETURN`).
9. **`low_stock`:** Fast-lookup cache of SKUs where $\text{QOH} \le \text{reorder\_level}$.
10. **`suppliers`:** Vendor directory, contact details, and Indian GSTIN numbers.
11. **`purchase_orders`:** Upstream purchase orders to suppliers (`Draft`, `Pending Approval`, `Approved`, `Partially Received`, `Received`, `Rejected`, `Cancelled`).
12. **`goods_receipts`:** Inward warehouse receiving notes (GRN) linked to POs.
13. **`supplier_invoices`:** Accounts payable invoices matching PO/GRN with credit note deductions.
14. **`supplier_payments`:** Cash disbursements recorded against supplier invoices.
15. **`supplier_credits`:** Credit notes automatically created upon vendor return dispatch.
16. **`supplier_returns`:** Return manifests to vendors for defective or excess stock.
17. **`supplier_return_audits`:** Audit trail logging every status transition of vendor returns.

---

## 7. Critical Business Rules & Mathematical Invariants

### 7.1 Negative Stock Prevention
All inventory reductions (manual adjustments, transfer dispatches, vendor return dispatches) must use MongoDB preconditions:
```python
db.inventory.update_one(
    {"sku": sku, "location_id": loc_id, "quantity_on_hand": {"$gte": deduction_qty}},
    {"$inc": {"quantity_on_hand": -deduction_qty}}
)
```
If matched count is 0, the transaction aborts and returns HTTP 400 or 409.

### 7.2 Store Replenishment Reservation Flow
1. Store creates request for quantity $Q$ (`status = "PENDING"`).
2. Warehouse manager approves request:
   - Check available stock: $\text{Available} = \text{QOH} - \text{Reserved Quantity} \ge Q$.
   - Atomically increment $\text{Reserved Quantity} \leftarrow \text{Reserved Quantity} + Q$.
   - Create reservation record in `db.reservations`.
   - Update request `status = "APPROVED"`.
   - Physical QOH is **NOT** deducted yet.
3. Warehouse manager dispatches transfer:
   - Atomically deduct both: $\text{QOH} \leftarrow \text{QOH} - Q$ and $\text{Reserved Quantity} \leftarrow \text{Reserved Quantity} - Q$.
   - Create transfer record in `db.transfers` (`status = "DISPATCHED"`).
   - Log `TRANSFER_OUT` in `db.transactions`.
4. Store manager confirms receipt:
   - Increment destination store stock: $\text{QOH}_{\text{store}} \leftarrow \text{QOH}_{\text{store}} + Q$.
   - Transfer transitions to `"RECEIVED"`.
   - Log `TRANSFER_IN` in `db.transactions`.

### 7.3 Purchase Order to Goods Receipt Flow
- Goods receipts can only be processed against Purchase Orders in `Approved` or `Partially Received` status.
- Received quantity per line cannot exceed $\text{Ordered Qty} - \text{Previously Received Qty}$.
- Confirming receipt increments destination warehouse QOH and updates PO received quantities.

### 7.4 Supplier Return to Credit Note Integration
- Returns transition: `Draft` $\rightarrow$ `Pending Approval` $\rightarrow$ `Approved` $\rightarrow$ `Dispatched`.
- Physical stock is **only deducted upon Dispatch**.
- Dispatching a return atomically deducts warehouse QOH, creates a Credit Note in `db.supplier_credits`, and either links it to an existing unpaid invoice (reducing outstanding balance) or marks it `Unallocated` for future invoices.

---

## 8. Role-Based Access Control (RBAC) Summary

| Feature / Action | Admin | Warehouse Manager | Store Manager | Store Staff |
|:---|:---:|:---:|:---:|:---:|
| **All Facility Visibility** | Yes | Yes (Read) | Read Only | Read Only |
| **Direct Stock Adjustment** | Yes | Assigned WH | Assigned Store | No |
| **Create Replenishment Request** | Yes | No | Assigned Store | No |
| **Approve / Dispatch Request** | Yes | Sourced WH | No | No |
| **Receive Transfer** | Yes | Assigned WH | Assigned Store | No |
| **Manage Users & Reset Pwd** | Yes | No | No | No |
| **Manage Suppliers & POs** | Yes | Yes | No | No |
| **Receive Goods (GRN)** | Yes | Assigned WH | No | No |
| **Supplier Returns & Dispatch** | Yes | Assigned WH | No | No |
| **Supplier Invoices & Payments** | Yes | Yes | No | No |
| **Consistency Audit & Repair** | Full | Audit + Repair (WH) | Audit Only | No |

---

## 9. How to Run the Project (Windows PowerShell)

### Step 1: Prerequisites
- Node.js (v18+ recommended)
- Python (v3.10+ recommended)
- Active MongoDB Atlas cluster connection string

### Step 2: Backend Setup & Launch
Open Windows PowerShell:
```powershell
cd "F:\final notes\FashionInventory\backend"

# Activate the existing virtual environment:
.\venv\Scripts\Activate.ps1

# Verify dependencies (if needed):
pip install -r requirements.txt

# Start the Flask API server (runs on http://127.0.0.1:5000):
python app.py
```

### Step 3: Frontend Setup & Launch
Open a second Windows PowerShell terminal:
```powershell
cd "F:\final notes\FashionInventory"

# Start the Vite development server (runs on http://localhost:5173):
npm run dev
```

### Step 4: Verification
- Open `http://localhost:5173` in your browser.
- Health check endpoint: `http://127.0.0.1:5000/api/health`
- Initial Admin credentials: Root user `admin` (Provisioned in `db.users`).

---

## 10. Production Database Safety Protocol

> [!CAUTION]
> **STRICT SAFETY RULE:**  
> 1. NEVER run automated tests against the production database `fashion_inventory`.
> 2. ALL tests MUST use `fashion_inventory_test` by setting `os.environ["MONGODB_DB"] = "fashion_inventory_test"`.
> 3. Never execute destructive drop or bulk delete operations against the database.
> 4. Never overwrite or delete root admin `USR0001`.
> 5. Never commit plaintext passwords, JWT secret keys, or MongoDB Atlas URIs to git. Always use `.env` with `[REDACTED]` in documentation.

---

## 11. Important Files to Inspect Before Modifying Code

Before making any changes, inspect these core files:
1. `backend/app.py`: Contains all 74 endpoint route definitions and business logic.
2. `backend/auth.py`: Token generation, validation, and `@require_auth` decorator.
3. `src/services/api.ts`: Frontend API methods and dual-route fallback logic.
4. `src/context/InventoryContext.tsx`: Frontend state store and live data handlers.
5. `src/utils/permissions.ts`: Client-side RBAC checks governing button visibility.
6. `src/types/inventory.ts`: TypeScript type definitions matching backend models.
