import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { api } from '../../services/api';
import {
  SupplierReturn,
  SupplierReturnStatus,
  SupplierReturnsSummary,
  SupplierReturnTracking,
  Supplier,
  PurchaseOrder,
  GoodsReceipt
} from '../../types/inventory';
import {
  canViewSupplierReturns,
  canManageSupplierReturns
} from '../../utils/permissions';
import { formatCurrencyINR, formatDateIN } from '../../utils/formatters';
import { RETURN_STATUS_TABS } from './supplierReturns/constants';
import { ReturnStatusBadge } from './supplierReturns/ReturnStatusBadge';
import { CreateReturnModal } from './supplierReturns/CreateReturnModal';
import { EditReturnModal } from './supplierReturns/EditReturnModal';
import { ReturnActionModals } from './supplierReturns/ReturnActionModals';
import { ReturnTrackingDrawer } from './supplierReturns/ReturnTrackingDrawer';
import {
  RotateCcw,
  Plus,
  Search,
  CheckCircle2,
  AlertCircle,
  Warehouse,
  Clock,
  ArrowUpRight,
  X,
  RefreshCw,
  ShieldAlert,
  Loader2,
  Layers,
  Send,
  Check,
  Truck,
  Edit,
  History,
  DollarSign
} from 'lucide-react';

