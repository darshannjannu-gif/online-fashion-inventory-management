export type LocationType = 'warehouse' | 'retail_store' | 'outlet' | 'Store' | 'Warehouse';

export interface Location {
  id: string;
  name: string;
  code: string;
  type: string;
  city: string;
  address?: string;
  capacity?: number;
  currentStock: number;
  activeSKUs?: number;
  manager?: string;
  phone?: string;
  status?: 'active' | 'maintenance' | 'restricted';
}

export interface ProductSKU {
  id: string;
  sku: string;
  name: string;
  category: string;
  brand?: string;
  season?: string;
  gender?: string;
  colorName?: string;
  colorHex?: string;
  sizes: string[];
  costPrice?: number;
  retailPrice: number;
  minSafetyStock: number;
  barcode?: string;
  supplier?: string;
  totalStock?: number;
  variantId?: string;
  styleCode?: string;
  status?: string;
}

export interface InventoryItem {
  id: string;
  inventoryId?: string;
  productId?: string;
  variantId?: string;
  sku?: string;
  locationId: string;
  locationName?: string;
  locationType?: string;
  city?: string;
  quantity: number;
  reserved: number;
  quantityOnHand?: number;
  reservedQuantity?: number;
  availableQuantity?: number;
  reorderLevel?: number;
  productName?: string;
  category?: string;
  brand?: string;
  size?: string;
  colour?: string;
  priceInr?: number;
  stockStatus?: string;
  excessThreshold?: number;
  isExcess?: boolean;
  excessQuantity?: number;
  transferableExcess?: number;
  rackSection?: string;
  lastAudited?: string;
  lastUpdated?: string;
}

export interface StockRequest {
  id: string;
  requestNumber: string;
  fromLocationId: string;
  fromLocationName?: string;
  toLocationId: string;
  toLocationName?: string;
  productId?: string;
  productName?: string;
  sku: string;
  size?: string;
  quantity: number;
  availableAtRequest?: number;
  status: string;
  requestDate: string;
  requestedBy: string;
  priority: string;
  reason?: string;
  notes?: string;
  rejectionReason?: string;
  approvedBy?: string;
  approvalDate?: string;
  dispatchedBy?: string;
  dispatchDate?: string;
  receivedBy?: string;
  receiveDate?: string;
  transferId?: string;
  reservationId?: string;
}

export interface StockReservation {
  reservationId: string;
  requestId: string;
  sku: string;
  warehouseId: string;
  reservedQuantity: number;
  status: string;
  reservedDate: string;
  closedDate?: string;
}

export interface StockTransfer {
  id: string;
  transferNumber: string;
  originLocationId: string;
  destinationLocationId: string;
  productId?: string;
  productName?: string;
  sku: string;
  quantity: number;
  status: string;
  carrier?: string;
  trackingNumber?: string;
  departureDate?: string;
  estimatedArrival?: string;
  initiatedBy?: string;
  receiveDate?: string | null;
}

export interface StockTransaction {
  id: string;
  timestamp: string;
  type: string;
  sku: string;
  variantId?: string;
  productName?: string;
  quantity: number;
  locationId: string;
  locationName: string;
  reference: string;
  performedBy: string;
  reason?: string;
}

export interface LowStockItem {
  sku: string;
  variantId: string;
  locationId: string;
  locationName: string;
  quantityOnHand: number;
  reservedQuantity: number;
  reorderLevel: number;
  stockStatus: string;
  lastUpdated: string;
}

export interface DashboardSummaryData {
  selected_location: string;
  metrics: {
    total_skus: number;
    total_stock_units: number;
    low_stock_count: number;
    excess_stock_count?: number;
    pending_requests_count: number;
    active_transfers_count: number;
    total_valuation_inr: number;
  };
  category_distribution: {
    category: string;
    total_units: number;
    sku_count: number;
  }[];
  location_utilization: {
    location_id: string;
    location_name: string;
    location_type: string;
    city: string;
    total_stock: number;
    active_skus: number;
  }[];
  recent_transactions: {
    transaction_id: string;
    timestamp: string;
    sku: string;
    variant_id: string;
    location_id: string;
    location_name: string;
    transaction_type: string;
    quantity_change: number;
    reference_id: string;
    performed_by: string;
  }[];
  top_low_stock: {
    sku: string;
    variant_id: string;
    location_id: string;
    location_name: string;
    quantity_on_hand: number;
    reserved_quantity: number;
    reorder_level: number;
    stock_status: string;
    last_updated: string;
  }[];
}

