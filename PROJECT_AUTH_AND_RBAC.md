# Didoxx Inventory (AtelierIMS) — Authentication & Role-Based Access Control (RBAC) Specification

**Application Name:** Didoxx Inventory (AtelierIMS, Team 9)  
**Security Architecture:** PBKDF2-SHA256 Cryptographic Hashing + Signed Expiring JWTs (HS256) + Server-Side RBAC & Facility Scoping Middleware  
**Date:** November 23, 2026  

---

## 1. Step-by-Step Authentication Lifecycle

### Step 1: User Opens the Application
When the user visits `http://localhost:5173`:
1. `src/App.tsx` mounts `<InventoryProvider>` and `<AppContent>`.
2. `InventoryContext.tsx` checks `tokenStorage.getToken()`.
3. If no token exists in `localStorage`:
   - `isAuthChecking` becomes `false`.
   - `isAuthenticated` is `false`.
   - `AppContent` immediately renders `src/components/views/LoginView.tsx` (an ultra-minimal centered login card).
4. If a token exists in `localStorage`:
   - `isAuthChecking` is set to `true`.
   - `AppContent` displays `src/components/views/AuthLoadingScreen.tsx` (macOS-style spinner) while validating the session via `api.getMe()`.

### Step 2: User Submits Login Credentials
1. In `LoginView.tsx`, the user enters username and password.
2. Clicking "Sign In" calls `useInventory().login(username, password)`.
3. This triggers `api.login({ username, password })`, executing a `POST /api/auth/login` request.

### Step 3: Server-Side Credential Verification
1. Flask handler `auth_login()` in `backend/app.py`:
   - Normalizes username: `username.strip().lower()`.
   - Queries `db.users.find_one({"username": username})`.
   - If user is not found, returns `401 Unauthorized` (`"Invalid username or password."`).
   - If account status is not `"Active"` (e.g. `"Suspended"` or `"Inactive"`), returns `403 Forbidden` (`"User account is suspended or inactive."`).
2. Compares plain password with stored hash via `verify_password(plain_password, user["password_hash"])`.
3. If password does not match, returns `401 Unauthorized`.

### Step 4: Password Storage & Cryptographic Hashing
- Stored in `db.users.password_hash`.
- Generated via `werkzeug.security.generate_password_hash(plain_password, method="pbkdf2:sha256")`.
- Enforces minimum 8 characters.
- Uses PBKDF2 with SHA-256 and a random 16-byte cryptographic salt. No plaintext passwords or reversible ciphers are ever stored.

### Step 5: JWT Generation
Upon successful verification:
- Generates a signed JSON Web Token via `generate_access_token(user)`.
- **Algorithm:** `HS256` (HMAC SHA-256).
- **Key:** `JWT_SECRET_KEY` from `backend/.env` (falls back to process-level ephemeral secret if unset).
- **Payload Claims:**
  ```json
  {
    "sub": "USR0001",
    "username": "admin",
    "role": "Admin",
    "facility_id": "all",
    "full_name": "Team 9 System Administrator",
    "iat": 1795412400,
    "exp": 1795498800,
    "jti": "d8f1e6a92b3c4d5e"
  }
  ```
- **Expiration:** Set to 24 hours (`JWT_EXPIRATION_HOURS = 24`).

### Step 6: Client-Side Token Storage
- The frontend receives the JWT and sanitized user object.
- Stored in browser `localStorage`:
  - `localStorage.setItem('atelier_auth_token', token)`
  - `localStorage.setItem('atelier_auth_user', JSON.stringify(user))`
- `InventoryContext` updates: `currentUser = user`, `isAuthenticated = true`.
- UI transitions smoothly to `MainLayout`.

### Step 7: Authenticated API Requests
All subsequent requests via `src/services/api.ts` extract the token via `tokenStorage.getToken()` and attach the authorization header:
```http
GET /api/inventory HTTP/1.1
Host: 127.0.0.1:5000
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
Accept: application/json
```

### Step 8: Server-Side Request Authorization & Decorator
Protected Flask routes are decorated with `@require_auth(allowed_roles=[...], require_facility_match=...)`:
1. Extracts Bearer token from `Authorization` header. If missing, aborts with `401 Unauthorized`.
2. Decodes and verifies token signature and expiry via `PyJWT`.
3. Verifies that the user still exists in `db.users` and is `"Active"`.
4. Checks role authorization: if `allowed_roles` is defined and `user.role` is not present, aborts with `403 Forbidden`.
5. Enforces facility scoping: if `require_facility_match=True` and `user.facility_id != "all"` and `user.role != "Admin"`, ensures target facility matches `user.facility_id`.
6. Sets `g.current_user = sanitize_user(user)` on the request context.

### Step 9: Token Expiration Handling
If `exp` timestamp has passed:
1. `PyJWT` raises `jwt.ExpiredSignatureError`.
2. Flask returns `401 Unauthorized` with message: `"Authentication token has expired. Please log in again."`.
3. Frontend API client catches the 401 error:
   - Clears `tokenStorage.clear()`.
   - Resets `currentUser = null`.
   - UI automatically resets to `LoginView.tsx`.

### Step 10: Logout Flow
When user clicks "Sign Out":
1. `useInventory().logout()` is called.
2. Clears `atelier_auth_token` and `atelier_auth_user` from `localStorage`.
3. Resets `currentUser` state to `null`.
4. Resets `activePage` to `'dashboard'`.
5. Displays toast notification: `"Signed out successfully."`.
6. UI immediately switches to `LoginView.tsx`.

---

## 2. Implemented Roles & Scope of Authority

The system enforces four distinct enterprise roles across both backend middleware and client-side UI permissions:

