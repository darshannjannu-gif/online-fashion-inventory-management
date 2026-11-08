# AtelierIMS — Online Fashion Inventory & Warehouse Management System
### College Mini Project • Team 9

A modern, macOS-inspired web application for managing multi-echelon fashion retail inventory, warehouse replenishments, inter-facility transfer manifests, and audit logging.

Built with **React 19**, **Vite**, **TypeScript**, and **Tailwind CSS**, designed with an elegant warm-white palette, glassmorphism, responsive collapsible navigation, and realistic fashion SKU data. The current frontend operates with a decoupled state store with zero database requirements, fully prepped for **Python Flask** REST API integration.

---

## 🎨 macOS-Inspired Design System
- **Traffic Light Controls**: Interactive window controls with subtle glow and styling.
- **Translucent Glass Panels**: `backdrop-blur-xl bg-white/80` with fine borders and soft macOS shadows.
- **Collapsible Sidebar**: Smooth toggle between full navigation labels and icon-only mode.
- **Global Facility Switcher**: Filter the entire dashboard and metrics by specific warehouse or boutique in real-time.
- **Micro-Interactions**: Hover elevations, pill selectors, real-time stock matrix adjustment counters (`+1` / `-1`), and status workflows.

---

## 🚀 Key Modules & Pages

1. **Dashboard (Operations & Warehouse Control Center)**:
   - High-level KPIs: Total SKUs, Stock Units on-hand, Low Stock safety radar, Pending Reorder requests, Active Transfers, and Total Retail Valuation.
   - Interactive SVG Category Distribution Bar Chart & 7-Day Inbound vs. Outbound Movement Velocity.
   - Facility volumetric capacity gauges.
   - Low Stock Safety Radar with 1-click reorder trigger.
   - Recent Stock Movements & Audits activity feed.

2. **Products Catalog**:
   - Realistic fashion SKUs (Italian Silk Shirts, Cashmere Turtlenecks, Selvedge Denim, Gabardine Trench, Tuscan Chelsea Boots, etc.).
   - Category filtering (Tailoring, Knitwear, Outerwear, Trousers & Denim, Dresses, Footwear, Leather Goods).
   - Color swatches, size variation pills (XS–XXL, 30/32–36/32), wholesale costs, retail MSRP, and calculated margin %.
   - Grid and Table view toggles.
   - **"Register SKU" Modal**: Interactive form with real-time color picker and size pill selectors.

3. **Multi-Facility Stock Matrix**:
   - Comprehensive cross-facility grid showing on-hand quantities across:
     - Central Distribution Center (CDC Alpha - Metropolis)
     - Downtown Flagship Boutique (Manhattan)
     - SoHo Concept Gallery (SoHo)
     - Westside Logistics & Outlet Hub (Paramus)
     - Marina Promenade Boutique (South Bay)
   - Dynamic **`+`** and **`-`** quick-adjustment buttons per facility cell.
   - Instant CSV Export of the live stock matrix.

4. **Retail Store Stock Requests**:
   - Retail boutique reorder requests submitted to Central Supply.
   - Urgency priority indicators (`URGENT`, `NORMAL`, `LOW`).
   - 1-click workflow actions: **Approve**, **Reject**, or **Dispatch**.
   - Dispatch automatically deducts central inventory and generates a linked transfer manifest.

5. **Logistics & Inter-Facility Transfers**:
   - Multi-facility freight tracker with carrier airway bill (AWB) numbers and departure/arrival timestamps.
   - Visual 4-step progress tracker: `Manifest Draft` → `Dispatched` → `In Transit` → `Received & Stocked`.
   - **"Confirm Receipt"** action that automatically increments destination stock.

6. **Warehouses & Stores**:
   - Network facility profiles with capacity utilization bars, facility leads, addresses, and phone contacts.
   - 1-click button to scope the entire dashboard to a specific facility.

7. **Transaction History & Audit Ledger**:
   - Immutable audit trail of Inbound receipts, Outbound retail sales, Transfers, and Audit Adjustments.
   - Functional **"Export Audit CSV"** button that downloads real CSV data directly to your computer.

8. **Team 9 & Roles**:
   - College mini-project attribution and academic team member cards.
   - Role-Based Access Control (RBAC) permissions matrix.
   - **Python Flask & SQLAlchemy API Roadmap** documenting target endpoints (`/api/v1/products`, `/api/v1/inventory/adjust`, etc.).

---

## 🛠️ Tech Stack
- **Frontend**: React 19, TypeScript, Vite
- **Styling**: Tailwind CSS, PostCSS, Lucide React icons
- **State Management**: React Context (`InventoryContext`) with full TypeScript interfaces
- **Planned Backend**: Python Flask with Flask-SQLAlchemy & SQLite/PostgreSQL

---

## 💻 Getting Started

### Prerequisites
- Node.js (v18 or higher recommended)
- npm (v9 or higher)

### Installation & Run

```bash
# 1. Clone or open the repository
cd FashionInventory

# 2. Install dependencies
npm install

# 3. Start development server
npm run dev
```

Visit **`http://localhost:5173`** in your browser.

### Production Build
```bash
npm run build
npm run preview
```

---

## 👥 College Mini Project Attribution & Application Roles

### Project Group
- **Project**: Online Fashion Inventory & Warehouse Management System
- **Academic Context**: College Mini Project — Department of Computer Science & Engineering
- **Project Group Identifier**: **Team 9**
- **Status**: Phase 1 Frontend UI with complete mock data store; Python Flask REST API planned for Phase 2 integration.

### Application User Roles (RBAC)
1. **Admin**: Global system oversight, SKU catalog lifecycle, facility provisioning, system-wide transaction history & CSV export.
2. **Warehouse Manager**: Central Distribution Center (CDC) logistics, inbound receipts, store replenishment reviews & transfer dispatches.
3. **Store Manager**: Retail boutique stock levels, replenishment requests to CDC, inbound receipt confirmation & damage write-offs.
4. **Store Staff**: Barcode scanning, size/fit availability checks, real-time stock lookup, and draft replenishment items.