export type UserRoleTitle = 'Admin' | 'Warehouse Manager' | 'Store Manager' | 'Store Staff';

export interface AppRoleDefinition {
  title: UserRoleTitle;
  badge: string;
  scope: string;
  responsibilities: string[];
  permissions: string[];
}

// Consistency Engine (E3) Interfaces
export interface ConsistencyViolation {
  id: string;
  category:
    | 'INVENTORY_INVARIANT'
    | 'RESERVATION_DRIFT'
    | 'ORPHANED_RECORD'
    | 'DUPLICATE_LIFECYCLE'
    | 'QUANTITY_MISMATCH'
    | 'LIFECYCLE_ANOMALY'
    | 'REFERENTIAL_INTEGRITY';
  severity: 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'INFO';
  entity_type: string;
  entity_id: string;
  sku?: string;
  location_id?: string;
  description: string;
  details?: Record<string, any>;
  repairable: boolean;
  repair_action?: 'reconcile_reserved_stock' | 'sync_request_received' | 'release_stale_reservation' | null;
}

export interface ConsistencyAuditSummary {
  total_inventory_audited: number;
  total_requests_audited: number;
  total_reservations_audited: number;
  total_transfers_audited: number;
  total_violations: number;
  critical_invariant_violations: number;
  reservation_drift_count: number;
  lifecycle_anomalies: number;
  orphaned_records: number;
  duplicate_lifecycle_records: number;
  quantity_mismatches: number;
  referential_integrity_violations: number;
  repairable_violations_count: number;
  unrepairable_violations_count: number;
  is_invariant_clean: boolean;
  is_consistent: boolean;
}

export interface ConsistencyAuditReport {
  status: 'healthy' | 'violations_detected';
  timestamp: string;
  summary: ConsistencyAuditSummary;
  violations_returned: number;
  violations: ConsistencyViolation[];
}

export interface ConsistencyRepairPayload {
  action: 'reconcile_reserved_stock' | 'sync_request_received' | 'release_stale_reservation';
  confirm: boolean;
  reason: string;
  sku?: string;
  location_id?: string;
  request_id?: string;
  reservation_id?: string;
  performed_by?: string;
  role?: string;
}

export interface AuthUser {
  user_id: string;
  username: string;
  email?: string;
  full_name?: string;
  role: 'Admin' | 'Warehouse Manager' | 'Store Manager' | 'Store Staff' | string;
  facility_id: string;
  status: 'Active' | 'Inactive' | 'Suspended' | string;
  created_at?: string;
  last_login?: string;
}

export interface AuthLoginResponse {
  success: boolean;
  message: string;
  token: string;
  user: AuthUser;
}

// E5.1: Supplier Management Types
export interface Supplier {
  supplier_id: string;
  supplier_name: string;
  contact_person: string;
  email: string;
  phone: string;
  address: string;
  city: string;
  state: string;
  pincode: string;
  gst_number?: string | null;
  status: 'Active' | 'Inactive';
  created_at: string;
  updated_at: string;
  created_by: string;
  updated_by?: string;
}

export interface CreateSupplierPayload {
  supplier_id?: string;
  supplier_name: string;
  contact_person: string;
  email: string;
  phone: string;
  address: string;
  city: string;
  state: string;
  pincode: string;
  gst_number?: string;
  status?: 'Active' | 'Inactive';
}

export interface UpdateSupplierPayload {
  supplier_name?: string;
  contact_person?: string;
  email?: string;
  phone?: string;
  address?: string;
  city?: string;
  state?: string;
  pincode?: string;
  gst_number?: string | null;
}

// E5.2: Purchase Order Management Types
export type PurchaseOrderStatus =
  | 'Draft'
  | 'Pending Approval'
  | 'Approved'
  | 'Rejected'
  | 'Cancelled'
  | 'Partially Received'
  | 'Received';

