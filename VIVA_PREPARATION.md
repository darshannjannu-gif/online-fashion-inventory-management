# AtelierIMS — Viva Preparation Guide (Q&A)

Focused questions and concise answers based strictly on the **actual implementation** of this project.

---

### Architecture & Tech Stack

**Q1. What technologies did you use and why?**
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS, and Lucide icons. TypeScript catches data-shape mismatches early; Vite gives fast dev reload and proxies `/api` requests to Flask.
- **Backend**: Python Flask with `flask-cors`, `PyMongo`, `PyJWT`, `python-dotenv`, and `certifi`.
- **Database**: MongoDB Atlas (`fashion_inventory`). Document storage fits variable fashion SKU attributes, nested PO/GR/return line items, and audit events cleanly.

**Q2. How does the frontend communicate with the backend?**
- Through a single module, `src/services/api.ts`. It attaches `Authorization: Bearer <token>` from `localStorage`, sets a 10-second `AbortController` timeout, builds query strings with `buildQueryString()`, and parses errors consistently via `createHttpError()`. During development, `vite.config.ts` proxies `/api/*` to `http://127.0.0.1:5000`.

**Q3. Why is the project documentation mentioning SQLAlchemy in the old README?**
- Early Phase 1 frontend planning considered SQLAlchemy with SQLite/PostgreSQL. When Phase 2 was actually built, the team implemented **MongoDB Atlas with PyMongo**. `README.md` has now been updated to match reality.

---

### Authentication, Security & RBAC

**Q4. How is authentication implemented?**
- Users log in via `POST /api/auth/login`.
- Passwords are never stored in plaintext — `backend/auth.py` hashes them using **PBKDF2 with SHA-256 and automatic salt** (`werkzeug.security.generate_password_hash`).
- On valid login, the backend issues a signed **HS256 JWT** containing `sub` (`user_id`), `username`, `role`, `facility_id`, `full_name`, `iat`, `exp`, and `jti`. Default expiry is 24 hours (`JWT_EXPIRATION_HOURS`).
- On page refresh, `InventoryContext.tsx` calls `GET /api/auth/me` to verify the saved token before showing the dashboard.

**Q5. What is the difference between `src/utils/permissions.ts` and `@require_auth` in Flask?**
- `permissions.ts` is **client-side UX** — it hides/disables buttons and displays friendly messages in the browser.
- `@require_auth` in `backend/auth.py` is **real server-side security** — it verifies the JWT signature, queries `db.users` to ensure the user is still `Active` (rejecting suspended users with `403`), checks `allowed_roles`, and checks facility scoping.

**Q6. What roles exist in the system?**
- `Admin` (global access + user management), `Warehouse Manager` (warehouse operations, procurement, invoices, payments, returns, repair), `Store Manager` (store requests, transfer receipts, adjustments, read-only audit), and `Store Staff` (read-only access).

**Q7. How do you handle secrets?**
- Database URI and JWT secret live in `backend/.env` (ignored by `.gitignore`). `backend/.env.example` provides a safe template. `/api/health` never returns credentials or URIs.

---

### Inventory Logic & Consistency

**Q8. What is the core inventory invariant?**
- `quantity_on_hand >= 0`, `reserved_quantity >= 0`, and `reserved_quantity <= quantity_on_hand`.
- `available_quantity = quantity_on_hand - reserved_quantity`.
- Reserved stock belongs to an approved replenishment request and cannot be adjusted away or returned to a supplier.

**Q9. Walk through the stock request lifecycle.**
1. **Create** (`POST /api/stock-requests`): Request saved as `Pending`; stock unchanged.
2. **Approve** (`POST /api/stock-requests/<id>/approve`): Checks available stock, creates a reservation (`RESxxxx`), increments warehouse `reserved_quantity`.
3. **Dispatch** (`POST /api/stock-requests/<id>/dispatch`): Deducts both `quantity_on_hand` and `reserved_quantity` at the warehouse, closes reservation, creates transfer (`TRFxxxx`), logs transaction.
4. **Receive** (`POST /api/transfers/<id>/receive`): Increments `quantity_on_hand` at the destination store, marks transfer and request as received, logs transaction, updates `low_stock`.

