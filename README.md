# AtelierIMS — Online Fashion Inventory & Stock Management System
### College Mini Project • Team 9

A full-stack, macOS-inspired web application for managing multi-facility fashion retail inventory, store replenishments, inter-facility transfers, excess stock analysis, consistency auditing, and supplier procurement workflows.

Built with **React 19**, **TypeScript**, **Vite**, **Tailwind CSS**, **Python Flask**, **PyMongo**, **PyJWT**, and **MongoDB Atlas**.

---

## Key Modules & Pages

### Core Operations
1. **Authentication & Login**: PBKDF2-SHA256 hashed passwords, HS256 JWT sessions, role & facility scoping, and persistent session verification via `/api/auth/me`.
2. **Dashboard**: Live KPIs, category distribution SVG chart, facility utilization gauges, low stock radar, and recent activity feed.
3. **Products Catalog**: Fashion SKU browsing with filters, grid/table views, and new SKU registration modal.
4. **Inventory & Excess Stock**: Multi-facility allocations (`quantity_on_hand`, `reserved_quantity`, `available_quantity`), controlled stock adjustments with mandatory audit reasons, safe zero-stock record deletion, excess stock detection (`threshold = ceil(reorder_level × 2.5)`), CSV export, and Consistency Audit modal.
5. **Stock Requests**: Full replenishment lifecycle (`Pending` → `Approved/Reserved` → `Dispatched` → `Received` or `Rejected`).
6. **Transfers**: Inter-facility freight tracking and receipt confirmation that updates destination stock.
7. **Locations**: Warehouse and retail store profiles with global facility filtering.
8. **Transaction History**: Immutable ledger of all stock movements and audit records.
9. **Users & Roles**: Admin-only account creation, status toggling, and password resets.

### Enterprise Procurement Extensions *(Admin & Warehouse Manager)*
10. **Suppliers**: Vendor registration, validation (including optional GST format check), edit, and active/inactive toggling.
11. **Purchase Orders**: `Draft` → `Pending Approval` → `Approved` / `Rejected` / `Cancelled`, with direct "Receive Goods" link into Goods Receipts.
12. **Goods Receipts**: Partial/full inward stock receipts against approved POs (increments `quantity_on_hand` without altering `reserved_quantity`).
13. **Supplier Invoices & Payments**: 3-way match invoicing, automatic credit absorption, payment recording, and overdue tracking.
14. **Supplier Returns & Credit Notes**: Return lifecycle (`Draft` → `Pending Approval` → `Approved` → `Dispatched`), physical stock deduction only at dispatch, immutable audit trail, and automatic supplier credit notes (`CRDxxxx`).
15. **Financial Summary**: Dynamically aggregated payables, settlements, return credits, and PO-level spend history.

---

## Tech Stack
- **Frontend**: React 19 (`19.3.1`), TypeScript (`~7.0.2`), Vite (`8.3.5`), Tailwind CSS (`3.4.19`), Lucide React
- **Backend**: Python Flask (`>=3.0.0`), Flask-CORS, PyMongo (`>=4.6.0`), PyJWT (`>=2.8.0`), python-dotenv, certifi
- **Database**: MongoDB Atlas (`fashion_inventory`, isolated test DB: `fashion_inventory_test`)

---

## Getting Started (Windows PowerShell)

### 1. Backend Setup
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env with your MONGODB_URI, MONGODB_DB=fashion_inventory, and JWT_SECRET_KEY
python provision_admin.py   # Creates initial Admin safely if none exists
python app.py               # Starts Flask on http://127.0.0.1:5000
```

### 2. Frontend Setup
```powershell
cd ..
npm.cmd install
npm.cmd run dev             # Starts Vite on http://localhost:5173
```
*(Use `npm.cmd` if PowerShell execution policies block `npm.ps1`.)*

### 3. Lint & Production Build
```powershell
npm.cmd run lint
npm.cmd run build
npm.cmd run preview
```

---

## Documentation
- **[STUDENT_CODE_GUIDE.md](STUDENT_CODE_GUIDE.md)**: Beginner-friendly walkthrough of every module, execution flow, and business rule.
- **[PROJECT_DOCUMENTATION.md](PROJECT_DOCUMENTATION.md)**: Complete S1–S7 documentation including all 82 Flask route registrations, testing results, and maintenance notes.
- **[VIVA_PREPARATION.md](VIVA_PREPARATION.md)**: Common viva questions and concise answers grounded in the actual codebase.
- **[backend/README.md](backend/README.md)**: Backend setup and `/api/health` details.

---

## Application Roles (RBAC)
1. **Admin**: Full platform oversight, user management, all core and procurement actions.
2. **Warehouse Manager**: Warehouse inventory, SKU creation, replenishment approvals/dispatches, procurement, invoices, payments, returns, and consistency repair.
3. **Store Manager**: Store stock adjustments, replenishment requests, transfer receipt confirmations, and read-only consistency audit.
4. **Store Staff**: Read-only access to catalog, stock levels, excess stock, requests, transfers, locations, and transaction history.
