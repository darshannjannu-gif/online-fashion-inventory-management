# Didoxx Inventory (AtelierIMS) — Database Schema & Data Architecture Specification

**Database Cluster:** MongoDB Atlas Cloud Cluster  
**Target Production Database:** `fashion_inventory`  
**Target Test Database:** `fashion_inventory_test` (With strict abort safety guards)  
**Total Collections Discovered & Verified:** 17  
**Specification Date:** November 23, 2026  

---

## 1. Master Database Schema Matrix (All 17 Collections)

| # | Collection Name | Purpose | Primary / Unique Indexes | Key Fields & Types | Related Collections |
|:---:|:---|:---|:---|:---|:---|
| 1 | `users` | User accounts, credentials, RBAC & facility scope | `username` (unique), `user_id` (unique) | `user_id` (str), `username` (str), `password_hash` (str), `role` (str), `facility_id` (str), `status` (str) | `transactions`, `stock_requests`, `purchase_orders` |
| 2 | `locations` | Physical warehouses and retail boutiques | `location_id` (unique) | `location_id` (str), `location_name` (str), `location_type` (str), `city` (str) | `inventory`, `stock_requests`, `transfers`, `purchase_orders` |
| 3 | `products` | Master product catalog & SKU variants | `sku` (unique), `variant_id` (unique) | `sku` (str), `variant_id` (str), `product_id` (str), `product_name` (str), `category` (str), `brand` (str), `price_inr` (float), `size` (str), `colour` (str) | `inventory`, `stock_requests`, `purchase_orders`, `low_stock` |
| 4 | `inventory` | Real-time stock levels per SKU per facility | `inventory_id` (unique), `(variant_id, location_id)` (compound unique) | `inventory_id` (str), `sku` (str), `location_id` (str), `quantity_on_hand` (int), `reserved_quantity` (int), `reorder_level` (int), `last_updated` (ISO) | `products`, `locations`, `reservations`, `low_stock`, `transactions` |
| 5 | `stock_requests` | Store replenishment orders to central supply | `request_id` (unique) | `request_id` (str), `sku` (str), `from_location_id` (str), `to_location_id` (str), `requested_quantity` (int), `priority` (str), `status` (str), `request_date` (ISO) | `products`, `locations`, `reservations`, `transfers`, `users` |
| 6 | `reservations` | Allocated physical inventory reserved for approved requests | `reservation_id` (unique) | `reservation_id` (str), `request_id` (str), `sku` (str), `warehouse_id` (str), `reserved_quantity` (int), `status` (str), `reserved_date` (ISO) | `stock_requests`, `inventory`, `locations` |
| 7 | `transfers` | Inter-facility transfer freight manifests & tracking | `transfer_id` (unique) | `transfer_id` (str), `request_id` (str), `sku` (str), `from_location_id` (str), `to_location_id` (str), `quantity` (int), `status` (str), `dispatch_date` (ISO), `receive_date` (ISO) | `stock_requests`, `locations`, `inventory`, `transactions` |
| 8 | `transactions` | Immutable double-entry style audit ledger | `transaction_id` (unique) | `transaction_id` (str), `timestamp` (ISO), `sku` (str), `location_id` (str), `transaction_type` (str), `quantity_change` (int), `reference_id` (str), `performed_by` (str) | `inventory`, `products`, `locations`, `users` |
| 9 | `low_stock` | Cache radar for SKUs where QOH <= reorder level | `(sku, location_id)` (compound unique) | `sku` (str), `location_id` (str), `quantity_on_hand` (int), `reorder_level` (int), `stock_status` (str), `last_updated` (ISO) | `inventory`, `products`, `locations` |
| 10 | `suppliers` | Vendor master, contact, and GST registration directory | `supplier_id` (unique), `supplier_name` (unique), `gst_number` (unique, partial) | `supplier_id` (str), `supplier_name` (str), `gst_number` (str), `contact_person` (str), `email` (str), `phone` (str), `status` (str), `created_at` (ISO) | `purchase_orders`, `goods_receipts`, `supplier_returns`, `supplier_invoices` |
| 11 | `purchase_orders` | Procurement orders issued to vendors | `purchase_order_id` (unique), `supplier_id: 1`, `destination_location_id: 1`, `status: 1` | `purchase_order_id` (str), `supplier_id` (str), `destination_location_id` (str), `items` (array), `subtotal` (float), `tax_amount` (float), `total_amount` (float), `status` (str) | `suppliers`, `locations`, `goods_receipts`, `supplier_invoices` |
| 12 | `goods_receipts` | Inward warehouse stock receiving records (GRN) | `goods_receipt_id` (unique), `purchase_order_id: 1`, `warehouse_id: 1` | `goods_receipt_id` (str), `purchase_order_id` (str), `warehouse_id` (str), `items` (array), `receipt_date` (ISO), `received_by` (str) | `purchase_orders`, `locations`, `inventory`, `transactions` |
| 13 | `supplier_invoices`| Vendor accounts payable (AP) invoices | `invoice_id` (unique), `(supplier_id, supplier_invoice_number)` (compound unique) | `invoice_id` (str), `supplier_id` (str), `purchase_order_id` (str), `total_amount` (float), `credit_amount` (float), `paid_amount` (float), `outstanding_amount` (float), `payment_status` (str) | `suppliers`, `purchase_orders`, `supplier_credits`, `supplier_payments` |
| 14 | `supplier_payments`| Cash disbursements recorded against open invoices | `payment_id` (unique), `invoice_id: 1`, `supplier_id: 1` | `payment_id` (str), `invoice_id` (str), `supplier_id` (str), `amount_paid` (float), `payment_date` (ISO), `payment_method` (str), `reference_number` (str) | `supplier_invoices`, `suppliers` |
| 15 | `supplier_credits` | Credit notes issued against return dispatches | `credit_id` (unique), `return_id` (unique) | `credit_id` (str), `return_id` (str), `supplier_id` (str), `invoice_id` (str or null), `credit_amount` (float), `status` (str: 'Applied'\|'Unallocated') | `supplier_returns`, `suppliers`, `supplier_invoices` |
| 16 | `supplier_returns` | Return manifests to vendors for defective/excess stock | `return_id` (unique), `supplier_id: 1`, `warehouse_id: 1`, `status: 1` | `return_id` (str), `supplier_id` (str), `warehouse_id` (str), `items` (array), `total_amount` (float), `credit_id` (str), `status` (str) | `suppliers`, `locations`, `inventory`, `supplier_credits`, `supplier_return_audits` |
| 17 | `supplier_return_audits` | Immutable audit trail of vendor return lifecycle | `audit_id` (unique), `return_id: 1`, `event_type: 1`, `timestamp: -1` | `audit_id` (str), `return_id` (str), `event_type` (str), `from_status` (str), `to_status` (str), `actor` (str), `timestamp` (ISO) | `supplier_returns`, `users` |

