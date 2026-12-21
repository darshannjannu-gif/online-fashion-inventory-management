import {
  DashboardSummaryData,
  ConsistencyAuditReport,
  ConsistencyRepairPayload,
  AuthUser,
  AuthLoginResponse,
  Supplier,
  CreateSupplierPayload,
  UpdateSupplierPayload,
  PurchaseOrder,
  CreatePurchaseOrderPayload,
  UpdatePurchaseOrderPayload,
  GoodsReceipt,
  CreateGoodsReceiptPayload,
  SupplierInvoice,
  CreateSupplierInvoicePayload,
  SupplierPayment,
  CreateSupplierPaymentPayload,
  SupplierCredit,
  SupplierFinancialSummary,
  SupplierPurchaseHistoryItem,
  SupplierReturn,
  CreateSupplierReturnPayload,
  UpdateSupplierReturnPayload,
  SupplierReturnAuditEvent,
  SupplierReturnTracking,
  SupplierReturnsSummary,
  ExcessStockResponse
} from '../types/inventory';

// Base API URL supports both Vite proxy (/api) and direct fallback
const API_BASE = '/api';
const DIRECT_BACKEND = 'http://127.0.0.1:5000/api';

const TOKEN_KEY = 'atelier_auth_token';
const USER_KEY = 'atelier_auth_user';