### 1. Platform Administrator (`Admin`)
- **Facility Scope:** Global (`facility_id: "all"`).
- **Permissions:**
  - Full system oversight and access to all 15 views and 74 API endpoints.
  - Can register new SKUs and retire zero-stock records.
  - Can perform stock adjustments at any warehouse or boutique.
  - Can create, approve, reject, and dispatch stock replenishment requests.
  - Can receive stock transfers at any facility.
  - Complete user management: create accounts, change status, reset passwords.
  - Full supply chain management: Suppliers, Purchase Orders, Goods Receipts, Returns, Invoices, Payments, and Credits.
  - Can run consistency audits and execute automated database repairs.

### 2. Warehouse Manager (`Warehouse Manager`)
- **Facility Scope:** Specific warehouse (e.g. `WH01` Central Distribution Center) or `all`.
- **Permissions:**
  - Can adjust inventory and retire zero-stock records at their assigned warehouse.
  - Can approve or reject store replenishment requests sourced from their warehouse.
  - Can dispatch transfer manifests and assign logistics carriers.
  - Full supply chain management: Register suppliers, create/submit/approve purchase orders, receive inward goods (GRN), and dispatch vendor returns.
  - Can record supplier invoices and payments.
  - Can run consistency audits and execute repairs within their warehouse scope.
  - **Cannot:** Manage employee user accounts or reset passwords. Cannot request store replenishment.

### 3. Store Manager (`Store Manager`)
- **Facility Scope:** Specific retail boutique (e.g. `ST01`, `ST02`, `ST03`).
- **Permissions:**
  - Can view inventory matrix, catalog, transfers, and transactions.
  - Can adjust stock for local boutique inventory.
  - Can create replenishment requests directed to Central Supply.
  - Can confirm receipt of incoming transfers at their retail store.
  - Can run read-only consistency audits.
  - **Cannot:** Approve or reject replenishment requests. Cannot dispatch warehouse transfers. Cannot access upstream supplier procurement, purchase orders, goods receipts, or vendor returns. Cannot manage user accounts or execute repairs.

### 4. Store Staff (`Store Staff`)
- **Facility Scope:** Specific retail boutique.
- **Permissions:**
  - Read-only access to Dashboard KPIs, Products Catalog, Multi-facility Stock Matrix, and Excess Stock analysis.
  - **Cannot:** Perform stock adjustments, create or approve stock requests, receive transfers, manage suppliers, POs, invoices, or users.

---

## 3. Comprehensive Role-Permission Matrix

| Functional Capability | Admin | Warehouse Manager | Store Manager | Store Staff | Verified Source Code Location |
|:---|:---:|:---:|:---:|:---:|:---|
| **View Dashboard & Catalog** | All Facilities | All Facilities | All Facilities | All Facilities | `app.py` (`get_dashboard_summary`, `get_products`) |
| **Adjust Stock** | All Facilities | Assigned Warehouse | Assigned Store | Blocked | `app.py:adjust_inventory`, `permissions.ts:canAdjustStock` |
| **Retire Zero-Stock Record** | All Facilities | Assigned Warehouse | Blocked | Blocked | `app.py:delete_inventory_record`, `permissions.ts:canDeleteInventoryRecord` |
| **Create Replenishment Request** | Yes | Blocked | Assigned Store | Blocked | `app.py:create_stock_request`, `permissions.ts:canCreateStockRequest` |
| **Approve / Reject Request** | Yes | Sourced Warehouse | Blocked | Blocked | `app.py:approve_stock_request`, `permissions.ts:canApproveRequest` |
| **Dispatch Transfer Manifest** | Yes | Sourced Warehouse | Blocked | Blocked | `app.py:dispatch_stock_request`, `permissions.ts:canDispatchTransfer` |
| **Confirm Transfer Receipt** | Yes | Destination WH | Destination Store | Blocked | `app.py:receive_transfer`, `permissions.ts:canReceiveTransfer` |
| **Create / Manage Users** | Yes | Blocked | Blocked | Blocked | `app.py:auth_create_user`, `permissions.ts:canManageUsers` |
| **Reset User Passwords** | Yes | Blocked | Blocked | Blocked | `app.py:auth_admin_reset_password`, `permissions.ts:canManageUsers` |
| **Register / Edit Suppliers** | Yes | Yes | Blocked | Blocked | `app.py:create_supplier`, `permissions.ts:canManageSuppliers` |
| **Create / Approve POs** | Yes | Yes | Blocked | Blocked | `app.py:create_purchase_order`, `permissions.ts:canManagePurchaseOrders` |
| **Receive Inward Goods (GRN)**| Yes | Assigned Warehouse | Blocked | Blocked | `app.py:create_goods_receipt`, `permissions.ts:canCreateGoodsReceipt` |
| **Manage Vendor Returns** | Yes | Assigned Warehouse | Blocked | Blocked | `app.py:create_supplier_return`, `permissions.ts:canManageReturns` |
| **Dispatch Vendor Return** | Yes | Assigned Warehouse | Blocked | Blocked | `app.py:dispatch_supplier_return`, `permissions.ts:canDispatchReturn` |
| **Create Supplier Invoices** | Yes | Yes | Blocked | Blocked | `app.py:create_supplier_invoice`, `permissions.ts:canManageInvoices` |
| **Record Supplier Payments** | Yes | Yes | Blocked | Blocked | `app.py:record_supplier_payment`, `permissions.ts:canManagePayments` |
| **Run Consistency Audit** | Yes | Yes | Yes | Blocked | `app.py:get_consistency_audit`, `permissions.ts:canRunAudit` |
| **Execute Consistency Repair**| Yes | Assigned Warehouse | Blocked | Blocked | `app.py:repair_consistency`, `permissions.ts:canRepairConsistency` |