export const SupplierReturnsView: React.FC = () => {
  const { currentUser, showToast, locations, refreshData, setActivePage } = useInventory();

  // Permissions
  const viewPermission = canViewSupplierReturns(currentUser);
  const managePermission = canManageSupplierReturns(currentUser);

  // Filter warehouse locations only (e.g. WH01)
  const warehouseLocations = useMemo(() => {
    return locations.filter((loc) => loc.type?.toLowerCase() === 'warehouse' || loc.id?.startsWith('WH'));
  }, [locations]);

  // Main list state
  const [returns, setReturns] = useState<SupplierReturn[]>([]);
  const [summary, setSummary] = useState<SupplierReturnsSummary | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [warehouseFilter, setWarehouseFilter] = useState<string>(
    currentUser?.role === 'Warehouse Manager' && currentUser.facility_id ? currentUser.facility_id : 'all'
  );

  // Suppliers list for dropdowns
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);

  // Create Return Modal State
  const [isCreateModalOpen, setIsCreateModalOpen] = useState<boolean>(false);
  const [createSupplierId, setCreateSupplierId] = useState<string>('');
  const [createPOId, setCreatePOId] = useState<string>('');
  const [createGRID, setCreateGRID] = useState<string>('');
  const [availablePOs, setAvailablePOs] = useState<PurchaseOrder[]>([]);
  const [availableGRs, setAvailableGRs] = useState<GoodsReceipt[]>([]);
  const [selectedGR, setSelectedGR] = useState<GoodsReceipt | null>(null);
  const [itemQuantities, setItemQuantities] = useState<{ [sku: string]: number }>({});
  const [returnReason, setReturnReason] = useState<string>('');
  const [customReason, setCustomReason] = useState<string>('');
  const [returnNotes, setReturnNotes] = useState<string>('');
  const [isSubmittingCreate, setIsSubmittingCreate] = useState<boolean>(false);
  const [createError, setCreateError] = useState<string | null>(null);

  // Edit Draft Modal State
  const [isEditModalOpen, setIsEditModalOpen] = useState<boolean>(false);
  const [editingReturn, setEditingReturn] = useState<SupplierReturn | null>(null);
  const [editItemQuantities, setEditItemQuantities] = useState<{ [sku: string]: number }>({});
  const [editReason, setEditReason] = useState<string>('');
  const [editNotes, setEditNotes] = useState<string>('');
  const [isSubmittingEdit, setIsSubmittingEdit] = useState<boolean>(false);
  const [editError, setEditError] = useState<string | null>(null);

  // Action Modals State
  const [actionReturn, setActionReturn] = useState<SupplierReturn | null>(null);
  const [isSubmitModalOpen, setIsSubmitModalOpen] = useState<boolean>(false);
  const [isApproveModalOpen, setIsApproveModalOpen] = useState<boolean>(false);
  const [isRejectModalOpen, setIsRejectModalOpen] = useState<boolean>(false);
  const [rejectionReason, setRejectionReason] = useState<string>('');
  const [isCancelModalOpen, setIsCancelModalOpen] = useState<boolean>(false);
  const [cancellationReason, setCancellationReason] = useState<string>('');
  const [isDispatchModalOpen, setIsDispatchModalOpen] = useState<boolean>(false);
  const [isActionLoading, setIsActionLoading] = useState<boolean>(false);
  const [actionError, setActionError] = useState<string | null>(null);

  // Tracking / Audit Drawer State
  const [isTrackingDrawerOpen, setIsTrackingDrawerOpen] = useState<boolean>(false);
  const [trackingData, setTrackingData] = useState<SupplierReturnTracking | null>(null);
  const [isLoadingTracking, setIsLoadingTracking] = useState<boolean>(false);

  // Load Returns List
  const loadReturns = useCallback(async () => {
    if (!viewPermission.allowed) {
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    try {
      const res = await api.getSupplierReturns({
        warehouse_id: warehouseFilter !== 'all' ? warehouseFilter : undefined,
        status: statusFilter !== 'all' ? statusFilter : undefined,
        search: searchQuery.trim() || undefined
      });
      if (res.success) {
        setReturns(res.returns || []);
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to load supplier returns');
    } finally {
      setIsLoading(false);
    }
  }, [viewPermission.allowed, warehouseFilter, statusFilter, searchQuery, showToast]);

  // Load Summary Data
  const loadSummary = useCallback(async () => {
    if (!viewPermission.allowed) return;
    try {
      const res = await api.getSupplierReturnsSummary({
        warehouse_id: warehouseFilter !== 'all' ? warehouseFilter : undefined
      });
      if (res.success) {
        setSummary(res.summary);
      }
    } catch {
      // Summary aggregation fallback handled by computedSummary
    }
  }, [viewPermission.allowed, warehouseFilter]);

  // Load Suppliers
  useEffect(() => {
    api.getSuppliers().then((res) => {
      if (res.success) {
        setSuppliers(res.suppliers || []);
      }
    }).catch(() => {});
  }, []);

  // Initial load and filter change
  useEffect(() => {
    loadReturns();
    loadSummary();
  }, [loadReturns, loadSummary]);

  // Fallback summary calculations if summary endpoint is loading or unavailable
  const computedSummary = useMemo(() => {
    if (summary) return summary;
    const counts: Record<SupplierReturnStatus, number> = {
      Draft: 0,
      'Pending Approval': 0,
      Approved: 0,
      Rejected: 0,
      Cancelled: 0,
      Dispatched: 0
    };
    let totalQty = 0;
    let totalVal = 0;
    let dispQty = 0;
    let dispVal = 0;

    returns.forEach((r) => {
      counts[r.status] = (counts[r.status] || 0) + 1;
      totalQty += r.total_quantity;
      totalVal += r.total_amount;
      if (r.status === 'Dispatched') {
        dispQty += r.total_quantity;
        dispVal += r.total_amount;
      }
    });

    return {
      total_returns: returns.length,
      status_counts: counts,
      total_return_quantity: totalQty,
      total_return_value: totalVal,
      dispatched_return_quantity: dispQty,
      dispatched_return_value: dispVal,
      by_supplier: [],
      by_warehouse: [],
      filters_applied: {}
    };
  }, [summary, returns]);

  const handleSelectSupplier = async (supId: string) => {
    setCreateSupplierId(supId);
    setCreatePOId('');
    setCreateGRID('');
    setSelectedGR(null);
    setItemQuantities({});
    setAvailablePOs([]);
    setAvailableGRs([]);
    setCreateError(null);

    if (!supId) return;

    try {
      const res = await api.getPurchaseOrders({ supplier_id: supId });
      if (res.success) {
        setAvailablePOs(res.purchase_orders || []);
      }
    } catch (err: any) {
      setCreateError(err.message || 'Failed to load purchase orders for supplier.');
    }
  };

  const handleSelectPO = async (poId: string) => {
    setCreatePOId(poId);
    setCreateGRID('');
    setSelectedGR(null);
    setItemQuantities({});
    setAvailableGRs([]);
    setCreateError(null);

    if (!poId) return;

    try {
      const res = await api.getGoodsReceipts({ purchase_order_id: poId });
      if (res.success) {
        setAvailableGRs(res.goods_receipts || []);
      }
    } catch (err: any) {
      setCreateError(err.message || 'Failed to load goods receipts for purchase order.');
    }
  };

  const handleSelectGR = (grId: string) => {
    setCreateGRID(grId);
    setCreateError(null);

    const gr = availableGRs.find((g) => g.goods_receipt_id === grId);
    setSelectedGR(gr || null);

    if (gr) {
      const initialQtys: { [sku: string]: number } = {};
      gr.received_items.forEach((item) => {
        initialQtys[item.sku] = 0;
      });
      setItemQuantities(initialQtys);
    } else {
      setItemQuantities({});
    }
  };

  const createCalculatedSummary = useMemo(() => {
    if (!selectedGR) return { totalQty: 0, totalAmount: 0, activeLines: 0 };
    let totalQty = 0;
    let totalAmount = 0;
    let activeLines = 0;

    selectedGR.received_items.forEach((item) => {
      const q = itemQuantities[item.sku] || 0;
      if (q > 0) {
        activeLines++;
        totalQty += q;
        totalAmount += q * (item.unit_price || 0);
      }
    });

    return {
      totalQty,
      totalAmount: Math.round(totalAmount * 100) / 100,
      activeLines
    };
  }, [selectedGR, itemQuantities]);

  const resetCreateForm = () => {
    setCreateSupplierId('');
    setCreatePOId('');
    setCreateGRID('');
    setSelectedGR(null);
    setItemQuantities({});
    setReturnReason('');
    setCustomReason('');
    setReturnNotes('');
    setCreateError(null);
  };

  const handleSubmitCreateReturn = async () => {
    setCreateError(null);

    if (!createSupplierId) {
      setCreateError('Please select a Supplier.');
      return;
    }
    if (!createPOId) {
      setCreateError('Please select a Purchase Order.');
      return;
    }
    if (!createGRID || !selectedGR) {
      setCreateError('Please select an eligible Goods Receipt.');
      return;
    }

    const effectiveReason = returnReason === 'Other' ? customReason.trim() : returnReason.trim();
    if (!effectiveReason) {
      setCreateError('Return reason is required.');
      return;
    }

    const itemsPayload: { sku: string; return_quantity: number }[] = [];
    selectedGR.received_items.forEach((item) => {
      const qty = itemQuantities[item.sku] || 0;
      if (qty > 0) {
        itemsPayload.push({ sku: item.sku, return_quantity: qty });
      }
    });

    if (itemsPayload.length === 0) {
      setCreateError('Please enter a return quantity (> 0) for at least one item.');
      return;
    }

    setIsSubmittingCreate(true);
    try {
      const res = await api.createSupplierReturn({
        supplier_id: createSupplierId,
        purchase_order_id: createPOId,
        goods_receipt_id: createGRID,
        items: itemsPayload,
        return_reason: effectiveReason,
        notes: returnNotes.trim() || undefined
      });

      if (res.success) {
        showToast(`Draft return '${res.supplier_return.return_id}' created successfully!`);
        setIsCreateModalOpen(false);
        resetCreateForm();
        loadReturns();
        loadSummary();
      }
    } catch (err: any) {
      setCreateError(err.message || 'Failed to create supplier return.');
    } finally {
      setIsSubmittingCreate(false);
    }
  };

  const handleOpenEdit = (ret: SupplierReturn) => {
    setEditingReturn(ret);
    const qtys: { [sku: string]: number } = {};
    ret.items.forEach((item) => {
      qtys[item.sku] = item.return_quantity;
    });
    setEditItemQuantities(qtys);
    setEditReason(ret.return_reason);
    setEditNotes(ret.notes || '');
    setEditError(null);
    setIsEditModalOpen(true);
  };

  const handleSubmitEditReturn = async () => {
    if (!editingReturn) return;
    setEditError(null);

    const reason = editReason.trim();
    if (!reason) {
      setEditError('Return reason cannot be empty.');
      return;
    }

    const itemsPayload: { sku: string; return_quantity: number }[] = [];
    editingReturn.items.forEach((item) => {
      const qty = editItemQuantities[item.sku] || 0;
      if (qty > 0) {
        itemsPayload.push({ sku: item.sku, return_quantity: qty });
      }
    });

    if (itemsPayload.length === 0) {
      setEditError('At least one item must have a return quantity > 0.');
      return;
    }

    setIsSubmittingEdit(true);
    try {
      const res = await api.updateSupplierReturn(editingReturn.return_id, {
        items: itemsPayload,
        return_reason: reason,
        notes: editNotes.trim() || undefined
      });

      if (res.success) {
        showToast(`Return '${editingReturn.return_id}' updated successfully.`);
        setIsEditModalOpen(false);
        setEditingReturn(null);
        loadReturns();
        loadSummary();
      }
    } catch (err: any) {
      setEditError(err.message || 'Failed to update supplier return.');
    } finally {
      setIsSubmittingEdit(false);
    }
  };

  const handleOpenTracking = async (returnId: string) => {
    setIsLoadingTracking(true);
    setIsTrackingDrawerOpen(true);
    try {
      const res = await api.getSupplierReturnTracking(returnId);
      if (res.success) {
        setTrackingData(res.tracking);
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to load tracking data');
      setIsTrackingDrawerOpen(false);
    } finally {
      setIsLoadingTracking(false);
    }
  };

  /** Shared workflow action runner for Submit / Approve / Reject / Cancel / Dispatch. */
  const runReturnAction = async (
    actionFn: () => Promise<{ success: boolean }>,
    successMsg: string,
    fallbackError: string,
    onSuccess: () => void,
    alsoRefreshGlobal = false
  ) => {
    setIsActionLoading(true);
    setActionError(null);
    try {
      const res = await actionFn();
      if (res.success) {
        showToast(successMsg);
        onSuccess();
        setActionReturn(null);
        loadReturns();
        loadSummary();
        if (alsoRefreshGlobal) refreshData();
      }
    } catch (err: any) {
      setActionError(err.message || fallbackError);
    } finally {
      setIsActionLoading(false);
    }
  };

  const handleConfirmSubmit = () => {
    if (!actionReturn) return;
    runReturnAction(
      () => api.submitSupplierReturn(actionReturn.return_id),
      `Return '${actionReturn.return_id}' submitted for approval.`,
      'Failed to submit return for approval.',
      () => setIsSubmitModalOpen(false)
    );
  };

  const handleConfirmApprove = () => {
    if (!actionReturn) return;
    runReturnAction(
      () => api.approveSupplierReturn(actionReturn.return_id),
      `Return '${actionReturn.return_id}' approved successfully.`,
      'Failed to approve return.',
      () => setIsApproveModalOpen(false)
    );
  };

  const handleConfirmReject = () => {
    if (!actionReturn) return;
    const reason = rejectionReason.trim();
    if (!reason) {
      setActionError('Rejection reason is required.');
      return;
    }
    runReturnAction(
      () => api.rejectSupplierReturn(actionReturn.return_id, reason),
      `Return '${actionReturn.return_id}' has been rejected.`,
      'Failed to reject return.',
      () => {
        setIsRejectModalOpen(false);
        setRejectionReason('');
      }
    );
  };

  const handleConfirmCancel = () => {
    if (!actionReturn) return;
    runReturnAction(
      () => api.cancelSupplierReturn(actionReturn.return_id, cancellationReason.trim() || undefined),
      `Return '${actionReturn.return_id}' cancelled.`,
      'Failed to cancel return.',
      () => {
        setIsCancelModalOpen(false);
        setCancellationReason('');
      }
    );
  };

  const handleConfirmDispatch = () => {
    if (!actionReturn) return;
    runReturnAction(
      () => api.dispatchSupplierReturn(actionReturn.return_id),
      `Return '${actionReturn.return_id}' dispatched! Inventory updated.`,
      'Failed to dispatch return.',
      () => setIsDispatchModalOpen(false),
      true
    );
  };

  // Access denied view
  if (!viewPermission.allowed) {
    return (
      <div className="p-8 text-center bg-white rounded-2xl border border-black/[0.06] shadow-sm max-w-xl mx-auto my-12">
        <ShieldAlert className="w-12 h-12 text-rose-500 mx-auto mb-4" />
        <h2 className="text-xl font-semibold text-slate-800 mb-2">Access Restricted</h2>
        <p className="text-sm text-slate-500 mb-6">{viewPermission.reason}</p>
      </div>
    );
  }

  return (
    <div className="space-y-6 pb-12 animate-mac-fade">
      {/* Top Banner & Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-black/[0.06] pb-5">
        <div>
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-slate-900 text-white shadow-mac-card">
              <RotateCcw className="w-6 h-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-2xl font-bold tracking-tight text-slate-900">Supplier Returns</h1>
                <span className="px-2 py-0.5 rounded-md text-[11px] font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200/60 uppercase tracking-wider">
                  E5.5 Workflow
                </span>
              </div>
              <p className="text-xs text-slate-500 mt-0.5">
                Manage goods return authorizations, approval lifecycle, and warehouse dispatch deduction.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={() => {
              loadReturns();
              loadSummary();
            }}
            disabled={isLoading}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-700 bg-white border border-black/[0.08] rounded-xl hover:bg-slate-50 transition-all shadow-sm active:scale-95 disabled:opacity-50"
            title="Refresh Data"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
            Refresh
          </button>

          {managePermission.allowed && (
            <button
              onClick={() => {
                resetCreateForm();
                setIsCreateModalOpen(true);
              }}
              className="flex items-center gap-1.5 px-4 py-2 text-xs font-medium text-white bg-slate-900 rounded-xl hover:bg-slate-800 transition-all shadow-mac-card active:scale-95"
            >
              <Plus className="w-4 h-4" />
              Initiate Return
            </button>
          )}
        </div>
      </div>

      {/* Summary KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        <div className="bg-white p-4 rounded-2xl border border-black/[0.06] shadow-sm flex flex-col justify-between">
          <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wider">Total Returns</span>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-2xl font-bold text-slate-900">{computedSummary.total_returns}</span>
            <Layers className="w-4 h-4 text-slate-400" />
          </div>
        </div>

        <div className="bg-white p-4 rounded-2xl border border-black/[0.06] shadow-sm flex flex-col justify-between">
          <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wider">Draft</span>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-2xl font-bold text-slate-700">
              {computedSummary.status_counts['Draft'] || 0}
            </span>
            <Edit className="w-4 h-4 text-slate-400" />
          </div>
        </div>

        <div className="bg-white p-4 rounded-2xl border border-black/[0.06] shadow-sm flex flex-col justify-between">
          <span className="text-[11px] font-medium text-amber-700 uppercase tracking-wider">Pending Approval</span>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-2xl font-bold text-amber-600">
              {computedSummary.status_counts['Pending Approval'] || 0}
            </span>
            <Clock className="w-4 h-4 text-amber-500" />
          </div>
        </div>

        <div className="bg-white p-4 rounded-2xl border border-black/[0.06] shadow-sm flex flex-col justify-between">
          <span className="text-[11px] font-medium text-sky-700 uppercase tracking-wider">Approved</span>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-2xl font-bold text-sky-600">
              {computedSummary.status_counts['Approved'] || 0}
            </span>
            <CheckCircle2 className="w-4 h-4 text-sky-500" />
          </div>
        </div>

        <div className="bg-white p-4 rounded-2xl border border-black/[0.06] shadow-sm flex flex-col justify-between">
          <span className="text-[11px] font-medium text-emerald-700 uppercase tracking-wider">Dispatched</span>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-2xl font-bold text-emerald-600">
              {computedSummary.status_counts['Dispatched'] || 0}
            </span>
            <Truck className="w-4 h-4 text-emerald-500" />
          </div>
        </div>

        <div className="bg-white p-4 rounded-2xl border border-black/[0.06] shadow-sm flex flex-col justify-between">
          <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wider">Total Value</span>
          <div className="mt-2 flex items-baseline justify-between">
            <span className="text-xl font-bold text-slate-900 truncate" title={formatCurrencyINR(computedSummary.total_return_value)}>
              {formatCurrencyINR(computedSummary.total_return_value)}
            </span>
            <DollarSign className="w-4 h-4 text-slate-400" />
          </div>
        </div>
      </div>

      {/* No Active Supplier Warning Banner */}
      {suppliers.filter((s) => s.status === 'Active').length === 0 && !isLoading && (
        <div className="p-3.5 bg-amber-50 border border-amber-200/80 rounded-2xl flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-amber-900 text-xs">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-amber-600 flex-shrink-0" />
            <span>
              <strong>No active suppliers found:</strong> Supplier returns can only be created for active vendors. Please register or activate a supplier first.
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

      {/* Filter Toolbar */}
      <div className="bg-white p-3 rounded-2xl border border-black/[0.06] shadow-sm space-y-3">
        <div className="flex flex-col md:flex-row gap-3 items-center justify-between">
          <div className="relative flex-1 w-full">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search by Return ID, Supplier, PO, GR, or reason..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-4 py-2 text-xs rounded-xl bg-slate-50 border border-black/[0.06] focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-400 transition-all"
            />
            {searchQuery && (
              <button
                onClick={() => setSearchQuery('')}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <div className="flex items-center gap-2 w-full md:w-auto">
            <Warehouse className="w-4 h-4 text-slate-400" />
            <select
              value={warehouseFilter}
              onChange={(e) => setWarehouseFilter(e.target.value)}
              disabled={currentUser?.role === 'Warehouse Manager'}
              className="px-3 py-2 text-xs rounded-xl bg-slate-50 border border-black/[0.06] focus:outline-none focus:ring-2 focus:ring-slate-900/10 text-slate-700 disabled:opacity-60 disabled:cursor-not-allowed"
            >
              {currentUser?.role !== 'Warehouse Manager' && <option value="all">All Warehouses</option>}
              {warehouseLocations.map((wh) => (
                <option key={wh.id} value={wh.id}>
                  {wh.name} ({wh.id})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex items-center gap-1.5 overflow-x-auto pt-1 border-t border-black/[0.04]">
          {RETURN_STATUS_TABS.map((tab) => {
            const isSelected = statusFilter === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setStatusFilter(tab.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all whitespace-nowrap active:scale-95 ${
                  isSelected
                    ? 'bg-slate-900 text-white shadow-sm'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Returns Data Table */}
      <div className="bg-white rounded-2xl border border-black/[0.06] shadow-sm overflow-hidden">
        {isLoading ? (
          <div className="p-12 text-center text-slate-400 flex flex-col items-center justify-center gap-3">
            <Loader2 className="w-8 h-8 animate-spin text-slate-600" />
            <p className="text-xs font-medium text-slate-500">Loading supplier returns...</p>
          </div>
        ) : returns.length === 0 ? (
          <div className="p-12 text-center text-slate-500 flex flex-col items-center justify-center gap-2">
            <RotateCcw className="w-10 h-10 text-slate-300 stroke-[1.5]" />
            <h3 className="text-sm font-semibold text-slate-700">No Supplier Returns Found</h3>
            <p className="text-xs text-slate-400 max-w-sm">
              {searchQuery || statusFilter !== 'all' || warehouseFilter !== 'all'
                ? 'Try adjusting your filters or search keywords.'
                : 'No supplier return authorizations recorded yet.'}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50/80 text-[11px] font-semibold text-slate-500 uppercase tracking-wider border-b border-black/[0.06]">
                  <th className="py-3 px-4">Return ID</th>
                  <th className="py-3 px-4">Supplier</th>
                  <th className="py-3 px-4">PO & Goods Receipt</th>
                  <th className="py-3 px-4">Warehouse</th>
                  <th className="py-3 px-4">Items / Qty</th>
                  <th className="py-3 px-4">Total Amount</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Created Date</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-black/[0.04] text-xs text-slate-700">
                {returns.map((ret) => {
                  const isManagerForWh =
                    currentUser?.role === 'Admin' ||
                    (currentUser?.role === 'Warehouse Manager' &&
                      (currentUser.facility_id === 'all' || currentUser.facility_id === ret.warehouse_id));

                  return (
                    <tr key={ret.return_id} className="hover:bg-slate-50/60 transition-colors">
                      <td className="py-3.5 px-4 font-mono font-medium text-slate-900">
                        <button
                          onClick={() => handleOpenTracking(ret.return_id)}
                          className="text-slate-900 hover:text-indigo-600 hover:underline flex items-center gap-1 group font-mono font-semibold"
                          title="View Return Tracking & Audit History"
                        >
                          {ret.return_id}
                          <ArrowUpRight className="w-3 h-3 text-slate-400 group-hover:text-indigo-600 transition-colors" />
                        </button>
                      </td>

                      <td className="py-3.5 px-4">
                        <div className="font-medium text-slate-900">{ret.supplier_name}</div>
                        <div className="text-[11px] text-slate-400 font-mono">{ret.supplier_id}</div>
                      </td>

                      <td className="py-3.5 px-4">
                        <div className="flex flex-col gap-0.5">
                          <span className="font-mono text-slate-700 text-[11px]">{ret.purchase_order_id}</span>
                          <span className="font-mono text-slate-400 text-[10px]">{ret.goods_receipt_id}</span>
                        </div>
                      </td>

                      <td className="py-3.5 px-4">
                        <div className="text-slate-800">{ret.warehouse_name || ret.warehouse_id}</div>
                        <div className="text-[11px] text-slate-400 font-mono">{ret.warehouse_id}</div>
                      </td>

                      <td className="py-3.5 px-4">
                        <span className="font-medium text-slate-800">{ret.total_quantity} pcs</span>
                        <div className="text-[11px] text-slate-400">
                          {ret.items.length} {ret.items.length === 1 ? 'SKU' : 'SKUs'}
                        </div>
                      </td>

                      <td className="py-3.5 px-4 font-semibold text-slate-900">
                        {formatCurrencyINR(ret.total_amount)}
                      </td>

                      <td className="py-3.5 px-4">
                        <ReturnStatusBadge status={ret.status} />
                      </td>

                      <td className="py-3.5 px-4">
                        <div className="text-slate-800">{formatDateIN(ret.created_at)}</div>
                        <div className="text-[11px] text-slate-400">by {ret.created_by_name}</div>
                      </td>

                      <td className="py-3.5 px-4 text-right">
                        <div className="flex items-center justify-end gap-1.5">
                          {ret.status === 'Draft' && isManagerForWh && (
                            <>
                              <button
                                onClick={() => {
                                  setActionReturn(ret);
                                  setActionError(null);
                                  setIsSubmitModalOpen(true);
                                }}
                                className="px-2.5 py-1 text-[11px] font-medium text-white bg-slate-900 rounded-lg hover:bg-slate-800 transition-colors shadow-sm active:scale-95 flex items-center gap-1"
                                title="Submit for Approval"
                              >
                                <Send className="w-3 h-3" />
                                Submit
                              </button>
                              <button
                                onClick={() => handleOpenEdit(ret)}
                                className="p-1.5 text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-lg transition-colors"
                                title="Edit Draft"
                              >
                                <Edit className="w-3.5 h-3.5" />
                              </button>
                              <button
                                onClick={() => {
                                  setActionReturn(ret);
                                  setActionError(null);
                                  setCancellationReason('');
                                  setIsCancelModalOpen(true);
                                }}
                                className="p-1.5 text-rose-500 hover:text-rose-700 hover:bg-rose-50 rounded-lg transition-colors"
                                title="Cancel Return"
                              >
                                <X className="w-3.5 h-3.5" />
                              </button>
                            </>
                          )}

                          {ret.status === 'Pending Approval' && isManagerForWh && (
                            <>
                              <button
                                onClick={() => {
                                  setActionReturn(ret);
                                  setActionError(null);
                                  setIsApproveModalOpen(true);
                                }}
                                className="px-2.5 py-1 text-[11px] font-medium text-white bg-emerald-600 rounded-lg hover:bg-emerald-700 transition-colors shadow-sm active:scale-95 flex items-center gap-1"
                                title="Approve Return"
                              >
                                <Check className="w-3 h-3" />
                                Approve
                              </button>
                              <button
                                onClick={() => {
                                  setActionReturn(ret);
                                  setActionError(null);
                                  setRejectionReason('');
                                  setIsRejectModalOpen(true);
                                }}
                                className="px-2.5 py-1 text-[11px] font-medium text-rose-700 bg-rose-50 border border-rose-200 rounded-lg hover:bg-rose-100 transition-colors active:scale-95 flex items-center gap-1"
                                title="Reject Return"
                              >
                                <X className="w-3 h-3" />
                                Reject
                              </button>
                            </>
                          )}

                          {ret.status === 'Approved' && isManagerForWh && (
                            <button
                              onClick={() => {
                                setActionReturn(ret);
                                setActionError(null);
                                setIsDispatchModalOpen(true);
                              }}
                              className="px-2.5 py-1 text-[11px] font-medium text-white bg-emerald-600 rounded-lg hover:bg-emerald-700 transition-colors shadow-sm active:scale-95 flex items-center gap-1"
                              title="Dispatch stock to supplier"
                            >
                              <Truck className="w-3 h-3" />
                              Dispatch
                            </button>
                          )}

                          <button
                            onClick={() => handleOpenTracking(ret.return_id)}
                            className="p-1.5 text-slate-500 hover:text-slate-900 hover:bg-slate-100 rounded-lg transition-colors"
                            title="Tracking & Audit History"
                          >
                            <History className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <CreateReturnModal
        isOpen={isCreateModalOpen}
        onClose={() => {
          setIsCreateModalOpen(false);
          resetCreateForm();
        }}
        onNavigateSuppliers={() => {
          setIsCreateModalOpen(false);
          setActivePage('suppliers');
        }}
        suppliers={suppliers}
        createSupplierId={createSupplierId}
        createPOId={createPOId}
        createGRID={createGRID}
        availablePOs={availablePOs}
        availableGRs={availableGRs}
        selectedGR={selectedGR}
        itemQuantities={itemQuantities}
        setItemQuantities={setItemQuantities}
        returnReason={returnReason}
        setReturnReason={setReturnReason}
        customReason={customReason}
        setCustomReason={setCustomReason}
        returnNotes={returnNotes}
        setReturnNotes={setReturnNotes}
        isSubmittingCreate={isSubmittingCreate}
        createError={createError}
        createCalculatedSummary={createCalculatedSummary}
        onSelectSupplier={handleSelectSupplier}
        onSelectPO={handleSelectPO}
        onSelectGR={handleSelectGR}
        onSubmit={handleSubmitCreateReturn}
      />

      <EditReturnModal
        isOpen={isEditModalOpen}
        editingReturn={editingReturn}
        editItemQuantities={editItemQuantities}
        setEditItemQuantities={setEditItemQuantities}
        editReason={editReason}
        setEditReason={setEditReason}
        editNotes={editNotes}
        setEditNotes={setEditNotes}
        isSubmittingEdit={isSubmittingEdit}
        editError={editError}
        onClose={() => {
          setIsEditModalOpen(false);
          setEditingReturn(null);
        }}
        onSubmit={handleSubmitEditReturn}
      />

      <ReturnActionModals
        actionReturn={actionReturn}
        actionError={actionError}
        isActionLoading={isActionLoading}
        isSubmitModalOpen={isSubmitModalOpen}
        isApproveModalOpen={isApproveModalOpen}
        isRejectModalOpen={isRejectModalOpen}
        isCancelModalOpen={isCancelModalOpen}
        isDispatchModalOpen={isDispatchModalOpen}
        rejectionReason={rejectionReason}
        setRejectionReason={setRejectionReason}
        cancellationReason={cancellationReason}
        setCancellationReason={setCancellationReason}
        onCloseSubmit={() => {
          setIsSubmitModalOpen(false);
          setActionReturn(null);
        }}
        onCloseApprove={() => {
          setIsApproveModalOpen(false);
          setActionReturn(null);
        }}
        onCloseReject={() => {
          setIsRejectModalOpen(false);
          setActionReturn(null);
        }}
        onCloseCancel={() => {
          setIsCancelModalOpen(false);
          setActionReturn(null);
        }}
        onCloseDispatch={() => {
          setIsDispatchModalOpen(false);
          setActionReturn(null);
        }}
        onConfirmSubmit={handleConfirmSubmit}
        onConfirmApprove={handleConfirmApprove}
        onConfirmReject={handleConfirmReject}
        onConfirmCancel={handleConfirmCancel}
        onConfirmDispatch={handleConfirmDispatch}
      />

      <ReturnTrackingDrawer
        isOpen={isTrackingDrawerOpen}
        isLoading={isLoadingTracking}
        trackingData={trackingData}
        onClose={() => {
          setIsTrackingDrawerOpen(false);
          setTrackingData(null);
        }}
      />
    </div>
  );
};