---

## 2. Comprehensive Entity-Relationship Diagram (ERD)

```mermaid
erDiagram
    USERS {
        string user_id PK
        string username UK
        string password_hash
        string role
        string facility_id
        string status
        string email
        string full_name
        string created_at
    }

    LOCATIONS {
        string location_id PK
        string location_name
        string location_type
        string city
    }

    PRODUCTS {
        string sku PK
        string variant_id UK
        string product_id
        string product_name
        string category
        string brand
        string style_code
        string size
        string colour
        float price_inr
    }

    INVENTORY {
        string inventory_id PK
        string sku FK
        string variant_id FK
        string location_id FK
        int quantity_on_hand
        int reserved_quantity
        int reorder_level
        string last_updated
    }

    STOCK_REQUESTS {
        string request_id PK
        string sku FK
        string from_location_id FK
        string to_location_id FK
        int requested_quantity
        int available_at_request
        string priority
        string status
        string requested_by
        string request_date
    }

    RESERVATIONS {
        string reservation_id PK
        string request_id FK
        string sku FK
        string warehouse_id FK
        int reserved_quantity
        string status
        string reserved_date
    }

    TRANSFERS {
        string transfer_id PK
        string request_id FK
        string sku FK
        string from_location_id FK
        string to_location_id FK
        int quantity
        string status
        string carrier_name
        string tracking_number
        string dispatch_date
        string receive_date
    }

    TRANSACTIONS {
        string transaction_id PK
        string timestamp
        string sku FK
        string location_id FK
        string transaction_type
        int quantity_change
        string reference_id
        string performed_by FK
    }

    LOW_STOCK {
        string sku PK
        string location_id PK
        int quantity_on_hand
        int reserved_quantity
        int reorder_level
        string stock_status
        string last_updated
    }

    SUPPLIERS {
        string supplier_id PK
        string supplier_name UK
        string gst_number UK
        string contact_person
        string email
        string phone
        string status
        string created_at
    }

    PURCHASE_ORDERS {
        string purchase_order_id PK
        string supplier_id FK
        string destination_location_id FK
        array items
        float subtotal
        float tax_amount
        float total_amount
        string status
        string created_by FK
    }

    GOODS_RECEIPTS {
        string goods_receipt_id PK
        string purchase_order_id FK
        string warehouse_id FK
        array items
        string receipt_date
        string received_by FK
    }

    SUPPLIER_INVOICES {
        string invoice_id PK
        string supplier_id FK
        string purchase_order_id FK
        string supplier_invoice_number UK
        float total_amount
        float credit_amount
        float paid_amount
        float outstanding_amount
        string payment_status
    }

    SUPPLIER_PAYMENTS {
        string payment_id PK
        string invoice_id FK
        string supplier_id FK
        float amount_paid
        string payment_date
        string payment_method
        string reference_number
    }

    SUPPLIER_CREDITS {
        string credit_id PK
        string return_id UK
        string supplier_id FK
        string invoice_id FK
        float credit_amount
        string status
    }

    SUPPLIER_RETURNS {
        string return_id PK
        string supplier_id FK
        string warehouse_id FK
        string purchase_order_id FK
        array items
        float total_amount
        string credit_id FK
        string status
    }

    SUPPLIER_RETURN_AUDITS {
        string audit_id PK
        string return_id FK
        string event_type
        string from_status
        string to_status
        string actor
        string timestamp
    }

    LOCATIONS ||--o{ INVENTORY : "hosts"
    PRODUCTS ||--o{ INVENTORY : "quantifies"
    LOCATIONS ||--o{ STOCK_REQUESTS : "origin & destination"
    PRODUCTS ||--o{ STOCK_REQUESTS : "requested item"
    STOCK_REQUESTS ||--o| RESERVATIONS : "allocates"
    STOCK_REQUESTS ||--o| TRANSFERS : "fulfills"
    INVENTORY ||--o{ TRANSACTIONS : "audits"
    USERS ||--o{ TRANSACTIONS : "performs"
    INVENTORY ||--o| LOW_STOCK : "mirrors"
    SUPPLIERS ||--o{ PURCHASE_ORDERS : "supplies"
    LOCATIONS ||--o{ PURCHASE_ORDERS : "delivers to"
    PURCHASE_ORDERS ||--o{ GOODS_RECEIPTS : "delivers items"
    GOODS_RECEIPTS ||--o{ INVENTORY : "increments"
    PURCHASE_ORDERS ||--o{ SUPPLIER_INVOICES : "billed via"
    SUPPLIER_INVOICES ||--o{ SUPPLIER_PAYMENTS : "settled via"
    SUPPLIERS ||--o{ SUPPLIER_RETURNS : "accepts returns"
    SUPPLIER_RETURNS ||--o| SUPPLIER_CREDITS : "generates credit"
    SUPPLIER_CREDITS ||--o| SUPPLIER_INVOICES : "reduces balance"
    SUPPLIER_RETURNS ||--o{ SUPPLIER_RETURN_AUDITS : "logged by"
```