export interface PurchaseOrderItem {
  sku: string;
  variant_id: string;
  product_name: string;
  size: string;
  colour: string;
  quantity: number;
  received_quantity?: number;
  outstanding_quantity?: number;
  unit_price: number;
  line_total: number;
}

export interface PurchaseOrder {
  purchase_order_id: string;
  supplier_id: string;
  supplier_name: string;
  destination_location_id: string;
  destination_location_name: string;
  items: PurchaseOrderItem[];
  subtotal: number;
  tax_amount: number;
  total_amount: number;
  order_date: string;
  expected_delivery_date?: string | null;
  status: PurchaseOrderStatus;
  notes?: string;
  created_by: string;
  approved_by?: string | null;
  approved_at?: string | null;
  rejection_reason?: string | null;
  cancelled_by?: string | null;
  cancelled_at?: string | null;
  cancellation_reason?: string | null;
  created_at: string;
  updated_at: string;
  updated_by?: string;
}

export interface CreatePurchaseOrderItemPayload {
  sku: string;
  quantity: number;
  unit_price?: number;
  size?: string;
  colour?: string;
}

export interface CreatePurchaseOrderPayload {
  purchase_order_id?: string;
  supplier_id: string;
  destination_location_id: string;
  items: CreatePurchaseOrderItemPayload[];
  order_date?: string;
  expected_delivery_date?: string;
  notes?: string;
  tax_rate?: number;
}

export interface UpdatePurchaseOrderPayload {
  supplier_id?: string;
  destination_location_id?: string;
  items?: CreatePurchaseOrderItemPayload[];
  expected_delivery_date?: string;
  order_date?: string;
  notes?: string;
  tax_rate?: number;
}

// Goods Receipt (E5.3) Interfaces
export interface GoodsReceiptItem {
  sku: string;
  variant_id?: string;
  product_name?: string;
  ordered_quantity: number;
  previously_received_quantity: number;
  received_quantity: number;
  unit_price: number;
  line_total: number;
}

export interface GoodsReceipt {
  goods_receipt_id: string;
  purchase_order_id: string;
  supplier_id: string;
  supplier_name: string;
  warehouse_id: string;
  warehouse_name: string;
  receipt_date: string;
  received_items: GoodsReceiptItem[];
  total_received_quantity: number;
  notes?: string | null;
  status: 'Completed';
  received_by: string;
  received_by_name: string;
  created_at: string;
}

export interface CreateGoodsReceiptItemPayload {
  sku: string;
  received_quantity: number;
}

export interface CreateGoodsReceiptPayload {
  purchase_order_id: string;
  warehouse_id: string;
  received_items: CreateGoodsReceiptItemPayload[];
  notes?: string;
}

// Supplier Invoice & Payment (E5.4) Interfaces
export type InvoicePaymentStatus = 'Unpaid' | 'Partially Paid' | 'Paid' | 'Overdue';

export interface SupplierInvoiceItem {
  sku: string;
  variant_id?: string;
  product_name?: string;
  quantity: number;
  unit_price: number;
  line_total: number;
}

export type PaymentMethod = 'Cash' | 'Bank Transfer' | 'UPI' | 'Cheque' | 'Other';

export interface SupplierPayment {
  payment_id: string;
  invoice_id: string;
  supplier_id: string;
  supplier_name: string;
  payment_date: string;
  amount: number;
  payment_method: PaymentMethod;
  reference_number?: string;
  notes?: string | null;
  recorded_by: string;
  recorded_by_name?: string;
  created_at: string;
}

export interface SupplierCredit {
  credit_id: string;
  return_id: string;
  supplier_id: string;
  supplier_name: string;
  purchase_order_id: string;
  goods_receipt_id: string;
  invoice_id?: string | null;
  credit_amount: number;
  credit_date: string;
  status: 'Applied' | 'Unallocated';
  reason?: string;
  created_by?: string;
  created_by_name?: string;
  created_at: string;
  updated_at?: string;
}

