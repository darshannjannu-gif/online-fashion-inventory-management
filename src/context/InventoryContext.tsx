import React, { createContext, useContext, useState, useEffect, useMemo, useCallback } from 'react';
import {
  Location,
  ProductSKU,
  InventoryItem,
  StockRequest,
  StockTransfer,
  StockTransaction,
  LowStockItem,
  DashboardSummaryData,
  ConsistencyAuditReport,
  ConsistencyRepairPayload,
  AuthUser
} from '../types/inventory';
import { api, tokenStorage } from '../services/api';

export type NavigationPage =
  | 'dashboard'
  | 'products'
  | 'inventory'
  | 'requests'
  | 'transfers'
  | 'suppliers'
  | 'purchase_orders'
  | 'goods_receipts'
  | 'supplier_returns'
  | 'supplier_invoices'
  | 'supplier_payments'
  | 'financial_summary'
  | 'locations'
  | 'history'
  | 'users';

interface InventoryContextType {
  // Live Database States
  locations: Location[];
  products: ProductSKU[];
  requests: StockRequest[];
  transfers: StockTransfer[];
  transactions: StockTransaction[];
  lowStockItems: LowStockItem[];
  dashboardData: DashboardSummaryData | null;
  matrixData: any[];

  // App UI States
  selectedLocationId: string;
  setSelectedLocationId: (id: string) => void;
  activePage: NavigationPage;
  setActivePage: (page: NavigationPage) => void;
  activePOForReceipt: string | null;
  setActivePOForReceipt: (id: string | null) => void;
  isSidebarCollapsed: boolean;
  setIsSidebarCollapsed: React.Dispatch<React.SetStateAction<boolean>>;
  globalSearch: string;
  setGlobalSearch: (q: string) => void;

  // Authentication & Session (E4 Stage 2)
  currentUser: AuthUser | null;
  isAuthenticated: boolean;
  isAuthChecking: boolean;
  login: (username: string, password: string) => Promise<{ success: boolean; message: string }>;
  logout: () => void;
  isAuthModalOpen: boolean;
  setIsAuthModalOpen: (open: boolean) => void;

  // Status & Connectivity
  isLoading: boolean;
  error: string | null;
  isBackendConnected: boolean;
  refreshData: () => Promise<void>;
  toast: string | null;
  showToast: (msg: string) => void;

  // Computed live metrics
  metrics: {
    totalSKUs: number;
    totalStockUnits: number;
    lowStockSKUs: number;
    excessStockCount: number;
    pendingRequests: number;
    activeTransfers: number;
    totalValuation: number;
  };
  getProductStock: (productIdOrSku: string, locationId?: string) => number;
  detailedInventory: InventoryItem[];
  inventory: InventoryItem[];
  addProduct: (product: any) => Promise<{ success: boolean; message: string }>;
  deleteInventoryRecord: (
    sku: string,
    locationId: string,
    reason?: string
  ) => Promise<{ success: boolean; message: string }>;
  adjustStock: (
    skuOrId: string,
    locationIdOrDelta: any,
    deltaOrReason?: any,
    reasonOrPerformed?: string,
    performedBy?: string
  ) => Promise<{ success: boolean; message: string }>;
  createStockRequest: (payload: {
    sku: string;
    fromLocationId: string;
    toLocationId: string;
    quantity: number;
    priority?: string;
    reason: string;
    requestedBy?: string;
    role?: string;
  }) => Promise<{ success: boolean; message: string; request?: any }>;
  approveStockRequest: (
    requestId: string,
    payload?: { approvedBy?: string; role?: string; notes?: string }
  ) => Promise<{ success: boolean; message: string }>;
  rejectStockRequest: (
    requestId: string,
    payload: { reason: string; rejectedBy?: string; role?: string }
  ) => Promise<{ success: boolean; message: string }>;
  dispatchStockRequest: (
    requestId: string,
    payload?: { dispatchedBy?: string; carrier?: string; trackingNumber?: string; role?: string }
  ) => Promise<{ success: boolean; message: string }>;
  receiveTransfer: (
    transferId: string,
    payload?: { receivedBy?: string; role?: string; notes?: string }
  ) => Promise<{ success: boolean; message: string }>;
  createTransfer: (transfer: any) => Promise<{ success: boolean; message: string }>;
  runConsistencyAudit: (category?: string) => Promise<ConsistencyAuditReport>;
  repairConsistency: (payload: ConsistencyRepairPayload) => Promise<{ success: boolean; message: string }>;
}