---

## 3. Detailed Collection Schemas & Field Attributes

### 3.1 `users`
- `user_id` (`string`, Unique): `USR0001`, `USR0002`
- `username` (`string`, Unique, lower-cased): `admin`, `store_manager_st01`
- `password_hash` (`string`): PBKDF2-SHA256 salted hash string (`pbkdf2:sha256:600000$...`)
- `role` (`string`, Enum): `"Admin"`, `"Warehouse Manager"`, `"Store Manager"`, `"Store Staff"`
- `facility_id` (`string`, Enum): `"all"`, `"WH01"`, `"ST01"`, `"ST02"`, `"ST03"`
- `status` (`string`, Enum): `"Active"`, `"Inactive"`, `"Suspended"`
- `full_name` (`string`): Display name
- `email` (`string`): Contact email
- `created_at` (`string`, ISO-8601): Creation timestamp
- `last_login` (`string`, ISO-8601 or `null`): Last successful login timestamp

### 3.2 `inventory`
- `inventory_id` (`string`, Unique): `INV0001` or compound key
- `sku` (`string`): SKU code (e.g. `DRS-S-BL-01`)
- `variant_id` (`string`): Variant ID reference (e.g. `VAR-001`)
- `location_id` (`string`): Facility code (`WH01`, `ST01`, `ST02`, `ST03`, `ST04`)
- `location_name` (`string`): Facility display name
- `location_type` (`string`): `"Warehouse"` or `"Store"`
- `city` (`string`): Location city
- `quantity_on_hand` (`int`): Physical inventory currently in stock ($\ge 0$)
- `reserved_quantity` (`int`): Inventory allocated for approved store requests ($\ge 0$)
- `reorder_level` (`int`): Safety stock replenishment trigger threshold
- `last_updated` (`string`, ISO-8601): Timestamp of latest adjustment or movement

