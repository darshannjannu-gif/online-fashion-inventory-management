import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { api } from '../../services/api';
import {
  PurchaseOrder,
  PurchaseOrderStatus,
  Supplier,
  ProductSKU,
  CreatePurchaseOrderItemPayload
} from '../../types/inventory';
import { canViewPurchaseOrders, canManagePurchaseOrders } from '../../utils/permissions';
import {
  ShoppingBag,
  Plus,
  Search,
  Filter,
  CheckCircle2,
  XCircle,
  AlertCircle,
  Clock,
  Ban,
  Send,
  Eye,
  Building2,
  Warehouse,
  ChevronRight,
  Trash2,
  RefreshCw,
  FileText,
  DollarSign,
  Package,
  Calendar,
  X,
  Check,
  ShieldAlert,
  Loader2,
  PackageCheck
} from 'lucide-react';
import { Modal } from '../modals/Modal';

export const PurchaseOrdersView: React.FC = () => {
  const { currentUser, showToast, locations, products, setActivePage, setActivePOForReceipt } = useInventory();

  // State: Orders list and loading
  const [orders, setOrders] = useState<PurchaseOrder[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [warehouseFilter, setWarehouseFilter] = useState<string>('all');

  // State: Active suppliers for creation/selection
  const [activeSuppliers, setActiveSuppliers] = useState<Supplier[]>([]);

  // State: Selected PO for Detail View Modal
  const [selectedPO, setSelectedPO] = useState<PurchaseOrder | null>(null);
  const [isDetailModalOpen, setIsDetailModalOpen] = useState<boolean>(false);

  // State: Create Purchase Order Modal
  const [isCreateModalOpen, setIsCreateModalOpen] = useState<boolean>(false);
  const [createSupplierId, setCreateSupplierId] = useState<string>('');
  const [createDestLocationId, setCreateDestLocationId] = useState<string>('WH01');
  const [createExpectedDate, setCreateExpectedDate] = useState<string>('');
  const [createNotes, setCreateNotes] = useState<string>('');
  const [createItems, setCreateItems] = useState<CreatePurchaseOrderItemPayload[]>([
    { sku: '', quantity: 10, unit_price: 0, size: '', colour: '' }
  ]);
  const [isSubmittingCreate, setIsSubmittingCreate] = useState<boolean>(false);
  const [createError, setCreateError] = useState<string | null>(null);

  // State: Reject Modal
  const [isRejectModalOpen, setIsRejectModalOpen] = useState<boolean>(false);
  const [rejectTargetId, setRejectTargetId] = useState<string>('');
  const [rejectionReason, setRejectionReason] = useState<string>('');
  const [isSubmittingReject, setIsSubmittingReject] = useState<boolean>(false);

  // Permissions
  const viewPermission = canViewPurchaseOrders(currentUser);
  const managePermission = canManagePurchaseOrders(currentUser);

  // Filter warehouse locations only (e.g. WH01)
  const warehouseLocations = useMemo(() => {
    return locations.filter((loc) => loc.type?.toLowerCase() === 'warehouse' || loc.id?.startsWith('WH'));
  }, [locations]);

  // Fetch purchase orders
  const loadOrders = useCallback(async () => {
    if (!viewPermission.allowed) {
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    try {
      const res = await api.getPurchaseOrders({
        status: statusFilter !== 'all' ? statusFilter : undefined,
        destination_location_id: warehouseFilter !== 'all' ? warehouseFilter : undefined,
        search: searchQuery.trim() || undefined
      });
      if (res.success) {
        setOrders(res.purchase_orders || []);
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to load purchase orders');
    } finally {
      setIsLoading(false);
    }
  }, [viewPermission.allowed, statusFilter, warehouseFilter, searchQuery, showToast]);

  // Fetch active suppliers on mount
  useEffect(() => {
    if (viewPermission.allowed) {
      api.getSuppliers({ status: 'Active' })
        .then((res) => {
          if (res.success) {
            setActiveSuppliers(res.suppliers || []);
            if (res.suppliers?.length > 0 && !createSupplierId) {
              setCreateSupplierId(res.suppliers[0].supplier_id);
            }
          }
        })
        .catch(() => {});
    }
  }, [viewPermission.allowed]);

  useEffect(() => {
    loadOrders();
  }, [loadOrders]);

  // KPI Metrics
  const metrics = useMemo(() => {
    const total = orders.length;
    const drafts = orders.filter((o) => o.status === 'Draft').length;
    const pending = orders.filter((o) => o.status === 'Pending Approval').length;
    const approved = orders.filter((o) => o.status === 'Approved').length;
    const totalValuation = orders.reduce((acc, o) => acc + (o.total_amount || 0), 0);
    return { total, drafts, pending, approved, totalValuation };
  }, [orders]);

  // Status badge styling helper
  const getStatusBadge = (status: PurchaseOrderStatus) => {
    switch (status) {
      case 'Draft':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-700 border border-slate-200">
            <Clock className="w-3 h-3 text-slate-500" />
            Draft
          </span>
        );
      case 'Pending Approval':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-amber-50 text-amber-700 border border-amber-200">
            <AlertCircle className="w-3 h-3 text-amber-500" />
            Pending Approval
          </span>
        );
      case 'Approved':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
            <CheckCircle2 className="w-3 h-3 text-emerald-500" />
            Approved
          </span>
        );
      case 'Rejected':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-rose-50 text-rose-700 border border-rose-200">
            <XCircle className="w-3 h-3 text-rose-500" />
            Rejected
          </span>
        );
      case 'Cancelled':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-zinc-100 text-zinc-600 border border-zinc-200">
            <Ban className="w-3 h-3 text-zinc-500" />
            Cancelled
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-50 text-blue-700 border border-blue-200">
            {status}
          </span>
        );
    }
  };

  // Line item change helper
  const handleItemSKUChange = (index: number, sku: string) => {
    const prod = products.find((p) => p.sku === sku);
    const updated = [...createItems];
    updated[index] = {
      ...updated[index],
      sku,
      unit_price: prod?.retailPrice ? prod.retailPrice * 0.6 : 500, // estimated wholesale unit cost
      size: prod?.sizes?.[0] || 'M',
      colour: prod?.colorName || 'Default'
    };
    setCreateItems(updated);
  };

  const handleItemQtyChange = (index: number, quantity: number) => {
    const updated = [...createItems];
    updated[index] = { ...updated[index], quantity: Math.max(1, quantity) };
    setCreateItems(updated);
  };

  const handleItemPriceChange = (index: number, unit_price: number) => {
    const updated = [...createItems];
    updated[index] = { ...updated[index], unit_price: Math.max(0, unit_price) };
    setCreateItems(updated);
  };

  const addItemRow = () => {
    setCreateItems((prev) => [
      ...prev,
      { sku: products[0]?.sku || '', quantity: 10, unit_price: 500, size: '', colour: '' }
    ]);
  };

  const removeItemRow = (index: number) => {
    if (createItems.length <= 1) return;
    setCreateItems((prev) => prev.filter((_, i) => i !== index));
  };

  // Preview totals for Create Modal
  const previewTotals = useMemo(() => {
    const subtotal = createItems.reduce((acc, it) => acc + (it.quantity || 0) * (it.unit_price || 0), 0);
    const tax = subtotal * 0.18;
    const total = subtotal + tax;
    return { subtotal, tax, total };
  }, [createItems]);

  // Submit Handler: Create PO
  const handleCreatePurchaseOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreateError(null);

    if (!createSupplierId) {
      setCreateError('Please select a supplier.');
      return;
    }
    if (!createDestLocationId) {
      setCreateError('Please select a destination warehouse.');
      return;
    }
    const invalidItem = createItems.find((it) => !it.sku || it.quantity <= 0);
    if (invalidItem) {
      setCreateError('All item rows must contain a valid SKU and positive quantity.');
      return;
    }

    setIsSubmittingCreate(true);
    try {
      const res = await api.createPurchaseOrder({
        supplier_id: createSupplierId,
        destination_location_id: createDestLocationId,
        items: createItems,
        expected_delivery_date: createExpectedDate || undefined,
        notes: createNotes || undefined
      });
      if (res.success) {
        showToast(`Purchase order ${res.purchase_order.purchase_order_id} created successfully.`);
        setIsCreateModalOpen(false);
        // Reset form
        setCreateItems([{ sku: products[0]?.sku || '', quantity: 10, unit_price: 500, size: '', colour: '' }]);
        setCreateNotes('');
        loadOrders();
      }
    } catch (err: any) {
      setCreateError(err.message || 'Failed to create purchase order');
    } finally {
      setIsSubmittingCreate(false);
    }
  };

  // Lifecycle Action Handlers
  const handleSubmitPO = async (poId: string) => {
    try {
      const res = await api.submitPurchaseOrder(poId);
      if (res.success) {
        showToast(`Purchase order ${poId} submitted for approval.`);
        loadOrders();
        if (selectedPO?.purchase_order_id === poId) {
          setSelectedPO(res.purchase_order);
        }
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to submit order');
    }
  };

  const handleApprovePO = async (poId: string) => {
    try {
      const res = await api.approvePurchaseOrder(poId);
      if (res.success) {
        showToast(`Purchase order ${poId} approved successfully.`);
        loadOrders();
        if (selectedPO?.purchase_order_id === poId) {
          setSelectedPO(res.purchase_order);
        }
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to approve order');
    }
  };

  const handleOpenRejectModal = (poId: string) => {
    setRejectTargetId(poId);
    setRejectionReason('');
    setIsRejectModalOpen(true);
  };

  const handleConfirmReject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rejectionReason.trim()) return;
    setIsSubmittingReject(true);
    try {
      const res = await api.rejectPurchaseOrder(rejectTargetId, rejectionReason.trim());
      if (res.success) {
        showToast(`Purchase order ${rejectTargetId} rejected.`);
        setIsRejectModalOpen(false);
        loadOrders();
        if (selectedPO?.purchase_order_id === rejectTargetId) {
          setSelectedPO(res.purchase_order);
        }
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to reject order');
    } finally {
      setIsSubmittingReject(false);
    }
  };

  const handleCancelPO = async (poId: string) => {
    if (!window.confirm(`Are you sure you want to cancel purchase order ${poId}?`)) return;
    try {
      const res = await api.cancelPurchaseOrder(poId, 'Cancelled by user request');
      if (res.success) {
        showToast(`Purchase order ${poId} has been cancelled.`);
        loadOrders();
        if (selectedPO?.purchase_order_id === poId) {
          setSelectedPO(res.purchase_order);
        }
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to cancel order');
    }
  };

  const handleReceiveGoods = (po: PurchaseOrder) => {
    if (po.status !== 'Approved' && po.status !== 'Partially Received') {
      showToast(`Cannot receive goods for purchase order with status '${po.status}'. PO must be Approved or Partially Received.`);
      return;
    }
    setActivePOForReceipt(po.purchase_order_id);
    setActivePage('goods_receipts');
  };

  const handleViewDetails = (po: PurchaseOrder) => {
    setSelectedPO(po);
    setIsDetailModalOpen(true);
  };

  // If user lacks permission to view purchase orders (Store Manager / Staff)
  if (!viewPermission.allowed) {
    return (
      <div className="p-8 max-w-4xl mx-auto">
        <div className="bg-white/80 backdrop-blur-xl border border-black/[0.08] rounded-2xl p-8 text-center shadow-mac-card">
          <div className="w-16 h-16 bg-rose-50 border border-rose-100 rounded-2xl flex items-center justify-center mx-auto mb-4 text-rose-500">
            <ShieldAlert className="w-8 h-8" />
          </div>
          <h2 className="text-xl font-semibold text-slate-900 tracking-tight mb-2">Access Denied</h2>
          <p className="text-sm text-slate-500 max-w-md mx-auto leading-relaxed">
            {viewPermission.reason || 'Purchase order management is restricted to Administrators and Warehouse Managers.'}
          </p>
          <div className="mt-6 text-xs text-slate-400">
            Signed in as <span className="font-semibold text-slate-700">{currentUser?.username || 'Guest'}</span> ({currentUser?.role})
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-mac-fade">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <div className="w-10 h-10 rounded-xl bg-slate-900 text-white flex items-center justify-center shadow-sm">
              <ShoppingBag className="w-5 h-5 text-amber-400" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">Purchase Orders</h1>
              <p className="text-xs text-slate-500">Procurement & inbound warehouse supply chain management</p>
            </div>
          </div>
        </div>

        {managePermission.allowed && (
          <button
            onClick={() => {
              if (activeSuppliers.length === 0) {
                showToast('No active suppliers found. Please register or activate a supplier first.');
              }
              setIsCreateModalOpen(true);
            }}
            className="inline-flex items-center gap-2 px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold rounded-xl shadow-sm hover:shadow transition-all"
          >
            <Plus className="w-4 h-4 text-amber-400" />
            New Purchase Order
          </button>
        )}
      </div>

      {/* KPI Cards Row */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3.5">
        <div className="bg-white/80 backdrop-blur-md border border-black/[0.06] rounded-2xl p-4 shadow-sm">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Total Orders</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">{metrics.total}</p>
        </div>
        <div className="bg-white/80 backdrop-blur-md border border-black/[0.06] rounded-2xl p-4 shadow-sm">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Drafts</p>
          <p className="text-2xl font-bold text-slate-700 mt-1">{metrics.drafts}</p>
        </div>
        <div className={`backdrop-blur-md border rounded-2xl p-4 shadow-sm ${metrics.pending > 0 ? 'bg-amber-50/80 border-amber-200 text-amber-900' : 'bg-white/80 border-black/[0.06] text-slate-900'}`}>
          <p className="text-[11px] font-semibold uppercase tracking-wider text-amber-700/80">Pending Approval</p>
          <p className="text-2xl font-bold mt-1 text-amber-900">{metrics.pending}</p>
        </div>
        <div className="bg-white/80 backdrop-blur-md border border-black/[0.06] rounded-2xl p-4 shadow-sm">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-emerald-600">Approved</p>
          <p className="text-2xl font-bold text-emerald-700 mt-1">{metrics.approved}</p>
        </div>
        <div className="col-span-2 sm:col-span-1 bg-white/80 backdrop-blur-md border border-black/[0.06] rounded-2xl p-4 shadow-sm">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Total Valuation</p>
          <p className="text-xl font-bold text-slate-900 mt-1">₹{metrics.totalValuation.toLocaleString('en-IN')}</p>
        </div>
      </div>

      {/* No Active Supplier Warning Banner */}
      {activeSuppliers.length === 0 && !isLoading && (
        <div className="p-3.5 bg-amber-50 border border-amber-200/80 rounded-2xl flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-amber-900 text-xs">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-amber-600 flex-shrink-0" />
            <span>
              <strong>No active suppliers found:</strong> Purchase orders require an approved active vendor. Please register or activate a supplier first.
            </span>
          </div>
          <button
            onClick={() => setActivePage('suppliers')}
            className="px-3 py-1.5 bg-amber-600 hover:bg-amber-700 text-white rounded-xl font-semibold transition cursor-pointer flex-shrink-0"
          >
            Go to Suppliers Directory →
          </button>
        </div>
      )}

      {/* Controls Bar: Filters & Search */}
      <div className="bg-white/80 backdrop-blur-md border border-black/[0.06] rounded-2xl p-3 shadow-sm flex flex-col sm:flex-row items-center justify-between gap-3">
        {/* Status Filter Tabs */}
        <div className="flex items-center gap-1 overflow-x-auto w-full sm:w-auto p-1 bg-slate-100/80 rounded-xl">
          {['all', 'Draft', 'Pending Approval', 'Approved', 'Rejected', 'Cancelled'].map((st) => (
            <button
              key={st}
              onClick={() => setStatusFilter(st)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all ${
                statusFilter === st
                  ? 'bg-white text-slate-900 shadow-sm font-semibold'
                  : 'text-slate-500 hover:text-slate-900 hover:bg-white/50'
              }`}
            >
              {st === 'all' ? 'All Orders' : st}
            </button>
          ))}
        </div>

        {/* Search & Warehouse filter */}
        <div className="flex items-center gap-2 w-full sm:w-auto">
          <div className="relative flex-1 sm:w-64">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              placeholder="Search PO ID, supplier, notes..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-400 transition"
            />
          </div>

          <button
            onClick={loadOrders}
            title="Refresh Orders"
            className="p-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {/* Orders Table */}
      <div className="bg-white/90 backdrop-blur-xl border border-black/[0.07] rounded-2xl shadow-sm overflow-hidden">
        {isLoading ? (
          <div className="py-24 text-center">
            <Loader2 className="w-8 h-8 text-slate-400 animate-spin mx-auto mb-3" />
            <p className="text-xs text-slate-500 font-medium">Loading purchase orders from Atlas...</p>
          </div>
        ) : orders.length === 0 ? (
          <div className="py-20 text-center px-4">
            <ShoppingBag className="w-12 h-12 text-slate-300 mx-auto mb-3 stroke-[1.2]" />
            <h3 className="text-sm font-semibold text-slate-800 mb-1">No Purchase Orders Found</h3>
            <p className="text-xs text-slate-500 max-w-sm mx-auto mb-4">
              {searchQuery || statusFilter !== 'all'
                ? 'Try adjusting your search criteria or status filter.'
                : 'No purchase orders have been created yet. Start a new order to replenish warehouse stock.'}
            </p>
            {managePermission.allowed && (
              <button
                onClick={() => setIsCreateModalOpen(true)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium rounded-xl shadow-sm"
              >
                <Plus className="w-3.5 h-3.5 text-amber-400" />
                Create First Order
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-black/[0.05] bg-slate-50/50 text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
                  <th className="py-3 px-4">PO Identifier</th>
                  <th className="py-3 px-4">Supplier</th>
                  <th className="py-3 px-4">Destination</th>
                  <th className="py-3 px-4 text-center">Lines</th>
                  <th className="py-3 px-4 text-right">Total Amount</th>
                  <th className="py-3 px-4 text-center">Status</th>
                  <th className="py-3 px-4">Date</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-black/[0.04] text-xs text-slate-700">
                {orders.map((po) => (
                  <tr key={po.purchase_order_id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3.5 px-4">
                      <div className="font-semibold text-slate-900 font-mono">{po.purchase_order_id}</div>
                      <div className="text-[10px] text-slate-400">By {po.created_by}</div>
                    </td>
                    <td className="py-3.5 px-4">
                      <div className="font-medium text-slate-900">{po.supplier_name}</div>
                      <div className="text-[10px] text-slate-400 font-mono">{po.supplier_id}</div>
                    </td>
                    <td className="py-3.5 px-4">
                      <div className="flex items-center gap-1.5">
                        <Warehouse className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" />
                        <span className="font-medium">{po.destination_location_name}</span>
                      </div>
                      <span className="text-[10px] text-slate-400 font-mono">{po.destination_location_id}</span>
                    </td>
                    <td className="py-3.5 px-4 text-center font-medium">
                      <span className="inline-block px-2 py-0.5 bg-slate-100 rounded-md text-[11px] font-mono">
                        {po.items?.length || 0}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-right font-bold text-slate-900">
                      ₹{po.total_amount?.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                    </td>
                    <td className="py-3.5 px-4 text-center">{getStatusBadge(po.status)}</td>
                    <td className="py-3.5 px-4">
                      <div>{po.order_date}</div>
                      {po.expected_delivery_date && (
                        <div className="text-[10px] text-slate-400">Exp: {po.expected_delivery_date}</div>
                      )}
                    </td>
                    <td className="py-3.5 px-4 text-right space-x-1">
                      {/* View Details Button */}
                      <button
                        onClick={() => handleViewDetails(po)}
                        className="px-2 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-[11px] font-medium transition"
                        title="View PO Details"
                      >
                        <Eye className="w-3 h-3 inline mr-1 text-slate-400" />
                        Details
                      </button>

                      {/* Draft actions: Submit */}
                      {managePermission.allowed && po.status === 'Draft' && (
                        <button
                          onClick={() => handleSubmitPO(po.purchase_order_id)}
                          className="px-2 py-1 rounded-lg bg-amber-500 hover:bg-amber-600 text-white text-[11px] font-medium transition shadow-xs"
                          title="Submit for Approval"
                        >
                          <Send className="w-3 h-3 inline mr-1" />
                          Submit
                        </button>
                      )}

                      {/* Pending actions: Approve / Reject */}
                      {managePermission.allowed && po.status === 'Pending Approval' && (
                        <>
                          <button
                            onClick={() => handleApprovePO(po.purchase_order_id)}
                            className="px-2 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-medium transition shadow-xs"
                            title="Approve Order"
                          >
                            <Check className="w-3 h-3 inline mr-0.5" />
                            Approve
                          </button>
                          <button
                            onClick={() => handleOpenRejectModal(po.purchase_order_id)}
                            className="px-2 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-[11px] font-medium transition"
                            title="Reject Order"
                          >
                            <X className="w-3 h-3 inline mr-0.5" />
                            Reject
                          </button>
                        </>
                      )}

                      {/* Approved / Partially Received actions: Receive Goods */}
                      {managePermission.allowed && (po.status === 'Approved' || po.status === 'Partially Received') && (
                        <button
                          onClick={() => handleReceiveGoods(po)}
                          className="px-2.5 py-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 text-[11px] font-semibold transition shadow-xs inline-flex items-center gap-1 cursor-pointer"
                          title="Receive Inward Goods into Warehouse"
                        >
                          <PackageCheck className="w-3.5 h-3.5 text-indigo-600" />
                          Receive Goods
                        </button>
                      )}

                      {/* Cancel action (Draft, Pending Approval, Approved) */}
                      {managePermission.allowed && ['Draft', 'Pending Approval', 'Approved'].includes(po.status) && (
                        <button
                          onClick={() => handleCancelPO(po.purchase_order_id)}
                          className="px-2 py-1 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 text-[11px] transition"
                          title="Cancel Order"
                        >
                          <Ban className="w-3 h-3 inline" />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* MODAL 1: CREATE PURCHASE ORDER */}
      <Modal
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        maxWidth="max-w-3xl"
        icon={<ShoppingBag className="w-5 h-5 text-slate-900" />}
        title="Create New Purchase Order"
        formProps={{ onSubmit: handleCreatePurchaseOrder }}
        footer={
          <div className="flex justify-end gap-2 w-full">
            <button
              type="button"
              onClick={() => setIsCreateModalOpen(false)}
              className="px-4 py-2 border border-slate-200 rounded-xl text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmittingCreate}
              className="px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-semibold shadow-sm inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              {isSubmittingCreate ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}
              Save as Draft
            </button>
          </div>
        }
      >
        <div className="space-y-5">
          {createError && (
            <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl flex items-center gap-2 text-xs text-rose-700">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <span>{createError}</span>
            </div>
          )}

          {/* Order Meta row */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Supplier <span className="text-rose-500">*</span>
              </label>
              <select
                value={createSupplierId}
                onChange={(e) => setCreateSupplierId(e.target.value)}
                required
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
              >
                {activeSuppliers.map((sup) => (
                  <option key={sup.supplier_id} value={sup.supplier_id}>
                    {sup.supplier_name} ({sup.supplier_id}) — {sup.city}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Destination Warehouse <span className="text-rose-500">*</span>
              </label>
              <select
                value={createDestLocationId}
                onChange={(e) => setCreateDestLocationId(e.target.value)}
                required
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
              >
                {warehouseLocations.map((loc) => (
                  <option key={loc.id} value={loc.id}>
                    {loc.name} ({loc.id}) — {loc.city}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Dates row */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Expected Delivery Date</label>
              <input
                type="date"
                value={createExpectedDate}
                onChange={(e) => setCreateExpectedDate(e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Procurement Notes</label>
              <input
                type="text"
                placeholder="e.g. Seasonal replenishment, expedited transit"
                value={createNotes}
                onChange={(e) => setCreateNotes(e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
              />
            </div>
          </div>

          {/* Line Items Table Builder */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-xs font-bold text-slate-900 uppercase tracking-wider">
                Product Order Lines ({createItems.length})
              </label>
              <button
                type="button"
                onClick={addItemRow}
                className="inline-flex items-center gap-1 text-xs font-semibold text-slate-900 hover:text-slate-700 cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5 text-amber-500" />
                Add SKU Line
              </button>
            </div>

            <div className="border border-slate-200 rounded-xl overflow-hidden">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold text-slate-500 uppercase">
                  <tr>
                    <th className="py-2.5 px-3">Product SKU</th>
                    <th className="py-2.5 px-3 w-24 text-center">Qty</th>
                    <th className="py-2.5 px-3 w-32 text-right">Unit Price (₹)</th>
                    <th className="py-2.5 px-3 w-32 text-right">Line Total (₹)</th>
                    <th className="py-2.5 px-2 w-10 text-center"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {createItems.map((item, idx) => (
                    <tr key={idx} className="hover:bg-slate-50/50">
                      <td className="p-2">
                        <select
                          value={item.sku}
                          onChange={(e) => handleItemSKUChange(idx, e.target.value)}
                          required
                          className="w-full px-2 py-1.5 bg-white border border-slate-200 rounded-lg text-xs font-mono"
                        >
                          <option value="">-- Select SKU --</option>
                          {products.slice(0, 100).map((p) => (
                            <option key={p.sku} value={p.sku}>
                              {p.sku} — {p.name} ({p.sizes?.[0] || 'M'} / {p.colorName})
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="p-2">
                        <input
                          type="number"
                          min="1"
                          step="1"
                          value={item.quantity}
                          onChange={(e) => handleItemQtyChange(idx, parseInt(e.target.value) || 1)}
                          className="w-full px-2 py-1.5 text-center bg-white border border-slate-200 rounded-lg text-xs"
                        />
                      </td>
                      <td className="p-2">
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          value={item.unit_price}
                          onChange={(e) => handleItemPriceChange(idx, parseFloat(e.target.value) || 0)}
                          className="w-full px-2 py-1.5 text-right bg-white border border-slate-200 rounded-lg text-xs font-mono"
                        />
                      </td>
                      <td className="p-2 text-right font-mono font-bold text-slate-800">
                        ₹{((item.quantity || 0) * (item.unit_price || 0)).toFixed(2)}
                      </td>
                      <td className="p-2 text-center">
                        {createItems.length > 1 && (
                          <button
                            type="button"
                            onClick={() => removeItemRow(idx)}
                            className="text-slate-300 hover:text-rose-500 p-1 cursor-pointer"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Total Summary Footer inside Modal */}
          <div className="bg-slate-50 p-4 rounded-xl space-y-1.5 text-xs text-slate-600 border border-slate-200/80">
            <div className="flex justify-between">
              <span>Subtotal:</span>
              <span className="font-mono font-semibold text-slate-900">₹{previewTotals.subtotal.toFixed(2)}</span>
            </div>
            <div className="flex justify-between text-slate-500">
              <span>GST (18% Goods & Services Tax):</span>
              <span className="font-mono">₹{previewTotals.tax.toFixed(2)}</span>
            </div>
            <div className="flex justify-between text-sm font-bold text-slate-900 pt-1.5 border-t border-slate-200">
              <span>Estimated Total Amount:</span>
              <span className="font-mono text-slate-900">₹{previewTotals.total.toFixed(2)}</span>
            </div>
            <p className="text-[10px] text-slate-400 italic pt-1">
              * Totals are automatically computed and strictly enforced by the backend validation engine.
            </p>
          </div>
        </div>
      </Modal>

      {/* MODAL 2: PURCHASE ORDER DETAILS VIEW */}
      {selectedPO && (
        <Modal
          isOpen={isDetailModalOpen}
          onClose={() => setIsDetailModalOpen(false)}
          maxWidth="max-w-2xl"
          title={
            <div className="flex items-center gap-3">
              <span className="font-bold text-base text-slate-900 font-mono">{selectedPO.purchase_order_id}</span>
              {getStatusBadge(selectedPO.status)}
            </div>
          }
          footer={
            <div className="flex justify-between items-center w-full">
              <div>
                {managePermission.allowed && ['Draft', 'Pending Approval', 'Approved'].includes(selectedPO.status) && (
                  <button
                    type="button"
                    onClick={() => {
                      handleCancelPO(selectedPO.purchase_order_id);
                      setIsDetailModalOpen(false);
                    }}
                    className="text-xs text-rose-600 hover:text-rose-800 font-medium cursor-pointer"
                  >
                    Cancel Order
                  </button>
                )}
              </div>
              <div className="flex items-center gap-2">
                {managePermission.allowed && (selectedPO.status === 'Approved' || selectedPO.status === 'Partially Received') && (
                  <button
                    type="button"
                    onClick={() => {
                      setIsDetailModalOpen(false);
                      handleReceiveGoods(selectedPO);
                    }}
                    className="px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold rounded-xl cursor-pointer inline-flex items-center gap-1.5 shadow-sm"
                  >
                    <PackageCheck className="w-3.5 h-3.5" />
                    Receive Goods
                  </button>
                )}
                {managePermission.allowed && selectedPO.status === 'Draft' && (
                  <button
                    type="button"
                    onClick={() => {
                      handleSubmitPO(selectedPO.purchase_order_id);
                    }}
                    className="px-3 py-1.5 bg-amber-500 hover:bg-amber-600 text-white text-xs font-semibold rounded-xl cursor-pointer"
                  >
                    Submit for Approval
                  </button>
                )}
                {managePermission.allowed && selectedPO.status === 'Pending Approval' && (
                  <>
                    <button
                      type="button"
                      onClick={() => {
                        handleOpenRejectModal(selectedPO.purchase_order_id);
                      }}
                      className="px-3 py-1.5 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-xs font-semibold rounded-xl cursor-pointer"
                    >
                      Reject
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        handleApprovePO(selectedPO.purchase_order_id);
                      }}
                      className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold rounded-xl cursor-pointer"
                    >
                      Approve Order
                    </button>
                  </>
                )}
                <button
                  type="button"
                  onClick={() => setIsDetailModalOpen(false)}
                  className="px-3 py-1.5 border border-slate-200 bg-white text-slate-700 text-xs font-medium rounded-xl hover:bg-slate-50 cursor-pointer"
                >
                  Close
                </button>
              </div>
            </div>
          }
        >
          <div className="space-y-6">
            {/* Partner & Location summary */}
            <div className="grid grid-cols-2 gap-4 p-4 rounded-xl bg-slate-50 border border-slate-100 text-xs">
              <div>
                <span className="text-slate-400 block text-[10px] uppercase font-semibold">Supplier</span>
                <div className="font-bold text-slate-900 mt-0.5">{selectedPO.supplier_name}</div>
                <div className="font-mono text-slate-500 text-[11px]">{selectedPO.supplier_id}</div>
              </div>
              <div>
                <span className="text-slate-400 block text-[10px] uppercase font-semibold">Delivery Warehouse</span>
                <div className="font-bold text-slate-900 mt-0.5">{selectedPO.destination_location_name}</div>
                <div className="font-mono text-slate-500 text-[11px]">{selectedPO.destination_location_id}</div>
              </div>
              <div>
                <span className="text-slate-400 block text-[10px] uppercase font-semibold">Order Date</span>
                <div className="font-medium text-slate-800 mt-0.5">{selectedPO.order_date}</div>
              </div>
              <div>
                <span className="text-slate-400 block text-[10px] uppercase font-semibold">Expected Delivery</span>
                <div className="font-medium text-slate-800 mt-0.5">{selectedPO.expected_delivery_date || 'Standard transit'}</div>
              </div>
            </div>

            {/* Items List */}
            <div>
              <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wider mb-2">Ordered Products</h4>
              <div className="border border-slate-200 rounded-xl overflow-hidden">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-[10px] font-semibold text-slate-500 uppercase">
                    <tr>
                      <th className="py-2.5 px-3">Item Details</th>
                      <th className="py-2.5 px-3 text-center">Size / Colour</th>
                      <th className="py-2.5 px-3 text-center">Qty</th>
                      <th className="py-2.5 px-3 text-right">Unit Price</th>
                      <th className="py-2.5 px-3 text-right">Line Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {selectedPO.items?.map((it, idx) => (
                      <tr key={idx} className="hover:bg-slate-50/50">
                        <td className="py-2.5 px-3">
                          <div className="font-semibold text-slate-900">{it.product_name}</div>
                          <div className="font-mono text-[10px] text-slate-400">{it.sku}</div>
                        </td>
                        <td className="py-2.5 px-3 text-center text-slate-600">
                          {it.size} / {it.colour}
                        </td>
                        <td className="py-2.5 px-3 text-center font-bold text-slate-900">{it.quantity}</td>
                        <td className="py-2.5 px-3 text-right font-mono text-slate-700">₹{it.unit_price.toFixed(2)}</td>
                        <td className="py-2.5 px-3 text-right font-mono font-bold text-slate-900">₹{it.line_total.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Financial Totals */}
            <div className="bg-slate-50 p-4 rounded-xl space-y-1 text-xs border border-slate-200/80">
              <div className="flex justify-between">
                <span className="text-slate-500">Subtotal:</span>
                <span className="font-mono font-semibold text-slate-900">₹{selectedPO.subtotal?.toFixed(2)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Tax Amount (GST):</span>
                <span className="font-mono text-slate-700">₹{selectedPO.tax_amount?.toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-sm font-bold text-slate-900 pt-2 border-t border-slate-200">
                <span>Grand Total:</span>
                <span className="font-mono">₹{selectedPO.total_amount?.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</span>
              </div>
            </div>

            {/* Audit / Timeline Notes */}
            <div className="text-xs space-y-1.5 text-slate-500 border-t border-slate-100 pt-3">
              <div className="flex justify-between">
                <span>Created By:</span>
                <span className="font-medium text-slate-800">{selectedPO.created_by} ({selectedPO.created_at})</span>
              </div>
              {selectedPO.approved_by && (
                <div className="flex justify-between text-emerald-700">
                  <span>Approved By:</span>
                  <span className="font-medium">{selectedPO.approved_by} at {selectedPO.approved_at}</span>
                </div>
              )}
              {selectedPO.rejection_reason && (
                <div className="p-2.5 bg-rose-50 border border-rose-200 rounded-lg text-rose-700 text-xs">
                  <span className="font-semibold block mb-0.5">Rejection Reason:</span>
                  {selectedPO.rejection_reason}
                </div>
              )}
              {selectedPO.notes && (
                <div className="pt-1 text-slate-600 italic">
                  Notes: "{selectedPO.notes}"
                </div>
              )}
            </div>
          </div>
        </Modal>
      )}

      {/* MODAL 3: REJECT PURCHASE ORDER MODAL */}
      <Modal
        isOpen={isRejectModalOpen}
        onClose={() => setIsRejectModalOpen(false)}
        maxWidth="max-w-md"
        icon={<XCircle className="w-5 h-5 text-rose-600" />}
        title={`Reject Purchase Order ${rejectTargetId}`}
        formProps={{ onSubmit: handleConfirmReject }}
        footer={
          <div className="flex justify-end gap-2 w-full">
            <button
              type="button"
              onClick={() => setIsRejectModalOpen(false)}
              className="px-3 py-1.5 border border-slate-200 rounded-xl text-xs text-slate-600 hover:bg-slate-50 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmittingReject || !rejectionReason.trim()}
              className="px-3 py-1.5 bg-rose-600 hover:bg-rose-700 text-white rounded-xl text-xs font-semibold disabled:opacity-50 cursor-pointer"
            >
              {isSubmittingReject ? 'Rejecting...' : 'Confirm Rejection'}
            </button>
          </div>
        }
      >
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Rejection Reason <span className="text-rose-500">*</span>
            </label>
            <textarea
              required
              rows={3}
              placeholder="State the commercial or inventory variance reason..."
              value={rejectionReason}
              onChange={(e) => setRejectionReason(e.target.value)}
              className="w-full p-2.5 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-rose-500/20"
            />
          </div>
        </div>
      </Modal>
    </div>
  );
};