export interface SupplierInvoice {
  invoice_id: string;
  supplier_invoice_number: string;
  supplier_id: string;
  supplier_name: string;
  purchase_order_id: string;
  goods_receipt_ids: string[];
  warehouse_id: string;
  warehouse_name: string;
  invoice_date: string;
  due_date: string;
  items: SupplierInvoiceItem[];
  subtotal: number;
  tax_amount: number;
  discount_amount: number;
  total_amount: number;
  paid_amount: number;
  credit_amount?: number;
  credit_ids?: string[];
  outstanding_amount: number;
  payment_status: InvoicePaymentStatus;
  notes?: string | null;
  created_by: string;
  created_by_name?: string;
  created_at: string;
  updated_at: string;
  payments?: SupplierPayment[];
  credits?: SupplierCredit[];
}

export interface CreateSupplierInvoicePayload {
  supplier_id: string;
  purchase_order_id: string;
  supplier_invoice_number: string;
  invoice_date: string;
  due_date: string;
  goods_receipt_ids: string[];
  items: {
    sku: string;
    quantity: number;
    unit_price?: number;
  }[];
  tax_amount?: number;
  discount_amount?: number;
  notes?: string;
}

export interface CreateSupplierPaymentPayload {
  invoice_id: string;
  amount: number;
  payment_method: PaymentMethod;
  payment_date?: string;
  reference_number?: string;
  notes?: string;
}

export interface SupplierFinancialSummary {
  supplier_id: string;
  supplier_name: string;
  total_invoiced_amount: number;
  total_paid_amount: number;
  total_credited_amount?: number;
  total_outstanding_amount: number;
  total_invoices_count: number;
  unpaid_invoices_count: number;
  partially_paid_invoices_count: number;
  overdue_invoices_count: number;
  paid_invoices_count: number;
  total_payments_count: number;
  total_credits_count?: number;
}

export interface SupplierPurchaseHistoryItem {
  purchase_order_id: string;
  order_date?: string;
  po_status?: string;
  po_total_amount?: number;
  goods_receipts: {
    goods_receipt_id: string;
    receipt_date?: string;
    total_received_quantity: number;
  }[];
  invoices: {
    invoice_id: string;
    supplier_invoice_number: string;
    invoice_date: string;
    due_date: string;
    total_amount: number;
    paid_amount: number;
    credit_amount?: number;
    outstanding_amount: number;
    payment_status: InvoicePaymentStatus;
    payments: SupplierPayment[];
  }[];
  credits?: SupplierCredit[];
  total_invoiced: number;
  total_paid: number;
  total_credited?: number;
  total_outstanding: number;
}

// ==========================================
// E5.5 – Supplier Returns Management Types
// ==========================================

export type SupplierReturnStatus =
  | 'Draft'
  | 'Pending Approval'
  | 'Approved'
  | 'Rejected'
  | 'Cancelled'
  | 'Dispatched';

export interface SupplierReturnItem {
  sku: string;
  variant_id?: string;
  product_name: string;
  size?: string;
  colour?: string;
  received_quantity: number;
  previously_returned_quantity: number;
  return_quantity: number;
  unit_price: number;
  line_total: number;
}

export interface SupplierReturn {
  return_id: string;
  supplier_id: string;
  supplier_name: string;
  purchase_order_id: string;
  goods_receipt_id: string;
  warehouse_id: string;
  warehouse_name: string;
  items: SupplierReturnItem[];
  total_quantity: number;
  total_amount: number;
  return_reason: string;
  notes?: string | null;
  status: SupplierReturnStatus;
  created_by: string;
  created_by_name: string;
  approved_by?: string | null;
  approved_by_name?: string | null;
  approved_at?: string | null;
  rejection_reason?: string | null;
  rejected_by?: string | null;
  rejected_by_name?: string | null;
  rejected_at?: string | null;
  cancelled_by?: string | null;
  cancelled_by_name?: string | null;
  cancelled_at?: string | null;
  cancellation_reason?: string | null;
  dispatched_by?: string | null;
  dispatched_by_name?: string | null;
  dispatch_date?: string | null;
  credit_id?: string | null;
  credit_amount?: number;
  credit_status?: 'Applied' | 'Unallocated' | null;
  created_at: string;
  updated_at: string;
}