**Q10. How does Excess Stock detection work?**
- Implemented as a pure module in `backend/excess_stock.py`:
  - `excess_threshold = ceil(reorder_level × 2.5)` (uses fallback `10` if reorder level is missing/invalid).
  - An item is excess only when `quantity_on_hand > excess_threshold`.
  - `transferable_excess = min(excess_quantity, available_quantity)` so reserved units are never suggested for transfer.

**Q11. Why do some backend routes have two execution paths (session transaction + compensation rollback)?**
- When MongoDB supports multi-document ACID transactions (like Atlas replica sets), `session.start_transaction()` updates inventory, transactions, PO/return status, and credits atomically.
- If a transaction fails because the MongoDB deployment doesn't support sessions/transactions, the code falls back to an explicit **compensating rollback** path that reverts prior stock deductions, deletes inserted logs/credits, and restores previous invoice/return state if an error occurs mid-way.

**Q12. What does the Consistency Engine do?**
- `GET/POST /api/consistency/audit` inspects `inventory`, `stock_requests`, `reservations`, and `transfers` for invariant violations, reservation drift, orphaned records, duplicate lifecycles, and quantity mismatches.
- `POST /api/consistency/repair` (Admin/Warehouse Manager only) applies confirmed repairs such as reconciling reserved stock, syncing received status, or releasing stale reservations — always logging the reason.

---

### Procurement, Finance & Supplier Returns

**Q13. When does procurement change physical stock?**
- **Purchase Order**: Never changes stock.
- **Goods Receipt**: Increments `quantity_on_hand` at the warehouse (`reserved_quantity` untouched).
- **Supplier Return**: Deducts `quantity_on_hand` **only at Dispatch** (never on Draft, Submit, Approve, Reject, or Cancel).

**Q14. How do Supplier Credit Notes prevent double-counting or lost credits?**
- On return dispatch, a credit note (`CRDxxxx`) is created in `db.supplier_credits` with a **unique index on `return_id`**, preventing duplicate credits for the same return.
- If an invoice already exists for that PO/GR, the credit is immediately `Applied`, incrementing `invoice.credit_amount` and reducing `outstanding_amount`.
- If no invoice exists yet, the credit is stored as `Unallocated` and automatically absorbed when `POST /api/supplier-invoices` runs later.

**Q15. How is `outstanding_amount` calculated on supplier invoices?**
- `outstanding_amount = max(0, round(total_amount - paid_amount - credit_amount, 2))`
- Payments validate `0 < amount <= outstanding_amount` to prevent negative or over-payments.

**Q16. How do financial summaries stay accurate?**
- `/api/supplier-financial-summary` aggregates totals dynamically from `supplier_invoices`, `supplier_payments`, and `supplier_credits` at read time rather than storing separately editable balance totals that could drift.

---

### Code Quality & Refactoring

**Q17. What improvements did you make during refactoring without changing the UI?**
- **Backend**:
  - Added missing `from typing import Any, Optional` in `backend/app.py` (fixing compatibility with Python 3.10–3.13).
  - Consolidated 12 duplicated sequential ID generator functions into one shared `generate_next_id()` helper while preserving all existing wrapper names and signatures.
  - Removed unused imports in `backend/app.py` and `backend/import_dataset.py`, and fixed a misleading timeout comment in `backend/db.py`.
- **Frontend**:
  - Simplified `src/utils/permissions.ts` from 480 lines to 278 lines using `checkRoles()` and `checkScopedPermission()` (all 25 exported functions verified with 45 runtime assertions).
  - Simplified `src/services/api.ts` using `buildQueryString()` and `createHttpError()` to eliminate duplicated query/error code.
  - Simplified `src/context/InventoryContext.tsx` using `handleActionError()` to eliminate 7 duplicated 401/toast catch blocks.
  - Removed unused imports/variables across 17 component files, cutting `oxlint` warnings from **105 down to 38** (0 errors) with an identical CSS bundle (`index-DUBGcf8s.css`, 52.93 kB).

**Q18. Why didn't you touch the UI styling or rewrite the big routes in `backend/app.py`?**
- Strict preservation requirement: the website must look and behave identically.
- Rewriting multi-step transactional/rollback handlers in `app.py` without running the MongoDB Atlas integration tests in this environment would risk introducing silent inventory bugs. Safe incremental refactoring is better than risky rewrites.

**Q19. How do tests avoid accidentally corrupting production data?**
- Test suites explicitly set `MONGODB_DB = "fashion_inventory_test"` and include a `FATAL SAFETY ABORT` check that halts execution if connected to `fashion_inventory`.