const InventoryContext = createContext<InventoryContextType | undefined>(undefined);

export const InventoryProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [locations, setLocations] = useState<Location[]>([]);
  const [products, setProducts] = useState<ProductSKU[]>([]);
  const [requests, setRequests] = useState<StockRequest[]>([]);
  const [transfers, setTransfers] = useState<StockTransfer[]>([]);
  const [transactions, setTransactions] = useState<StockTransaction[]>([]);
  const [lowStockItems, setLowStockItems] = useState<LowStockItem[]>([]);
  const [dashboardData, setDashboardData] = useState<DashboardSummaryData | null>(null);
  const [matrixData, setMatrixData] = useState<any[]>([]);
  const [detailedInventory, setDetailedInventory] = useState<InventoryItem[]>([]);

  const [selectedLocationId, setSelectedLocationId] = useState<string>('all');
  const [activePage, setActivePage] = useState<NavigationPage>('dashboard');
  const [activePOForReceipt, setActivePOForReceipt] = useState<string | null>(null);
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState<boolean>(false);
  const [globalSearch, setGlobalSearch] = useState<string>('');

  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [isBackendConnected, setIsBackendConnected] = useState<boolean>(false);
  const [toast, setToast] = useState<string | null>(null);

  // Authentication & Session States (E4 Stage 2)
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(tokenStorage.getUser());
  const [isAuthModalOpen, setIsAuthModalOpen] = useState<boolean>(false);
  const [isAuthChecking, setIsAuthChecking] = useState<boolean>(!!tokenStorage.getToken());
  const isAuthenticated = !!currentUser;

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => {
      setToast((curr) => (curr === msg ? null : curr));
    }, 3800);
  }, []);

  // Validate active token on initial mount
  useEffect(() => {
    const token = tokenStorage.getToken();
    if (token) {
      setIsAuthChecking(true);
      api.getMe()
        .then((res) => {
          if (res.user) {
            setCurrentUser(res.user);
            tokenStorage.setUser(res.user);
          } else {
            tokenStorage.clear();
            setCurrentUser(null);
          }
        })
        .catch(() => {
          // Token expired or invalid
          tokenStorage.clear();
          setCurrentUser(null);
        })
        .finally(() => {
          setIsAuthChecking(false);
        });
    } else {
      setIsAuthChecking(false);
    }
  }, []);

  const login = useCallback(async (username: string, pass: string): Promise<{ success: boolean; message: string }> => {
    try {
      const res = await api.login({ username, password: pass });
      tokenStorage.setToken(res.token);
      tokenStorage.setUser(res.user);
      setCurrentUser(res.user);
      showToast(`Welcome back, ${res.user.full_name || res.user.username} (${res.user.role})`);
      return { success: true, message: 'Authentication successful' };
    } catch (err: any) {
      const msg = err.message || 'Login failed';
      return { success: false, message: msg };
    }
  }, [showToast]);

  const logout = useCallback(() => {
    tokenStorage.clear();
    setCurrentUser(null);
    setActivePage('dashboard');
    setIsAuthModalOpen(false);
    showToast('Signed out successfully.');
  }, [showToast]);

  const handleSessionExpired = useCallback((message?: string) => {
    tokenStorage.clear();
    setCurrentUser(null);
    setActivePage('dashboard');
    setIsAuthModalOpen(false);
    showToast(message || 'Session expired. Please sign in again.');
  }, [showToast]);

  // Fetch all primary datasets from the Flask + MongoDB backend
  const loadBackendData = useCallback(async (locId: string) => {
    setIsLoading(true);
    setError(null);

    try {
      // 1. Fetch health check to confirm database connection
      const health = await api.getHealth();
      setIsBackendConnected(health.database.connected);

      // 2. Fetch dashboard summary (scoped to selected location)
      const summary = await api.getDashboardSummary(locId);
      setDashboardData(summary);

      // 3. Fetch locations
      const rawLocs = await api.getLocations();
      const mappedLocs: Location[] = rawLocs.map((l) => ({
        id: l.location_id,
        name: l.location_name,
        code: l.location_id,
        type: l.location_type,
        city: l.city,
        currentStock: l.total_stock,
        activeSKUs: l.active_skus,
        status: 'active'
      }));
      setLocations(mappedLocs);

      // 4. Fetch products catalog
      const rawProducts = await api.getProducts({ location_id: locId, limit: 350 });
      const mappedProducts: ProductSKU[] = rawProducts.map((p) => ({
        id: p.variant_id || p.sku,
        sku: p.sku,
        name: p.product_name,
        category: p.category,
        brand: p.brand,
        colorName: p.colour,
        sizes: [p.size],
        retailPrice: p.price_inr,
        minSafetyStock: p.reorder_level || 12,
        totalStock: p.total_stock || 0,
        variantId: p.variant_id,
        styleCode: p.style_code,
        status: (p.total_stock || 0) <= (p.reorder_level || 12) ? 'low_stock' : 'active'
      }));
      setProducts(mappedProducts);

      // 5. Fetch stock requests
      const rawRequests = await api.getStockRequests({ location_id: locId, limit: 150 });
      const mappedRequests: StockRequest[] = rawRequests.map((r) => ({
        id: r.request_id,
        requestNumber: r.request_id,
        fromLocationId: r.from_location_id,
        fromLocationName: r.from_location,
        toLocationId: r.to_location_id,
        toLocationName: r.to_location,
        sku: r.sku,
        quantity: r.requested_quantity,
        availableAtRequest: r.available_at_request,
        priority: r.priority,
        status: r.status,
        requestedBy: r.requested_by,
        requestDate: r.request_date ? r.request_date.split('T')[0] : 'N/A',
        reason: r.reason,
        notes: r.reason || r.notes,
        rejectionReason: r.rejection_reason,
        approvedBy: r.approved_by,
        approvalDate: r.approval_date ? r.approval_date.split('T')[0] : undefined,
        dispatchedBy: r.dispatched_by,
        dispatchDate: r.dispatch_date ? r.dispatch_date.split('T')[0] : undefined,
        receivedBy: r.received_by,
        receiveDate: r.receive_date ? r.receive_date.split('T')[0] : undefined,
        transferId: r.transfer_id,
        reservationId: r.reservation_id
      }));
      setRequests(mappedRequests);

      // 6. Fetch transfers
      const rawTransfers = await api.getTransfers({ location_id: locId, limit: 100 });
      const mappedTransfers: StockTransfer[] = rawTransfers.map((t) => ({
        id: t.transfer_id,
        transferNumber: t.transfer_id,
        originLocationId: t.from_location_id,
        destinationLocationId: t.to_location_id,
        sku: t.sku,
        quantity: t.quantity,
        status: t.status,
        departureDate: t.dispatch_date ? t.dispatch_date.split('T')[0] : 'N/A',
        receiveDate: t.receive_date ? t.receive_date.split('T')[0] : null,
        carrier: t.carrier,
        trackingNumber: t.tracking_number,
        initiatedBy: t.dispatched_by
      }));
      setTransfers(mappedTransfers);

      // 7. Fetch transactions
      const rawTransactions = await api.getTransactions({ location_id: locId, limit: 150 });
      const mappedTransactions: StockTransaction[] = rawTransactions.map((tx) => ({
        id: tx.transaction_id,
        timestamp: tx.timestamp ? tx.timestamp.replace('T', ' ') : 'N/A',
        type: tx.transaction_type,
        sku: tx.sku,
        variantId: tx.variant_id,
        quantity: tx.quantity_change,
        locationId: tx.location_id,
        locationName: tx.location_name,
        reference: tx.reference_id,
        performedBy: tx.performed_by
      }));
      setTransactions(mappedTransactions);

      // 8. Fetch inventory matrix
      const matrix = await api.getInventoryMatrix({ limit: 120 });
      setMatrixData(matrix);

      // 8b. Fetch detailed inventory allocations with available quantity (E1)
      const rawInventory = await api.getInventory({ location_id: locId, limit: 300 });
      const mappedInventory: InventoryItem[] = rawInventory.map((i) => ({
        id: i.inventory_id || `${i.sku}_${i.location_id}`,
        inventoryId: i.inventory_id,
        sku: i.sku,
        variantId: i.variant_id,
        locationId: i.location_id,
        locationName: i.location_name,
        locationType: i.location_type,
        city: i.city,
        quantity: i.quantity_on_hand,
        reserved: i.reserved_quantity,
        quantityOnHand: i.quantity_on_hand,
        reservedQuantity: i.reserved_quantity,
        availableQuantity: i.available_quantity,
        reorderLevel: i.reorder_level,
        productName: i.product_name,
        category: i.category,
        brand: i.brand,
        size: i.size,
        colour: i.colour,
        priceInr: i.price_inr,
        stockStatus: i.stock_status,
        lastUpdated: i.last_updated ? i.last_updated.replace('T', ' ') : ''
      }));
      setDetailedInventory(mappedInventory);

      // 9. Fetch low stock items
      const rawLowStock = await api.getLowStock({ location_id: locId });
      setLowStockItems(rawLowStock.map((ls) => ({
        sku: ls.sku,
        variantId: ls.variant_id,
        locationId: ls.location_id,
        locationName: ls.location_name,
        quantityOnHand: ls.quantity_on_hand,
        reservedQuantity: ls.reserved_quantity,
        reorderLevel: ls.reorder_level,
        stockStatus: ls.stock_status,
        lastUpdated: ls.last_updated ? ls.last_updated.split('T')[0] : ''
      })));

      setIsLoading(false);
    } catch (err: any) {
      if (err.status === 401) {
        setIsLoading(false);
        handleSessionExpired('Your session has expired. Please sign in again.');
        return;
      }
      console.error('Failed to load database data from Flask backend:', err);
      setError(err.message || 'Failed to connect to backend server');
      setIsLoading(false);
      setIsBackendConnected(false);
    }
  }, [handleSessionExpired]);

  // Initial load and whenever location filter changes (only when authenticated)
  useEffect(() => {
    if (isAuthenticated) {
      loadBackendData(selectedLocationId);
    } else {
      setIsLoading(false);
    }
  }, [selectedLocationId, isAuthenticated, loadBackendData]);

  // Real-time stock lookup helper
  const getProductStock = useCallback((skuOrId: string): number => {
    const prod = products.find((p) => p.sku === skuOrId || p.id === skuOrId);
    return prod?.totalStock || 0;
  }, [products]);

  // Live metrics derived from dashboardData
  const metrics = useMemo(() => {
    if (dashboardData?.metrics) {
      return {
        totalSKUs: dashboardData.metrics.total_skus,
        totalStockUnits: dashboardData.metrics.total_stock_units,
        lowStockSKUs: dashboardData.metrics.low_stock_count,
        excessStockCount: dashboardData.metrics.excess_stock_count ?? 0,
        pendingRequests: dashboardData.metrics.pending_requests_count,
        activeTransfers: dashboardData.metrics.active_transfers_count,
        totalValuation: dashboardData.metrics.total_valuation_inr
      };
    }
    return {
      totalSKUs: products.length,
      totalStockUnits: products.reduce((acc, p) => acc + (p.totalStock || 0), 0),
      lowStockSKUs: lowStockItems.length,
      excessStockCount: 0,
      pendingRequests: requests.filter((r) => r.status.toLowerCase() === 'pending').length,
      activeTransfers: transfers.filter((t) => t.status.toLowerCase() === 'dispatched').length,
      totalValuation: products.reduce((acc, p) => acc + (p.totalStock || 0) * p.retailPrice, 0)
    };
  }, [dashboardData, products, lowStockItems, requests, transfers]);

  // E1 / FR-02 & FR-04: Register New Product / SKU
  const addProduct = useCallback(
    async (productData: any): Promise<{ success: boolean; message: string }> => {
      try {
        const payload = {
          sku: productData.sku,
          product_name: productData.name || productData.product_name,
          category: productData.category,
          brand: productData.brand || 'Atelier',
          style_code: productData.style_code,
          colour: productData.colorName || productData.colour || 'Standard',
          size: Array.isArray(productData.sizes) ? productData.sizes[0] : (productData.size || 'M'),
          price_inr: productData.retailPrice !== undefined ? Number(productData.retailPrice) : (productData.price_inr !== undefined ? Number(productData.price_inr) : 999),
          reorder_level: productData.minSafetyStock !== undefined ? Number(productData.minSafetyStock) : (productData.reorder_level !== undefined ? Number(productData.reorder_level) : 12),
          initial_stock: productData.initialStock !== undefined ? Number(productData.initialStock) : (productData.initial_stock !== undefined ? Number(productData.initial_stock) : 0),
          initial_location_id: productData.initialLocation || productData.initial_location_id || 'WH01'
        };
        const res = await api.createProduct(payload);
        showToast(res.message || 'Product registered successfully');
        await loadBackendData(selectedLocationId);
        return { success: true, message: res.message || 'Product registered' };
      } catch (err: any) {
        const msg = err.message || 'Failed to create product';
        if (err.status === 401) {
          handleSessionExpired('Session expired. Please sign in again to register products.');
        } else {
          showToast(msg);
        }
        return { success: false, message: msg };
      }
    },
    [loadBackendData, selectedLocationId, showToast, handleSessionExpired]
  );

  // E1 / FR-04: Delete Zero-Stock Inventory Record safely
  const deleteInventoryRecord = useCallback(
    async (
      sku: string,
      locationId: string,
      reason?: string
    ): Promise<{ success: boolean; message: string }> => {
      try {
        const res = await api.deleteInventoryRecord(sku, locationId, reason);
        showToast(res.message || 'Inventory record deleted successfully');
        await loadBackendData(selectedLocationId);
        return { success: true, message: res.message || 'Inventory record deleted' };
      } catch (err: any) {
        const msg = err.message || 'Failed to delete inventory record';
        if (err.status === 401) {
          handleSessionExpired('Session expired. Please sign in again to delete inventory records.');
        } else {
          showToast(msg);
        }
        return { success: false, message: msg };
      }
    },
    [loadBackendData, selectedLocationId, showToast, handleSessionExpired]
  );

  // E1 - Controlled Stock Adjustment with real-time audit logging
  const adjustStock = useCallback(
    async (
      skuOrId: string,
      locationIdOrDelta: any,
      deltaOrReason?: any,
      reasonOrPerformed?: string,
      performedBy?: string
    ): Promise<{ success: boolean; message: string }> => {
      let targetSku = skuOrId;
      let targetLoc = typeof locationIdOrDelta === 'string' ? locationIdOrDelta : (selectedLocationId !== 'all' ? selectedLocationId : 'WH01');
      let targetDelta = 0;
      let targetReason = '';
      let targetOperator = performedBy || 'Store Manager';

      if (typeof locationIdOrDelta === 'string') {
        targetLoc = locationIdOrDelta;
        targetDelta = typeof deltaOrReason === 'number' ? deltaOrReason : 0;
        targetReason = typeof reasonOrPerformed === 'string' ? reasonOrPerformed : '';
      } else if (typeof locationIdOrDelta === 'number') {
        targetDelta = locationIdOrDelta;
        targetReason = typeof deltaOrReason === 'string' ? deltaOrReason : '';
        targetOperator = reasonOrPerformed || 'Store Manager';
      }

      // If skuOrId was a product ID or variant, resolve corresponding SKU
      const foundProduct = products.find((p) => p.id === skuOrId || p.sku === skuOrId);
      if (foundProduct) {
        targetSku = foundProduct.sku;
      }

      if (!targetReason || !targetReason.trim()) {
        const msg = 'Adjustment rejected: An audit reason is strictly required.';
        showToast(msg);
        return { success: false, message: msg };
      }

      try {
        const res = await api.adjustStock({
          sku: targetSku,
          location_id: targetLoc,
          quantity_delta: targetDelta,
          reason: targetReason,
          performed_by: targetOperator
        });

        showToast(res.message);
        // Refresh live data so dashboard, products, matrix, transactions, and low stock update immediately
        await loadBackendData(selectedLocationId);
        return { success: true, message: res.message };
      } catch (err: any) {
        const errMsg = err.message || 'Stock adjustment rejected by backend';
        if (err.status === 401) {
          handleSessionExpired('Session expired. Please sign in again to adjust stock.');
        } else {
          showToast(`Adjustment Failed: ${errMsg}`);
        }
        return { success: false, message: errMsg };
      }
    },
    [products, selectedLocationId, loadBackendData, showToast, handleSessionExpired]
  );

  // E2 - Create Stock Request
  const createStockRequest = useCallback(
    async (payload: {
      sku: string;
      fromLocationId: string;
      toLocationId: string;
      quantity: number;
      priority?: string;
      reason: string;
      requestedBy?: string;
      role?: string;
    }): Promise<{ success: boolean; message: string; request?: any }> => {
      try {
        const res = await api.createStockRequest({
          sku: payload.sku,
          from_location_id: payload.fromLocationId,
          to_location_id: payload.toLocationId,
          requested_quantity: payload.quantity,
          priority: payload.priority || 'Normal',
          reason: payload.reason,
          requested_by: payload.requestedBy || 'Store Manager',
          role: payload.role || 'Store Manager'
        });

        showToast(res.message);
        await loadBackendData(selectedLocationId);
        return { success: true, message: res.message, request: res.request };
      } catch (err: any) {
        const errMsg = err.message || 'Failed to submit stock request';
        if (err.status === 401) {
          handleSessionExpired('Session expired. Please sign in again to create stock requests.');
        } else {
          showToast(`Request Error: ${errMsg}`);
        }
        return { success: false, message: errMsg };
      }
    },
    [selectedLocationId, loadBackendData, showToast, handleSessionExpired]
  );

  // E2 - Approve Stock Request
  const approveStockRequest = useCallback(
    async (
      requestId: string,
      payload?: { approvedBy?: string; role?: string; notes?: string }
    ): Promise<{ success: boolean; message: string }> => {
      try {
        const res = await api.approveStockRequest(requestId, {
          approved_by: payload?.approvedBy || 'Warehouse Manager',
          role: payload?.role || 'Warehouse Manager',
          notes: payload?.notes
        });

        showToast(res.message);
        await loadBackendData(selectedLocationId);
        return { success: true, message: res.message };
      } catch (err: any) {
        const errMsg = err.message || 'Approval rejected by server';
        if (err.status === 401) {
          handleSessionExpired('Session expired. Please sign in again to approve requests.');
        } else {
          showToast(`Approval Failed: ${errMsg}`);
        }
        return { success: false, message: errMsg };
      }
    },
    [selectedLocationId, loadBackendData, showToast, handleSessionExpired]
  );

  // E2 - Reject Stock Request
  const rejectStockRequest = useCallback(
    async (
      requestId: string,
      payload: { reason: string; rejectedBy?: string; role?: string }
    ): Promise<{ success: boolean; message: string }> => {
      try {
        const res = await api.rejectStockRequest(requestId, {
          reason: payload.reason,
          rejected_by: payload.rejectedBy || 'Warehouse Manager',
          role: payload.role || 'Warehouse Manager'
        });

        showToast(res.message);
        await loadBackendData(selectedLocationId);
        return { success: true, message: res.message };
      } catch (err: any) {
        const errMsg = err.message || 'Rejection failed';
        if (err.status === 401) {
          handleSessionExpired('Session expired. Please sign in again to reject requests.');
        } else {
          showToast(`Rejection Failed: ${errMsg}`);
        }
        return { success: false, message: errMsg };
      }
    },
    [selectedLocationId, loadBackendData, showToast, handleSessionExpired]
  );

  // E2 - Dispatch Stock Request
  const dispatchStockRequest = useCallback(
    async (
      requestId: string,
      payload?: { dispatchedBy?: string; carrier?: string; trackingNumber?: string; role?: string }
    ): Promise<{ success: boolean; message: string }> => {
      try {
        const res = await api.dispatchStockRequest(requestId, {
          dispatched_by: payload?.dispatchedBy || 'Warehouse Manager',
          carrier: payload?.carrier || 'Velox Fashion Express Logistics',
          tracking_number: payload?.trackingNumber,
          role: payload?.role || 'Warehouse Manager'
        });

        showToast(res.message);
        await loadBackendData(selectedLocationId);
        return { success: true, message: res.message };
      } catch (err: any) {
        const errMsg = err.message || 'Dispatch rejected by server';
        if (err.status === 401) {
          handleSessionExpired('Session expired. Please sign in again to dispatch transfers.');
        } else {
          showToast(`Dispatch Failed: ${errMsg}`);
        }
        return { success: false, message: errMsg };
      }
    },
    [selectedLocationId, loadBackendData, showToast, handleSessionExpired]
  );

  // E2 - Receive Transfer
  const receiveTransfer = useCallback(
    async (
      transferId: string,
      payload?: { receivedBy?: string; role?: string; notes?: string }
    ): Promise<{ success: boolean; message: string }> => {
      try {
        const res = await api.receiveTransfer(transferId, {
          received_by: payload?.receivedBy || 'Store Manager',
          role: payload?.role || 'Store Manager',
          notes: payload?.notes
        });

        showToast(res.message);
        await loadBackendData(selectedLocationId);
        return { success: true, message: res.message };
      } catch (err: any) {
        const errMsg = err.message || 'Receipt processing failed';
        if (err.status === 401) {
          handleSessionExpired('Session expired. Please sign in again to receive transfers.');
        } else {
          showToast(`Receipt Failed: ${errMsg}`);
        }
        return { success: false, message: errMsg };
      }
    },
    [selectedLocationId, loadBackendData, showToast, handleSessionExpired]
  );

  // E2 - Create Transfer helper
  const createTransfer = useCallback(
    async (transfer: any): Promise<{ success: boolean; message: string }> => {
      if (transfer.requestId) {
        return dispatchStockRequest(transfer.requestId, {
          carrier: transfer.carrier,
          trackingNumber: transfer.trackingNumber,
          dispatchedBy: transfer.initiatedBy || 'Warehouse Manager'
        });
      }
      showToast('Transfers originate from approved Stock Requests.');
      return { success: false, message: 'Please dispatch an approved stock request.' };
    },
    [dispatchStockRequest, showToast]
  );

  // E3 - Run Consistency Audit helper
  const runConsistencyAudit = useCallback(
    async (category?: string): Promise<ConsistencyAuditReport> => {
      try {
        const report = await api.getConsistencyAudit({ category });
        return report;
      } catch (err: any) {
        const msg = err.message || 'Consistency audit failed';
        if (err.status === 401) {
          handleSessionExpired('Session expired. Please sign in again to access the audit report.');
        } else {
          showToast(`Audit failed: ${msg}`);
        }
        throw err;
      }
    },
    [showToast, handleSessionExpired]
  );

  // E3 - Execute Consistency Repair helper
  const repairConsistency = useCallback(
    async (payload: ConsistencyRepairPayload): Promise<{ success: boolean; message: string }> => {
      try {
        const res = await api.repairConsistency(payload);
        if (res.success) {
          showToast(res.message);
          await loadBackendData(selectedLocationId);
          return { success: true, message: res.message };
        }
        return { success: false, message: res.message || 'Repair failed' };
      } catch (err: any) {
        const errMsg = err.message || 'Repair failed';
        if (err.status === 401) {
          handleSessionExpired('Session expired. Please sign in again to execute repairs.');
        } else {
          showToast(`Repair Error: ${errMsg}`);
        }
        return { success: false, message: errMsg };
      }
    },
    [selectedLocationId, loadBackendData, showToast, handleSessionExpired]
  );

  return (
    <InventoryContext.Provider
      value={{
        locations,
        products,
        requests,
        transfers,
        transactions,
        lowStockItems,
        dashboardData,
        matrixData,
        detailedInventory,
        selectedLocationId,
        setSelectedLocationId,
        activePage,
        setActivePage,
        activePOForReceipt,
        setActivePOForReceipt,
        isSidebarCollapsed,
        setIsSidebarCollapsed,
        globalSearch,
        setGlobalSearch,
        currentUser,
        isAuthenticated,
        isAuthChecking,
        login,
        logout,
        isAuthModalOpen,
        setIsAuthModalOpen,
        isLoading,
        error,
        isBackendConnected,
        refreshData: () => loadBackendData(selectedLocationId),
        toast,
        showToast,
        metrics,
        getProductStock,
        inventory: detailedInventory,
        addProduct,
        deleteInventoryRecord,
        adjustStock,
        createStockRequest,
        approveStockRequest,
        rejectStockRequest,
        dispatchStockRequest,
        receiveTransfer,
        createTransfer,
        runConsistencyAudit,
        repairConsistency
      }}
    >
      {children}
    </InventoryContext.Provider>
  );
};

export const useInventory = () => {
  const context = useContext(InventoryContext);
  if (!context) {
    throw new Error('useInventory must be used within an InventoryProvider');
  }
  return context;
};