### 3.3 `transactions` (Audit Ledger)
- `transaction_id` (`string`, Unique): Sequential `TXN0001`, `TXN0002`...
- `timestamp` (`string`, ISO-8601): Movement timestamp
- `sku` (`string`): SKU variant code
- `variant_id` (`string`): Variant ID
- `location_id` (`string`): Facility where change took place
- `location_name` (`string`): Facility display name
- `transaction_type` (`string`, Enum):
  - `"RECEIPT"`: Initial stock loading or manual restock
  - `"ADJUSTMENT"`: Cycle count write-off or positive discrepancy adjustment
  - `"TRANSFER_IN"`: Goods received at destination facility
  - `"TRANSFER_OUT"`: Goods dispatched from source warehouse
  - `"INBOUND_RECEIPT"`: Purchase order delivery arrival (GRN)
  - `"SUPPLIER_RETURN"`: Return to vendor shipment dispatch
- `quantity_change` (`int`): Signed delta (+/- quantity)
- `reference_id` (`string`): External identifier (`REQ0012`, `TRF0005`, `PO0001`, `RET0001`, `MANUAL`)
- `performed_by` (`string`): User ID or system actor

---

## 4. Index Optimization & Integrity Rules

```python
# Verified indexes enforced via backend/db.py & backend/import_dataset.py:

# 1. Users
db.users.create_index("username", unique=True)
db.users.create_index("user_id", unique=True)

# 2. Inventory
db.inventory.create_index("inventory_id", unique=True)
db.inventory.create_index([("variant_id", 1), ("location_id", 1)], unique=True)
db.inventory.create_index("sku")
db.inventory.create_index("location_id")

# 3. Suppliers
db.suppliers.create_index("supplier_id", unique=True)
db.suppliers.create_index("supplier_name", unique=True)
db.suppliers.create_index("gst_number", unique=True, partialFilterExpression={"gst_number": {"$type": "string", "$gt": ""}})

# 4. Purchase Orders
db.purchase_orders.create_index("purchase_order_id", unique=True)
db.purchase_orders.create_index("supplier_id")
db.purchase_orders.create_index("destination_location_id")
db.purchase_orders.create_index("status")
db.purchase_orders.create_index([("created_at", -1)])

# 5. Goods Receipts
db.goods_receipts.create_index("goods_receipt_id", unique=True)
db.goods_receipts.create_index("purchase_order_id")
db.goods_receipts.create_index("warehouse_id")

# 6. Supplier Invoices
db.supplier_invoices.create_index("invoice_id", unique=True)
db.supplier_invoices.create_index([("supplier_id", 1), ("supplier_invoice_number", 1)], unique=True)

# 7. Supplier Credits
db.supplier_credits.create_index("credit_id", unique=True)
db.supplier_credits.create_index("return_id", unique=True)

# 8. Supplier Returns
db.supplier_returns.create_index("return_id", unique=True)
db.supplier_returns.create_index("supplier_id")
db.supplier_returns.create_index("warehouse_id")
db.supplier_returns.create_index("status")
```