export const tokenStorage = {
  getToken: (): string | null => {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  setToken: (token: string | null) => {
    try {
      if (token) {
        localStorage.setItem(TOKEN_KEY, token);
      } else {
        localStorage.removeItem(TOKEN_KEY);
      }
    } catch {}
  },
  getUser: (): AuthUser | null => {
    try {
      const raw = localStorage.getItem(USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  },
  setUser: (user: AuthUser | null) => {
    try {
      if (user) {
        localStorage.setItem(USER_KEY, JSON.stringify(user));
      } else {
        localStorage.removeItem(USER_KEY);
      }
    } catch {}
  },
  clear: () => {
    try {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(USER_KEY);
    } catch {}
  }
};

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 10000);

  const token = tokenStorage.getToken();
  const defaultHeaders: Record<string, string> = {
    'Accept': 'application/json',
    'Content-Type': 'application/json'
  };
  if (token) {
    defaultHeaders['Authorization'] = `Bearer ${token}`;
  }

  const reqOptions: RequestInit = {
    ...options,
    signal: controller.signal,
    headers: {
      ...defaultHeaders,
      ...options.headers
    }
  };

  try {
    // Try relative endpoint via Vite proxy
    const res = await fetch(`${API_BASE}${endpoint}`, reqOptions);
    clearTimeout(timeoutId);
    if (!res.ok) {
      let errBody: any = null;
      try {
        errBody = await res.json();
      } catch {}
      const errMsg = errBody?.message || errBody?.error || `HTTP ${res.status}: ${res.statusText}`;
      const err = new Error(errMsg);
      (err as any).status = res.status;
      (err as any).data = errBody;
      throw err;
    }
    return await res.json();
  } catch (err: any) {
    clearTimeout(timeoutId);
    if (err.name === 'AbortError') {
      throw new Error('Request to backend server timed out after 10 seconds.');
    }
    // Only fall back to direct backend on network-level proxy failure (never on HTTP responses like 401/404)
    if (!err.status && typeof err.message === 'string' && err.message.includes('Failed to fetch')) {
      const directController = new AbortController();
      const directTimeoutId = setTimeout(() => directController.abort(), 10000);
      try {
        const directRes = await fetch(`${DIRECT_BACKEND}${endpoint}`, {
          ...options,
          signal: directController.signal,
          headers: reqOptions.headers
        });
        clearTimeout(directTimeoutId);
        if (!directRes.ok) {
          let errBody: any = null;
          try {
            errBody = await directRes.json();
          } catch {}
          const errMsg = errBody?.message || errBody?.error || `HTTP ${directRes.status}: ${directRes.statusText}`;
          const directErr = new Error(errMsg);
          (directErr as any).status = directRes.status;
          (directErr as any).data = errBody;
          throw directErr;
        }
        return await directRes.json();
      } catch (innerErr: any) {
        clearTimeout(directTimeoutId);
        if (innerErr.name === 'AbortError') {
          throw new Error('Request to backend server timed out after 10 seconds.');
        }
        throw innerErr;
      }
    }
    throw err;
  }
}

export const api = {
  // 0. Authentication & User Management (E4)
  login: async (
    credentialsOrUsername: string | { username: string; password: string },
    maybePassword?: string
  ): Promise<AuthLoginResponse> => {
    const creds =
      typeof credentialsOrUsername === 'string'
        ? { username: credentialsOrUsername, password: maybePassword || '' }
        : credentialsOrUsername;
    const res = await request<AuthLoginResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(creds)
    });
    if (res?.token) {
      tokenStorage.setToken(res.token);
      tokenStorage.setUser(res.user);
    }
    return res;
  },

  logout: () => {
    tokenStorage.clear();
  },

  getMe: () => request<{ success: boolean; user: AuthUser }>('/auth/me'),

  getUsers: () => request<{ success: boolean; count: number; users: AuthUser[] }>('/auth/users'),

  createUser: (payload: {
    username: string;
    password: string;
    role: string;
    facility_id?: string;
    full_name?: string;
    email?: string;
  }) => request<{ success: boolean; message: string; user: AuthUser }>('/auth/users', {
    method: 'POST',
    body: JSON.stringify(payload)
  }),

  updateUserStatus: (userId: string, status: 'Active' | 'Inactive' | 'Suspended') =>
    request<{ success: boolean; message: string; user: AuthUser }>(`/auth/users/${encodeURIComponent(userId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status })
    }),

  changePassword: (payload: { current_password: string; new_password: string }) =>
    request<{ success: boolean; message: string; user: AuthUser }>('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify(payload)
    }),

  resetUserPassword: (userId: string, newPassword?: string) =>
    request<{ success: boolean; message: string; user: AuthUser; temporary_password?: string }>(
      `/auth/users/${encodeURIComponent(userId)}/reset-password`,
      {
        method: 'POST',
        body: JSON.stringify(newPassword ? { new_password: newPassword } : {})
      }
    ),

  provisionAdmin: (payload?: {
    username?: string;
    password?: string;
    full_name?: string;
    email?: string;
  }) => request<{
    success: boolean;
    message: string;
    user: AuthUser;
    temporary_password?: string;
  }>('/auth/provision-admin', {
    method: 'POST',
    body: JSON.stringify(payload || {})
  }),

  // 1. Health check
  getHealth: () => request<{
    status: string;
    database: { connected: boolean; message: string; target_database: string };
    uptime_seconds: number;
    team: string;
  }>('/health'),

  // 2. Dashboard summary
  getDashboardSummary: (locationId?: string) => {
    const query = locationId && locationId !== 'all' ? `?location_id=${encodeURIComponent(locationId)}` : '';
    return request<DashboardSummaryData>(`/dashboard/summary${query}`);
  },

  // 3. Locations
  getLocations: () => request<{
    location_id: string;
    location_name: string;
    location_type: string;
    city: string;
    total_stock: number;
    active_skus: number;
  }[]>('/locations'),

  // 4. Products
  getProducts: (params?: { category?: string; search?: string; location_id?: string; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.category && params.category !== 'All') q.set('category', params.category);
    if (params?.search) q.set('search', params.search);
    if (params?.location_id && params.location_id !== 'all') q.set('location_id', params.location_id);
    if (params?.limit) q.set('limit', String(params.limit));
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<any[]>(`/products${qs}`);
  },

  createProduct: (payload: {
    sku?: string;
    product_name: string;
    category: string;
    brand?: string;
    style_code?: string;
    colour?: string;
    size?: string;
    price_inr?: number;
    reorder_level?: number;
    initial_stock?: number;
    initial_location_id?: string;
  }) => {
    return request<{
      success: boolean;
      message: string;
      product: any;
      allocations?: any[];
    }>('/products', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  // 5. Inventory Matrix
  getInventoryMatrix: (params?: { search?: string; category?: string; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.search) q.set('search', params.search);
    if (params?.category && params.category !== 'All') q.set('category', params.category);
    if (params?.limit) q.set('limit', String(params.limit));
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<any[]>(`/inventory/matrix${qs}`);
  },

  // 5a. Detailed Inventory Allocations (E1)
  getInventory: (params?: {
    sku?: string;
    location_id?: string;
    category?: string;
    search?: string;
    stock_status?: string;
    limit?: number;
    skip?: number;
  }) => {
    const q = new URLSearchParams();
    if (params?.sku) q.set('sku', params.sku);
    if (params?.location_id && params.location_id !== 'all') q.set('location_id', params.location_id);
    if (params?.category && params.category !== 'All') q.set('category', params.category);
    if (params?.search) q.set('search', params.search);
    if (params?.stock_status && params.stock_status !== 'all') q.set('stock_status', params.stock_status);
    if (params?.limit) q.set('limit', String(params.limit));
    if (params?.skip) q.set('skip', String(params.skip));
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<any[]>(`/inventory${qs}`);
  },

  // 5a-2. Excess Stock Identification & Optimization (E6 / S0 Requirement)
  getExcessStock: (params?: {
    location_id?: string;
    category?: string;
    search?: string;
    sort_by?: string;
    sort_order?: string;
    limit?: number;
    skip?: number;
  }) => {
    const q = new URLSearchParams();
    if (params?.location_id && params.location_id !== 'all') q.set('location_id', params.location_id);
    if (params?.category && params.category !== 'All') q.set('category', params.category);
    if (params?.search) q.set('search', params.search);
    if (params?.sort_by) q.set('sort_by', params.sort_by);
    if (params?.sort_order) q.set('sort_order', params.sort_order);
    if (params?.limit !== undefined) q.set('limit', String(params.limit));
    if (params?.skip !== undefined) q.set('skip', String(params.skip));
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<ExcessStockResponse>(`/inventory/excess-stock${qs}`);
  },

  // 5b. Controlled Stock Adjustment (E1)
  adjustStock: (payload: {
    sku: string;
    location_id: string;
    quantity_delta?: number;
    new_quantity?: number;
    adjustment_type?: 'add' | 'remove';
    quantity?: number;
    reason: string;
    performed_by?: string;
    reference_id?: string;
  }) => {
    return request<{
      success: boolean;
      message: string;
      inventory: any;
      transaction: any;
    }>('/inventory/adjust', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  // 5c. Safe Inventory Deletion (E1 / FR-04)
  deleteInventoryRecord: (sku: string, location_id: string, reason?: string) => {
    return request<{
      success: boolean;
      message: string;
      transaction_id?: string;
    }>(`/inventory/${encodeURIComponent(sku)}/${encodeURIComponent(location_id)}`, {
      method: 'DELETE',
      body: JSON.stringify({ reason: reason || 'Zero-stock inventory record retired' })
    });
  },

  // 6. Stock Requests
  getStockRequests: (params?: { status?: string; location_id?: string; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.status && params.status !== 'all') q.set('status', params.status);
    if (params?.location_id && params.location_id !== 'all') q.set('location_id', params.location_id);
    if (params?.limit) q.set('limit', String(params.limit));
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<any[]>(`/stock-requests${qs}`);
  },

  // 6b. Create Stock Request (E2)
  createStockRequest: (payload: {
    sku: string;
    from_location_id: string;
    to_location_id: string;
    requested_quantity: number;
    priority?: string;
    reason: string;
    requested_by?: string;
    role?: string;
  }) => {
    return request<{
      success: boolean;
      message: string;
      request: any;
    }>('/stock-requests', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  // 6c. Approve Stock Request (E2)
  approveStockRequest: (requestId: string, payload?: {
    approved_by?: string;
    role?: string;
    notes?: string;
  }) => {
    return request<{
      success: boolean;
      message: string;
      request: any;
      reservation: any;
      transaction: any;
    }>(`/stock-requests/${encodeURIComponent(requestId)}/approve`, {
      method: 'POST',
      body: JSON.stringify(payload || { role: 'Warehouse Manager' })
    });
  },

  // 6d. Reject Stock Request (E2)
  rejectStockRequest: (requestId: string, payload: {
    reason: string;
    rejected_by?: string;
    role?: string;
  }) => {
    return request<{
      success: boolean;
      message: string;
      request: any;
    }>(`/stock-requests/${encodeURIComponent(requestId)}/reject`, {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  // 6e. Dispatch Stock Request (E2)
  dispatchStockRequest: (requestId: string, payload?: {
    dispatched_by?: string;
    carrier?: string;
    tracking_number?: string;
    role?: string;
  }) => {
    return request<{
      success: boolean;
      message: string;
      request: any;
      transfer: any;
      transaction: any;
    }>(`/stock-requests/${encodeURIComponent(requestId)}/dispatch`, {
      method: 'POST',
      body: JSON.stringify(payload || { role: 'Warehouse Manager' })
    });
  },

  // 7. Transfers
  getTransfers: (params?: { status?: string; location_id?: string; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.status && params.status !== 'all') q.set('status', params.status);
    if (params?.location_id && params.location_id !== 'all') q.set('location_id', params.location_id);
    if (params?.limit) q.set('limit', String(params.limit));
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<any[]>(`/transfers${qs}`);
  },

  // 7b. Receive Transfer (E2)
  receiveTransfer: (transferId: string, payload?: {
    received_by?: string;
    role?: string;
    notes?: string;
  }) => {
    return request<{
      success: boolean;
      message: string;
      transfer: any;
      request?: any;
      transaction: any;
    }>(`/transfers/${encodeURIComponent(transferId)}/receive`, {
      method: 'POST',
      body: JSON.stringify(payload || { role: 'Store Manager' })
    });
  },

  // 7c. Stock Reservations (E2)
  getReservations: (params?: { request_id?: string; status?: string; sku?: string; warehouse_id?: string }) => {
    const q = new URLSearchParams();
    if (params?.status && params.status !== 'all') q.set('status', params.status);
    if (params?.request_id) q.set('request_id', params.request_id);
    if (params?.sku) q.set('sku', params.sku);
    if (params?.warehouse_id && params.warehouse_id !== 'all') q.set('warehouse_id', params.warehouse_id);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<any[]>(`/reservations${qs}`);
  },

  // 8. Transactions
  getTransactions: (params?: { type?: string; location_id?: string; search?: string; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.type && params.type !== 'all') q.set('type', params.type);
    if (params?.location_id && params.location_id !== 'all') q.set('location_id', params.location_id);
    if (params?.search) q.set('search', params.search);
    if (params?.limit) q.set('limit', String(params.limit));
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<any[]>(`/transactions${qs}`);
  },

  // 9. Low Stock
  getLowStock: (params?: { location_id?: string }) => {
    const q = new URLSearchParams();
    if (params?.location_id && params.location_id !== 'all') q.set('location_id', params.location_id);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<any[]>(`/low-stock${qs}`);
  },

  // 10. Consistency Engine (E3)
  getConsistencyAudit: (params?: { category?: string; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.category && params.category !== 'all') q.set('category', params.category);
    if (params?.limit) q.set('limit', String(params.limit));
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<ConsistencyAuditReport>(`/consistency/audit${qs}`);
  },

  repairConsistency: (payload: ConsistencyRepairPayload) => {
    return request<{
      success: boolean;
      message: string;
      inventory?: any;
      request?: any;
      reservation?: any;
      transaction?: any;
    }>('/consistency/repair', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  // 11. Supplier Management (E5.1)
  getSuppliers: (params?: { status?: string; search?: string }) => {
    const q = new URLSearchParams();
    if (params?.status && params.status !== 'all') q.set('status', params.status);
    if (params?.search) q.set('search', params.search);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<{
      success: boolean;
      count: number;
      suppliers: Supplier[];
    }>(`/suppliers${qs}`);
  },

  getSupplierById: (supplierId: string) => {
    return request<{
      success: boolean;
      supplier: Supplier;
    }>(`/suppliers/${encodeURIComponent(supplierId)}`);
  },

  createSupplier: (payload: CreateSupplierPayload) => {
    return request<{
      success: boolean;
      message: string;
      supplier: Supplier;
    }>('/suppliers', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  updateSupplier: (supplierId: string, payload: UpdateSupplierPayload) => {
    return request<{
      success: boolean;
      message: string;
      supplier: Supplier;
    }>(`/suppliers/${encodeURIComponent(supplierId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload)
    });
  },

  updateSupplierStatus: (supplierId: string, status: 'Active' | 'Inactive') => {
    return request<{
      success: boolean;
      message: string;
      supplier: Supplier;
    }>(`/suppliers/${encodeURIComponent(supplierId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status })
    });
  },

  // 12. Purchase Order Management (E5.2)
  getPurchaseOrders: (params?: {
    status?: string;
    supplier_id?: string;
    destination_location_id?: string;
    search?: string;
  }) => {
    const q = new URLSearchParams();
    if (params?.status && params.status !== 'all') q.set('status', params.status);
    if (params?.supplier_id && params.supplier_id !== 'all') q.set('supplier_id', params.supplier_id);
    if (params?.destination_location_id && params.destination_location_id !== 'all') q.set('destination_location_id', params.destination_location_id);
    if (params?.search) q.set('search', params.search);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<{
      success: boolean;
      count: number;
      purchase_orders: PurchaseOrder[];
    }>(`/purchase-orders${qs}`);
  },

  getPurchaseOrderById: (poId: string) => {
    return request<{
      success: boolean;
      purchase_order: PurchaseOrder;
    }>(`/purchase-orders/${encodeURIComponent(poId)}`);
  },

  createPurchaseOrder: (payload: CreatePurchaseOrderPayload) => {
    return request<{
      success: boolean;
      message: string;
      purchase_order: PurchaseOrder;
    }>('/purchase-orders', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  updatePurchaseOrder: (poId: string, payload: UpdatePurchaseOrderPayload) => {
    return request<{
      success: boolean;
      message: string;
      purchase_order: PurchaseOrder;
    }>(`/purchase-orders/${encodeURIComponent(poId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload)
    });
  },

  submitPurchaseOrder: (poId: string) => {
    return request<{
      success: boolean;
      message: string;
      purchase_order: PurchaseOrder;
    }>(`/purchase-orders/${encodeURIComponent(poId)}/submit`, {
      method: 'POST'
    });
  },

  approvePurchaseOrder: (poId: string) => {
    return request<{
      success: boolean;
      message: string;
      purchase_order: PurchaseOrder;
    }>(`/purchase-orders/${encodeURIComponent(poId)}/approve`, {
      method: 'POST'
    });
  },

  rejectPurchaseOrder: (poId: string, rejection_reason: string) => {
    return request<{
      success: boolean;
      message: string;
      purchase_order: PurchaseOrder;
    }>(`/purchase-orders/${encodeURIComponent(poId)}/reject`, {
      method: 'POST',
      body: JSON.stringify({ rejection_reason })
    });
  },

  cancelPurchaseOrder: (poId: string, reason?: string) => {
    return request<{
      success: boolean;
      message: string;
      purchase_order: PurchaseOrder;
    }>(`/purchase-orders/${encodeURIComponent(poId)}/cancel`, {
      method: 'POST',
      body: JSON.stringify({ reason })
    });
  },

  // 13. Goods Receipts & Inward Stock (E5.3)
  getGoodsReceipts: (params?: {
    warehouse_id?: string;
    purchase_order_id?: string;
    supplier_id?: string;
    search?: string;
    start_date?: string;
    end_date?: string;
  }) => {
    const q = new URLSearchParams();
    if (params?.warehouse_id && params.warehouse_id !== 'all') q.set('warehouse_id', params.warehouse_id);
    if (params?.purchase_order_id) q.set('purchase_order_id', params.purchase_order_id);
    if (params?.supplier_id && params.supplier_id !== 'all') q.set('supplier_id', params.supplier_id);
    if (params?.search) q.set('search', params.search);
    if (params?.start_date) q.set('start_date', params.start_date);
    if (params?.end_date) q.set('end_date', params.end_date);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<{
      success: boolean;
      count: number;
      goods_receipts: GoodsReceipt[];
    }>(`/goods-receipts${qs}`);
  },

  getGoodsReceiptById: (receiptId: string) => {
    return request<{
      success: boolean;
      goods_receipt: GoodsReceipt;
    }>(`/goods-receipts/${encodeURIComponent(receiptId)}`);
  },

  getEligiblePurchaseOrders: (warehouseId?: string) => {
    const q = new URLSearchParams();
    if (warehouseId && warehouseId !== 'all') q.set('warehouse_id', warehouseId);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<{
      success: boolean;
      count: number;
      purchase_orders: PurchaseOrder[];
    }>(`/goods-receipts/eligible-pos${qs}`);
  },

  createGoodsReceipt: (payload: CreateGoodsReceiptPayload) => {
    return request<{
      success: boolean;
      message: string;
      goods_receipt: GoodsReceipt;
      purchase_order_status: string;
      purchase_order: PurchaseOrder;
    }>('/goods-receipts', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  // 14. Supplier Invoices & Payments (E5.4)
  getSupplierInvoices: (params?: {
    supplier_id?: string;
    purchase_order_id?: string;
    warehouse_id?: string;
    payment_status?: string;
    search?: string;
    start_date?: string;
    end_date?: string;
  }) => {
    const q = new URLSearchParams();
    if (params?.supplier_id && params.supplier_id !== 'all') q.set('supplier_id', params.supplier_id);
    if (params?.purchase_order_id) q.set('purchase_order_id', params.purchase_order_id);
    if (params?.warehouse_id && params.warehouse_id !== 'all') q.set('warehouse_id', params.warehouse_id);
    if (params?.payment_status && params.payment_status !== 'all') q.set('payment_status', params.payment_status);
    if (params?.search) q.set('search', params.search);
    if (params?.start_date) q.set('start_date', params.start_date);
    if (params?.end_date) q.set('end_date', params.end_date);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<{
      success: boolean;
      count: number;
      invoices: SupplierInvoice[];
    }>(`/supplier-invoices${qs}`);
  },

  getSupplierInvoiceById: (invoiceId: string) => {
    return request<{
      success: boolean;
      invoice: SupplierInvoice;
    }>(`/supplier-invoices/${encodeURIComponent(invoiceId)}`);
  },

  getInvoicingCandidates: (params?: { supplier_id?: string; warehouse_id?: string }) => {
    const q = new URLSearchParams();
    if (params?.supplier_id && params.supplier_id !== 'all') q.set('supplier_id', params.supplier_id);
    if (params?.warehouse_id && params.warehouse_id !== 'all') q.set('warehouse_id', params.warehouse_id);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<{
      success: boolean;
      count: number;
      candidates: {
        purchase_order: PurchaseOrder;
        goods_receipts: GoodsReceipt[];
        existing_invoices_count: number;
      }[];
    }>(`/supplier-invoices/candidates${qs}`);
  },

  createSupplierInvoice: (payload: CreateSupplierInvoicePayload) => {
    return request<{
      success: boolean;
      message: string;
      invoice: SupplierInvoice;
    }>('/supplier-invoices', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  getSupplierPayments: (params?: {
    invoice_id?: string;
    supplier_id?: string;
    payment_method?: string;
    search?: string;
    start_date?: string;
    end_date?: string;
  }) => {
    const q = new URLSearchParams();
    if (params?.invoice_id) q.set('invoice_id', params.invoice_id);
    if (params?.supplier_id && params.supplier_id !== 'all') q.set('supplier_id', params.supplier_id);
    if (params?.payment_method && params.payment_method !== 'all') q.set('payment_method', params.payment_method);
    if (params?.search) q.set('search', params.search);
    if (params?.start_date) q.set('start_date', params.start_date);
    if (params?.end_date) q.set('end_date', params.end_date);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<{
      success: boolean;
      count: number;
      payments: SupplierPayment[];
    }>(`/supplier-payments${qs}`);
  },

  getSupplierPaymentById: (paymentId: string) => {
    return request<{
      success: boolean;
      payment: SupplierPayment;
    }>(`/supplier-payments/${encodeURIComponent(paymentId)}`);
  },

  createSupplierPayment: (payload: CreateSupplierPaymentPayload) => {
    return request<{
      success: boolean;
      message: string;
      payment: SupplierPayment;
      invoice: SupplierInvoice;
    }>('/supplier-payments', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  getSupplierFinancialSummary: (supplierId: string) => {
    return request<SupplierFinancialSummary & { success: boolean }>(
      `/suppliers/${encodeURIComponent(supplierId)}/financial-summary`
    );
  },

  getSupplierPurchaseHistory: (supplierId: string) => {
    return request<{
      success: boolean;
      supplier: any;
      count: number;
      history: SupplierPurchaseHistoryItem[];
    }>(`/suppliers/${encodeURIComponent(supplierId)}/purchase-history`);
  },

  getGlobalSupplierFinancialSummary: () => {
    return request<{
      success: boolean;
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
      suppliers_breakdown: {
        supplier_id: string;
        supplier_name: string;
        total_invoiced: number;
        total_paid: number;
        total_credited?: number;
        total_outstanding: number;
        invoices_count: number;
        credits_count?: number;
      }[];
    }>('/supplier-financial-summary');
  },

  getSupplierCredits: (params?: {
    supplier_id?: string;
    invoice_id?: string;
    purchase_order_id?: string;
    return_id?: string;
    status?: string;
  }) => {
    const q = new URLSearchParams();
    if (params?.supplier_id && params.supplier_id !== 'all') q.set('supplier_id', params.supplier_id);
    if (params?.invoice_id) q.set('invoice_id', params.invoice_id);
    if (params?.purchase_order_id) q.set('purchase_order_id', params.purchase_order_id);
    if (params?.return_id) q.set('return_id', params.return_id);
    if (params?.status && params.status !== 'all') q.set('status', params.status);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<{
      success: boolean;
      count: number;
      credits: SupplierCredit[];
    }>(`/supplier-credits${qs}`);
  },

  // ==========================================
  // E5.5 – Supplier Returns API Methods
  // ==========================================

  getSupplierReturns: (params?: {
    status?: string;
    warehouse_id?: string;
    supplier_id?: string;
    purchase_order_id?: string;
    goods_receipt_id?: string;
    search?: string;
    page?: number;
    limit?: number;
  }) => {
    const q = new URLSearchParams();
    if (params?.status && params.status !== 'all') q.set('status', params.status);
    if (params?.warehouse_id && params.warehouse_id !== 'all') q.set('warehouse_id', params.warehouse_id);
    if (params?.supplier_id && params.supplier_id !== 'all') q.set('supplier_id', params.supplier_id);
    if (params?.purchase_order_id) q.set('purchase_order_id', params.purchase_order_id);
    if (params?.goods_receipt_id) q.set('goods_receipt_id', params.goods_receipt_id);
    if (params?.search) q.set('search', params.search);
    if (params?.page) q.set('page', String(params.page));
    if (params?.limit) q.set('limit', String(params.limit));
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<{
      success: boolean;
      count: number;
      page: number;
      limit: number;
      returns: SupplierReturn[];
    }>(`/supplier-returns${qs}`);
  },

  getSupplierReturnById: (returnId: string) => {
    return request<{
      success: boolean;
      supplier_return: SupplierReturn;
    }>(`/supplier-returns/${encodeURIComponent(returnId)}`);
  },

  createSupplierReturn: (payload: CreateSupplierReturnPayload) => {
    return request<{
      success: boolean;
      message: string;
      supplier_return: SupplierReturn;
    }>('/supplier-returns', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  updateSupplierReturn: (returnId: string, payload: UpdateSupplierReturnPayload) => {
    return request<{
      success: boolean;
      message: string;
      supplier_return: SupplierReturn;
    }>(`/supplier-returns/${encodeURIComponent(returnId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload)
    });
  },

  submitSupplierReturn: (returnId: string) => {
    return request<{
      success: boolean;
      message: string;
      supplier_return: SupplierReturn;
    }>(`/supplier-returns/${encodeURIComponent(returnId)}/submit`, {
      method: 'POST'
    });
  },

  approveSupplierReturn: (returnId: string) => {
    return request<{
      success: boolean;
      message: string;
      supplier_return: SupplierReturn;
    }>(`/supplier-returns/${encodeURIComponent(returnId)}/approve`, {
      method: 'POST'
    });
  },

  rejectSupplierReturn: (returnId: string, rejectionReason: string) => {
    return request<{
      success: boolean;
      message: string;
      supplier_return: SupplierReturn;
    }>(`/supplier-returns/${encodeURIComponent(returnId)}/reject`, {
      method: 'POST',
      body: JSON.stringify({ rejection_reason: rejectionReason })
    });
  },

  cancelSupplierReturn: (returnId: string, cancellationReason?: string) => {
    return request<{
      success: boolean;
      message: string;
      supplier_return: SupplierReturn;
    }>(`/supplier-returns/${encodeURIComponent(returnId)}/cancel`, {
      method: 'POST',
      body: JSON.stringify({ cancellation_reason: cancellationReason || 'Cancelled by user' })
    });
  },

  dispatchSupplierReturn: (returnId: string) => {
    return request<{
      success: boolean;
      message: string;
      supplier_return: SupplierReturn;
    }>(`/supplier-returns/${encodeURIComponent(returnId)}/dispatch`, {
      method: 'POST'
    });
  },

  getSupplierReturnHistory: (returnId: string, sortOrder: 'asc' | 'desc' = 'desc') => {
    return request<{
      success: boolean;
      return_id: string;
      total_events: number;
      audit_history: SupplierReturnAuditEvent[];
    }>(`/supplier-returns/${encodeURIComponent(returnId)}/history?sort_order=${sortOrder}`);
  },

  getSupplierReturnAuditEvents: (params?: {
    return_id?: string;
    supplier_id?: string;
    event_type?: string;
    user_id?: string;
    username?: string;
    warehouse_id?: string;
    start_date?: string;
    end_date?: string;
    page?: number;
    limit?: number;
    sort_order?: 'asc' | 'desc';
  }) => {
    const q = new URLSearchParams();
    if (params?.return_id) q.set('return_id', params.return_id);
    if (params?.supplier_id && params.supplier_id !== 'all') q.set('supplier_id', params.supplier_id);
    if (params?.event_type && params.event_type !== 'all') q.set('event_type', params.event_type);
    if (params?.user_id) q.set('user_id', params.user_id);
    if (params?.username) q.set('username', params.username);
    if (params?.warehouse_id && params.warehouse_id !== 'all') q.set('warehouse_id', params.warehouse_id);
    if (params?.start_date) q.set('start_date', params.start_date);
    if (params?.end_date) q.set('end_date', params.end_date);
    if (params?.page) q.set('page', String(params.page));
    if (params?.limit) q.set('limit', String(params.limit));
    if (params?.sort_order) q.set('sort_order', params.sort_order);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<{
      success: boolean;
      page: number;
      limit: number;
      total: number;
      total_pages: number;
      events: SupplierReturnAuditEvent[];
    }>(`/supplier-returns/audit-events${qs}`);
  },

  getSupplierReturnTracking: (returnId: string) => {
    return request<{
      success: boolean;
      tracking: SupplierReturnTracking;
    }>(`/supplier-returns/${encodeURIComponent(returnId)}/tracking`);
  },

  getSupplierReturnsSummary: (params?: {
    warehouse_id?: string;
    supplier_id?: string;
    start_date?: string;
    end_date?: string;
  }) => {
    const q = new URLSearchParams();
    if (params?.warehouse_id && params.warehouse_id !== 'all') q.set('warehouse_id', params.warehouse_id);
    if (params?.supplier_id && params.supplier_id !== 'all') q.set('supplier_id', params.supplier_id);
    if (params?.start_date) q.set('start_date', params.start_date);
    if (params?.end_date) q.set('end_date', params.end_date);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return request<{
      success: boolean;
      summary: SupplierReturnsSummary;
    }>(`/supplier-returns/reports/summary${qs}`);
  }
};