export interface CreateSupplierReturnPayload {
  supplier_id: string;
  purchase_order_id: string;
  goods_receipt_id: string;
  items: {
    sku: string;
    return_quantity: number;
  }[];
  return_reason: string;
  notes?: string;
}

export interface UpdateSupplierReturnPayload {
  items?: {
    sku: string;
    return_quantity: number;
  }[];
  return_reason?: string;
  notes?: string;
}

export interface SupplierReturnAuditEvent {
  audit_id: string;
  event_type: string;
  return_id: string;
  supplier_id: string;
  warehouse_id: string;
  previous_status?: string | null;
  new_status: string;
  user_id: string;
  username: string;
  timestamp: string;
  reason?: string | null;
  notes?: string | null;
  changed_fields?: Record<string, any> | null;
}

export interface SupplierReturnTrackingItem {
  sku: string;
  variant_id?: string;
  product_name: string;
  size?: string;
  colour?: string;
  requested_quantity: number;
  dispatched_quantity: number;
  unit_price: number;
  line_total: number;
}

export interface SupplierReturnTracking {
  return_id: string;
  status: SupplierReturnStatus;
  supplier: {
    supplier_id: string;
    supplier_name: string;
  };
  purchase_order_id: string;
  goods_receipt_id: string;
  warehouse: {
    warehouse_id: string;
    warehouse_name: string;
  };
  items: SupplierReturnTrackingItem[];
  financial_totals: {
    total_quantity: number;
    total_amount: number;
  };
  credit_id?: string | null;
  credit_status?: 'Applied' | 'Unallocated' | null;
  credit_amount?: number;
  timestamps: {
    created_at?: string | null;
    submitted_at?: string | null;
    approved_at?: string | null;
    rejected_at?: string | null;
    cancelled_at?: string | null;
    dispatched_at?: string | null;
  };
  actors: {
    created_by?: string | null;
    created_by_name?: string | null;
    submitted_by?: string | null;
    submitted_by_name?: string | null;
    approved_by?: string | null;
    approved_by_name?: string | null;
    rejected_by?: string | null;
    rejected_by_name?: string | null;
    cancelled_by?: string | null;
    cancelled_by_name?: string | null;
    dispatched_by?: string | null;
    dispatched_by_name?: string | null;
  };
  reasons: {
    return_reason?: string | null;
    rejection_reason?: string | null;
    cancellation_reason?: string | null;
    notes?: string | null;
  };
  audit_history: SupplierReturnAuditEvent[];
}

export interface SupplierReturnsSummary {
  total_returns: number;
  status_counts: Record<SupplierReturnStatus, number>;
  total_return_quantity: number;
  total_return_value: number;
  dispatched_return_quantity: number;
  dispatched_return_value: number;
  by_supplier: {
    supplier_id: string;
    supplier_name: string;
    total_returns: number;
    total_quantity: number;
    total_value: number;
    dispatched_quantity: number;
    dispatched_value: number;
  }[];
  by_warehouse: {
    warehouse_id: string;
    warehouse_name: string;
    total_returns: number;
    total_quantity: number;
    total_value: number;
    dispatched_quantity: number;
    dispatched_value: number;
  }[];
  filters_applied: {
    warehouse_id?: string | null;
    supplier_id?: string | null;
    start_date?: string | null;
    end_date?: string | null;
  };
}

// E6 - Excess Stock Identification & Inventory Optimization (S0 Requirement)
export interface ExcessStockItem {
  inventory_id: string;
  sku: string;
  product_name: string;
  category: string;
  brand: string;
  size: string;
  colour: string;
  location_id: string;
  location_name: string;
  location_type: string;
  city: string;
  price_inr: number;
  quantity_on_hand: number;
  reserved_quantity: number;
  available_quantity: number;
  reorder_level: number;
  excess_threshold: number;
  is_excess: boolean;
  excess_quantity: number;
  transferable_excess: number;
  excess_value_inr: number;
  transferable_value_inr: number;
  stock_status: string;
}

export interface ExcessStockResponse {
  success: boolean;
  count: number;
  total_excess_units: number;
  total_transferable_units: number;
  total_excess_valuation_inr: number;
  total_transferable_valuation_inr: number;
  multiplier_used: number;
  items: ExcessStockItem[];
}

