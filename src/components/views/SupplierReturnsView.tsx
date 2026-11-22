import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { Modal } from '../modals/Modal';
import { useInventory } from '../../context/InventoryContext';
import { api } from '../../services/api';
import {
  SupplierReturn,
  SupplierReturnItem,
  SupplierReturnStatus,
  SupplierReturnsSummary,
  SupplierReturnTracking,
  SupplierReturnAuditEvent,
  Supplier,
  PurchaseOrder,
  GoodsReceipt
} from '../../types/inventory';
import {
  canViewSupplierReturns,
  canManageSupplierReturns,
  canApproveSupplierReturns,
  canDispatchSupplierReturns
} from '../../utils/permissions';
import {
  RotateCcw,
  Plus,
  Search,
  Filter,
  CheckCircle2,
  AlertCircle,
  Eye,
  Warehouse,
  Building2,
  Clock,
  ArrowUpRight,
  FileText,
  Package,
  Calendar,
  X,
  RefreshCw,
  ShieldAlert,
  Loader2,
  Layers,
  Send,
  XCircle,
  Check,
  Ban,
  Truck,
  Edit,
  History,
  Info,
  DollarSign,
  AlertTriangle,
  Receipt
} from 'lucide-react';

const REASON_PRESETS = [
  'Damaged Fabric / Tears',
  'Stains / Discoloration',
  'Incorrect Size / Mislabeling',
  'Wrong Style / Color Delivered',
  'Poor Stitching / Workmanship Defect',
  'Over-shipment / Excess Quantity',
  'Transit Damage / Broken Packaging',
  'Other'
];

export const SupplierReturnsView: React.FC = () => {
  const { currentUser, showToast, locations, refreshData, setActivePage } = useInventory();

  // Permissions
  const viewPermission = canViewSupplierReturns(currentUser);
  const managePermission = canManageSupplierReturns(currentUser);
  const approvePermission = canApproveSupplierReturns(currentUser);
  const dispatchPermission = canDispatchSupplierReturns(currentUser);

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
  const [startDate, setStartDate] = useState<string>('');
  const [endDate, setEndDate] = useState<string>('');

  // Suppliers list for dropdowns
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);

  // Create Return Modal State
  const [isCreateModalOpen, setIsCreateModalOpen] = useState<boolean>(false);
  const [createStep, setCreateStep] = useState<number>(1);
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

  // Format currency in Indian Rupees
  const formatCurrency = (val: number) => {
    return `₹${val.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  };

  // Format Date & Time
  const formatDate = (isoString?: string | null) => {
    if (!isoString) return '—';
    try {
      const d = new Date(isoString);
      return d.toLocaleDateString('en-IN', {
        day: '2-digit',
        month: 'short',
        year: 'numeric'
      });
    } catch {
      return isoString;
    }
  };

  const formatDateTime = (isoString?: string | null) => {
    if (!isoString) return '—';
    try {
      const d = new Date(isoString);
      return d.toLocaleString('en-IN', {
        day: '2-digit',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
      });
    } catch {
      return isoString;
    }
  };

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
        warehouse_id: warehouseFilter !== 'all' ? warehouseFilter : undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined
      });
      if (res.success) {
        setSummary(res.summary);
      }
    } catch {
      // Summary aggregation fallback
    }
  }, [viewPermission.allowed, warehouseFilter, startDate, endDate]);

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

  // Fallback summary calculations if summary endpoint is loading or has zero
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

  // Handle supplier selection in create modal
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

  // Handle PO selection in create modal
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

  // Handle Goods Receipt selection in create modal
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

  // Calculate live return values for Create Modal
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

  // Submit Create Return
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
        itemsPayload.push({
          sku: item.sku,
          return_quantity: qty
        });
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

  const resetCreateForm = () => {
    setCreateStep(1);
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

  // Open Edit Draft Modal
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

  // Submit Edit Draft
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
        itemsPayload.push({
          sku: item.sku,
          return_quantity: qty
        });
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

  // Open Tracking & Timeline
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

  // Submit for Approval action
  const handleConfirmSubmit = async () => {
    if (!actionReturn) return;
    setIsActionLoading(true);
    setActionError(null);
    try {
      const res = await api.submitSupplierReturn(actionReturn.return_id);
      if (res.success) {
        showToast(`Return '${actionReturn.return_id}' submitted for approval.`);
        setIsSubmitModalOpen(false);
        setActionReturn(null);
        loadReturns();
        loadSummary();
      }
    } catch (err: any) {
      setActionError(err.message || 'Failed to submit return for approval.');
    } finally {
      setIsActionLoading(false);
    }
  };

  // Approve action
  const handleConfirmApprove = async () => {
    if (!actionReturn) return;
    setIsActionLoading(true);
    setActionError(null);
    try {
      const res = await api.approveSupplierReturn(actionReturn.return_id);
      if (res.success) {
        showToast(`Return '${actionReturn.return_id}' approved successfully.`);
        setIsApproveModalOpen(false);
        setActionReturn(null);
        loadReturns();
        loadSummary();
      }
    } catch (err: any) {
      setActionError(err.message || 'Failed to approve return.');
    } finally {
      setIsActionLoading(false);
    }
  };

  // Reject action
  const handleConfirmReject = async () => {
    if (!actionReturn) return;
    const reason = rejectionReason.trim();
    if (!reason) {
      setActionError('Rejection reason is required.');
      return;
    }
    setIsActionLoading(true);
    setActionError(null);
    try {
      const res = await api.rejectSupplierReturn(actionReturn.return_id, reason);
      if (res.success) {
        showToast(`Return '${actionReturn.return_id}' has been rejected.`);
        setIsRejectModalOpen(false);
        setRejectionReason('');
        setActionReturn(null);
        loadReturns();
        loadSummary();
      }
    } catch (err: any) {
      setActionError(err.message || 'Failed to reject return.');
    } finally {
      setIsActionLoading(false);
    }
  };

  // Cancel action
  const handleConfirmCancel = async () => {
    if (!actionReturn) return;
    setIsActionLoading(true);
    setActionError(null);
    try {
      const res = await api.cancelSupplierReturn(actionReturn.return_id, cancellationReason.trim() || undefined);
      if (res.success) {
        showToast(`Return '${actionReturn.return_id}' cancelled.`);
        setIsCancelModalOpen(false);
        setCancellationReason('');
        setActionReturn(null);
        loadReturns();
        loadSummary();
      }
    } catch (err: any) {
      setActionError(err.message || 'Failed to cancel return.');
    } finally {
      setIsActionLoading(false);
    }
  };

  // Dispatch action
  const handleConfirmDispatch = async () => {
    if (!actionReturn) return;
    setIsActionLoading(true);
    setActionError(null);
    try {
      const res = await api.dispatchSupplierReturn(actionReturn.return_id);
      if (res.success) {
        showToast(`Return '${actionReturn.return_id}' dispatched! Inventory updated.`);
        setIsDispatchModalOpen(false);
        setActionReturn(null);
        loadReturns();
        loadSummary();
        refreshData(); // Refresh global inventory context
      }
    } catch (err: any) {
      setActionError(err.message || 'Failed to dispatch return.');
    } finally {
      setIsActionLoading(false);
    }
  };

  // Status Badge Helper
  const renderStatusBadge = (status: SupplierReturnStatus) => {
    switch (status) {
      case 'Draft':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-700 border border-slate-200">
            <Edit className="w-3 h-3 text-slate-500" />
            Draft
          </span>
        );
      case 'Pending Approval':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-amber-50 text-amber-700 border border-amber-200">
            <Clock className="w-3 h-3 text-amber-500" />
            Pending Approval
          </span>
        );
      case 'Approved':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-sky-50 text-sky-700 border border-sky-200">
            <CheckCircle2 className="w-3 h-3 text-sky-500" />
            Approved
          </span>
        );
      case 'Dispatched':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
            <Truck className="w-3 h-3 text-emerald-600" />
            Dispatched
          </span>
        );
      case 'Rejected':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-rose-50 text-rose-700 border border-rose-200">
            <XCircle className="w-3 h-3 text-rose-500" />
            Rejected
          </span>
        );
      case 'Cancelled':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-zinc-100 text-zinc-600 border border-zinc-200">
            <Ban className="w-3 h-3 text-zinc-400" />
            Cancelled
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-gray-100 text-gray-700">
            {status}
          </span>
        );
    }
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
            <span className="text-xl font-bold text-slate-900 truncate" title={formatCurrency(computedSummary.total_return_value)}>
              {formatCurrency(computedSummary.total_return_value)}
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
          {/* Search Bar */}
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

          {/* Warehouse Filter */}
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

        {/* Status Filter Badges */}
        <div className="flex items-center gap-1.5 overflow-x-auto pt-1 border-t border-black/[0.04]">
          {[
            { id: 'all', label: 'All Statuses' },
            { id: 'Draft', label: 'Draft' },
            { id: 'Pending Approval', label: 'Pending Approval' },
            { id: 'Approved', label: 'Approved' },
            { id: 'Dispatched', label: 'Dispatched' },
            { id: 'Rejected', label: 'Rejected' },
            { id: 'Cancelled', label: 'Cancelled' }
          ].map((tab) => {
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
                      {/* Return ID */}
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

                      {/* Supplier */}
                      <td className="py-3.5 px-4">
                        <div className="font-medium text-slate-900">{ret.supplier_name}</div>
                        <div className="text-[11px] text-slate-400 font-mono">{ret.supplier_id}</div>
                      </td>

                      {/* PO & GR */}
                      <td className="py-3.5 px-4">
                        <div className="flex flex-col gap-0.5">
                          <span className="font-mono text-slate-700 text-[11px]">{ret.purchase_order_id}</span>
                          <span className="font-mono text-slate-400 text-[10px]">{ret.goods_receipt_id}</span>
                        </div>
                      </td>

                      {/* Warehouse */}
                      <td className="py-3.5 px-4">
                        <div className="text-slate-800">{ret.warehouse_name || ret.warehouse_id}</div>
                        <div className="text-[11px] text-slate-400 font-mono">{ret.warehouse_id}</div>
                      </td>

                      {/* Items / Qty */}
                      <td className="py-3.5 px-4">
                        <span className="font-medium text-slate-800">{ret.total_quantity} pcs</span>
                        <div className="text-[11px] text-slate-400">
                          {ret.items.length} {ret.items.length === 1 ? 'SKU' : 'SKUs'}
                        </div>
                      </td>

                      {/* Total Amount */}
                      <td className="py-3.5 px-4 font-semibold text-slate-900">
                        {formatCurrency(ret.total_amount)}
                      </td>

                      {/* Status */}
                      <td className="py-3.5 px-4">{renderStatusBadge(ret.status)}</td>

                      {/* Created Date */}
                      <td className="py-3.5 px-4">
                        <div className="text-slate-800">{formatDate(ret.created_at)}</div>
                        <div className="text-[11px] text-slate-400">by {ret.created_by_name}</div>
                      </td>

                      {/* Actions */}
                      <td className="py-3.5 px-4 text-right">
                        <div className="flex items-center justify-end gap-1.5">
                          {/* Workflow buttons depending on status and role */}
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

                          {/* Detail & History Action */}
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

      {/* ==================================================== */}
      {/* CREATE RETURN AUTHORIZATION MODAL                     */}
      {/* ==================================================== */}
      <Modal
        isOpen={isCreateModalOpen}
        onClose={() => {
          setIsCreateModalOpen(false);
          resetCreateForm();
        }}
        maxWidth="max-w-3xl"
        icon={
          <div className="p-2 rounded-xl bg-slate-900 text-white inline-flex">
            <RotateCcw className="w-4 h-4" />
          </div>
        }
        title="Initiate Supplier Return"
        subtitle="Draft a return authorization against an eligible goods receipt."
        footer={
          <div className="flex items-center justify-between w-full">
            <div className="text-xs text-slate-500">
              Draft returns will <strong className="text-slate-700">not</strong> deduct warehouse inventory.
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  setIsCreateModalOpen(false);
                  resetCreateForm();
                }}
                className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-200/60 rounded-xl transition-colors cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSubmitCreateReturn}
                disabled={isSubmittingCreate || createCalculatedSummary.totalQty === 0}
                className="px-5 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded-xl transition-all shadow-mac-card active:scale-95 disabled:opacity-50 flex items-center gap-1.5 cursor-pointer"
              >
                {isSubmittingCreate && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Save as Draft
              </button>
            </div>
          </div>
        }
      >
        <div className="space-y-5">
          {createError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-start gap-2 animate-mac-fade">
              <AlertCircle className="w-4 h-4 text-rose-500 flex-shrink-0 mt-0.5" />
              <span className="flex-1 font-medium">{createError}</span>
            </div>
          )}

          {suppliers.filter((s) => s.status === 'Active').length === 0 && (
            <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <AlertCircle className="w-4 h-4 text-amber-600 flex-shrink-0" />
                <span>No active suppliers registered. Please register an active supplier first.</span>
              </div>
              <button
                type="button"
                onClick={() => {
                  setIsCreateModalOpen(false);
                  setActivePage('suppliers');
                }}
                className="px-2.5 py-1 bg-amber-600 hover:bg-amber-700 text-white font-semibold rounded-lg text-[11px] cursor-pointer"
              >
                Go to Suppliers Directory →
              </button>
            </div>
          )}

          {/* Step 1: Supplier & Order Selection */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {/* Supplier */}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                1. Select Active Supplier <span className="text-rose-500">*</span>
              </label>
              <select
                value={createSupplierId}
                onChange={(e) => handleSelectSupplier(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 border border-black/[0.08] focus:outline-none focus:ring-2 focus:ring-slate-900/10 text-slate-800"
              >
                <option value="">— Select Supplier —</option>
                {suppliers
                  .filter((s) => s.status === 'Active')
                  .map((sup) => (
                    <option key={sup.supplier_id} value={sup.supplier_id}>
                      {sup.supplier_name} ({sup.supplier_id})
                    </option>
                  ))}
              </select>
            </div>

            {/* Purchase Order */}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                2. Select Purchase Order <span className="text-rose-500">*</span>
              </label>
              <select
                value={createPOId}
                onChange={(e) => handleSelectPO(e.target.value)}
                disabled={!createSupplierId || availablePOs.length === 0}
                className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 border border-black/[0.08] focus:outline-none focus:ring-2 focus:ring-slate-900/10 text-slate-800 disabled:opacity-50"
              >
                <option value="">
                  {!createSupplierId
                    ? 'Select supplier first'
                    : availablePOs.length === 0
                    ? 'No POs found'
                    : '— Select PO —'}
                </option>
                {availablePOs.map((po) => (
                  <option key={po.purchase_order_id} value={po.purchase_order_id}>
                    {po.purchase_order_id} ({po.status})
                  </option>
                ))}
              </select>
            </div>

            {/* Goods Receipt */}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                3. Select Goods Receipt <span className="text-rose-500">*</span>
              </label>
              <select
                value={createGRID}
                onChange={(e) => handleSelectGR(e.target.value)}
                disabled={!createPOId || availableGRs.length === 0}
                className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 border border-black/[0.08] focus:outline-none focus:ring-2 focus:ring-slate-900/10 text-slate-800 disabled:opacity-50"
              >
                <option value="">
                  {!createPOId
                    ? 'Select PO first'
                    : availableGRs.length === 0
                    ? 'No Goods Receipts found'
                    : '— Select Goods Receipt —'}
                </option>
                {availableGRs.map((gr) => (
                  <option key={gr.goods_receipt_id} value={gr.goods_receipt_id}>
                    {gr.goods_receipt_id} (Rcvd: {gr.total_received_quantity} pcs)
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Step 2: Items Table from Selected Goods Receipt */}
          {selectedGR && (
            <div className="space-y-3">
              <div className="flex items-center justify-between border-t border-black/[0.06] pt-3">
                <div>
                  <h4 className="text-xs font-semibold text-slate-800">
                    Received SKUs in Goods Receipt {selectedGR.goods_receipt_id}
                  </h4>
                  <p className="text-[11px] text-slate-500">
                    Warehouse: {selectedGR.warehouse_name || selectedGR.warehouse_id} • Receipt Date:{' '}
                    {formatDate(selectedGR.receipt_date)}
                  </p>
                </div>
                <span className="text-[11px] font-medium text-slate-500">
                  Active Lines: {createCalculatedSummary.activeLines} / {selectedGR.received_items.length}
                </span>
              </div>

              <div className="border border-black/[0.06] rounded-xl overflow-hidden">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="bg-slate-50 text-[11px] font-semibold text-slate-500 border-b border-black/[0.06]">
                      <th className="py-2.5 px-3">SKU</th>
                      <th className="py-2.5 px-3">Product Name</th>
                      <th className="py-2.5 px-3 text-center">Rcvd Qty</th>
                      <th className="py-2.5 px-3 text-center">Return Qty</th>
                      <th className="py-2.5 px-3 text-right">Unit Price</th>
                      <th className="py-2.5 px-3 text-right">Line Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-black/[0.04]">
                    {selectedGR.received_items.map((item) => {
                      const currentQty = itemQuantities[item.sku] || 0;
                      const lineTotal = currentQty * (item.unit_price || 0);
                      const maxQty = item.received_quantity;

                      return (
                        <tr key={item.sku} className="hover:bg-slate-50/50">
                          <td className="py-2.5 px-3 font-mono font-medium text-slate-900">{item.sku}</td>
                          <td className="py-2.5 px-3 text-slate-700">{item.product_name || '—'}</td>
                          <td className="py-2.5 px-3 text-center font-medium text-slate-600">
                            {item.received_quantity}
                          </td>
                          <td className="py-2.5 px-3 text-center">
                            <div className="inline-flex items-center gap-1.5">
                              <button
                                type="button"
                                onClick={() =>
                                  setItemQuantities((prev) => ({
                                    ...prev,
                                    [item.sku]: Math.max(0, (prev[item.sku] || 0) - 1)
                                  }))
                                }
                                className="w-6 h-6 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold flex items-center justify-center text-xs active:scale-95 cursor-pointer"
                              >
                                -
                              </button>
                              <input
                                type="number"
                                min="0"
                                max={maxQty}
                                value={currentQty}
                                onChange={(e) => {
                                  const val = Math.max(0, Math.min(maxQty, parseInt(e.target.value) || 0));
                                  setItemQuantities((prev) => ({
                                    ...prev,
                                    [item.sku]: val
                                  }));
                                }}
                                className="w-14 text-center py-1 text-xs font-semibold rounded-md border border-black/[0.08] bg-white focus:outline-none focus:ring-1 focus:ring-slate-900"
                              />
                              <button
                                type="button"
                                onClick={() =>
                                  setItemQuantities((prev) => ({
                                    ...prev,
                                    [item.sku]: Math.min(maxQty, (prev[item.sku] || 0) + 1)
                                  }))
                                }
                                className="w-6 h-6 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold flex items-center justify-center text-xs active:scale-95 cursor-pointer"
                              >
                                +
                              </button>
                            </div>
                          </td>
                          <td className="py-2.5 px-3 text-right text-slate-600 font-mono">
                            {formatCurrency(item.unit_price || 0)}
                          </td>
                          <td className="py-2.5 px-3 text-right font-semibold text-slate-900 font-mono">
                            {formatCurrency(lineTotal)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                  <tfoot>
                    <tr className="bg-slate-50/80 font-semibold text-xs border-t border-black/[0.06]">
                      <td colSpan={3} className="py-2.5 px-3 text-slate-700">
                        Totals
                      </td>
                      <td className="py-2.5 px-3 text-center text-slate-900 font-bold">
                        {createCalculatedSummary.totalQty} pcs
                      </td>
                      <td></td>
                      <td className="py-2.5 px-3 text-right text-slate-900 font-bold font-mono">
                        {formatCurrency(createCalculatedSummary.totalAmount)}
                      </td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            </div>
          )}

          {/* Step 3: Reason & Notes */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 border-t border-black/[0.06] pt-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Return Reason <span className="text-rose-500">*</span>
              </label>
              <select
                value={returnReason}
                onChange={(e) => setReturnReason(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 border border-black/[0.08] focus:outline-none focus:ring-2 focus:ring-slate-900/10 text-slate-800 mb-2"
              >
                <option value="">— Select Common Reason —</option>
                {REASON_PRESETS.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>

              {returnReason === 'Other' && (
                <input
                  type="text"
                  placeholder="Specify specific return reason..."
                  value={customReason}
                  onChange={(e) => setCustomReason(e.target.value)}
                  className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 border border-black/[0.08] focus:outline-none focus:ring-2 focus:ring-slate-900/10 text-slate-800"
                />
              )}
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Internal Notes (Optional)
              </label>
              <textarea
                rows={3}
                placeholder="Add batch inspection details, discrepancy memo..."
                value={returnNotes}
                onChange={(e) => setReturnNotes(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 border border-black/[0.08] focus:outline-none focus:ring-2 focus:ring-slate-900/10 text-slate-800"
              />
            </div>
          </div>
        </div>
      </Modal>

      {/* ==================================================== */}
      {/* EDIT DRAFT RETURN MODAL                              */}
      {/* ==================================================== */}
      {editingReturn && (
        <Modal
          isOpen={isEditModalOpen}
          onClose={() => {
            setIsEditModalOpen(false);
            setEditingReturn(null);
          }}
          maxWidth="max-w-2xl"
          icon={
            <div className="p-2 rounded-xl bg-slate-900 text-white inline-flex">
              <Edit className="w-4 h-4" />
            </div>
          }
          title={`Edit Draft Return ${editingReturn.return_id}`}
          subtitle={`Supplier: ${editingReturn.supplier_name} • Warehouse: ${editingReturn.warehouse_name}`}
          footer={
            <div className="flex items-center justify-end gap-2 w-full">
              <button
                type="button"
                onClick={() => {
                  setIsEditModalOpen(false);
                  setEditingReturn(null);
                }}
                className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-200/60 rounded-xl transition-colors cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSubmitEditReturn}
                disabled={isSubmittingEdit}
                className="px-5 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded-xl transition-all shadow-mac-card active:scale-95 disabled:opacity-50 flex items-center gap-1.5 cursor-pointer"
              >
                {isSubmittingEdit && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Save Changes
              </button>
            </div>
          }
        >
          <div className="space-y-4">
            {editError && (
              <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-start gap-2">
                <AlertCircle className="w-4 h-4 text-rose-500 flex-shrink-0 mt-0.5" />
                <span className="flex-1 font-medium">{editError}</span>
              </div>
            )}

            {/* Items editing table */}
            <div className="border border-black/[0.06] rounded-xl overflow-hidden">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="bg-slate-50 text-[11px] font-semibold text-slate-500 border-b border-black/[0.06]">
                    <th className="py-2.5 px-3">SKU</th>
                    <th className="py-2.5 px-3">Product Name</th>
                    <th className="py-2.5 px-3 text-center">Rcvd</th>
                    <th className="py-2.5 px-3 text-center">Return Qty</th>
                    <th className="py-2.5 px-3 text-right">Unit Price</th>
                    <th className="py-2.5 px-3 text-right">Line Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-black/[0.04]">
                  {editingReturn.items.map((item) => {
                    const qty = editItemQuantities[item.sku] || 0;
                    const maxQty = item.received_quantity;
                    const lineTot = qty * item.unit_price;

                    return (
                      <tr key={item.sku}>
                        <td className="py-2.5 px-3 font-mono font-medium text-slate-900">{item.sku}</td>
                        <td className="py-2.5 px-3 text-slate-700">{item.product_name}</td>
                        <td className="py-2.5 px-3 text-center text-slate-500">{item.received_quantity}</td>
                        <td className="py-2.5 px-3 text-center">
                          <input
                            type="number"
                            min="0"
                            max={maxQty}
                            value={qty}
                            onChange={(e) => {
                              const val = Math.max(0, Math.min(maxQty, parseInt(e.target.value) || 0));
                              setEditItemQuantities((prev) => ({
                                ...prev,
                                [item.sku]: val
                              }));
                            }}
                            className="w-16 text-center py-1 text-xs font-semibold rounded-md border border-black/[0.08] bg-white focus:outline-none focus:ring-1 focus:ring-slate-900"
                          />
                        </td>
                        <td className="py-2.5 px-3 text-right text-slate-600 font-mono">
                          {formatCurrency(item.unit_price)}
                        </td>
                        <td className="py-2.5 px-3 text-right font-semibold text-slate-900 font-mono">
                          {formatCurrency(lineTot)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Return Reason <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                value={editReason}
                onChange={(e) => setEditReason(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 border border-black/[0.08] focus:outline-none focus:ring-2 focus:ring-slate-900/10 text-slate-800"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Notes</label>
              <textarea
                rows={2}
                value={editNotes}
                onChange={(e) => setEditNotes(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 border border-black/[0.08] focus:outline-none focus:ring-2 focus:ring-slate-900/10 text-slate-800"
              />
            </div>
          </div>
        </Modal>
      )}

      {/* ==================================================== */}
      {/* SUBMIT FOR APPROVAL CONFIRMATION MODAL               */}
      {/* ==================================================== */}
      {actionReturn && (
        <Modal
          isOpen={isSubmitModalOpen}
          onClose={() => {
            setIsSubmitModalOpen(false);
            setActionReturn(null);
          }}
          maxWidth="max-w-md"
          icon={
            <div className="p-2 rounded-xl bg-indigo-50 text-indigo-600 inline-flex">
              <Send className="w-5 h-5" />
            </div>
          }
          title="Submit Return for Approval"
          subtitle={
            <span>
              Return ID: <strong className="font-mono text-slate-700">{actionReturn.return_id}</strong>
            </span>
          }
          footer={
            <div className="flex items-center justify-end gap-2 w-full">
              <button
                type="button"
                onClick={() => {
                  setIsSubmitModalOpen(false);
                  setActionReturn(null);
                }}
                className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 rounded-xl cursor-pointer"
              >
                Back
              </button>
              <button
                type="button"
                onClick={handleConfirmSubmit}
                disabled={isActionLoading}
                className="px-5 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded-xl transition-all shadow-mac-card active:scale-95 disabled:opacity-50 flex items-center gap-1.5 cursor-pointer"
              >
                {isActionLoading && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Confirm Submission
              </button>
            </div>
          }
        >
          <div className="space-y-4">
            {actionError && (
              <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">
                {actionError}
              </div>
            )}

            <p className="text-xs text-slate-600 leading-relaxed">
              Transition return <strong>{actionReturn.return_id}</strong> from <em>Draft</em> to{' '}
              <em>Pending Approval</em>? An Administrator or Warehouse Manager will review the request before
              authorizing dispatch.
            </p>

            <div className="p-3 bg-slate-50 rounded-xl border border-black/[0.04] text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-slate-500">Supplier:</span>
                <span className="font-medium text-slate-800">{actionReturn.supplier_name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Total Quantity:</span>
                <span className="font-semibold text-slate-900">{actionReturn.total_quantity} pcs</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Total Value:</span>
                <span className="font-semibold text-slate-900 font-mono">
                  {formatCurrency(actionReturn.total_amount)}
                </span>
              </div>
            </div>
          </div>
        </Modal>
      )}

      {/* ==================================================== */}
      {/* APPROVE RETURN MODAL                                 */}
      {/* ==================================================== */}
      {actionReturn && (
        <Modal
          isOpen={isApproveModalOpen}
          onClose={() => {
            setIsApproveModalOpen(false);
            setActionReturn(null);
          }}
          maxWidth="max-w-md"
          icon={
            <div className="p-2 rounded-xl bg-emerald-50 text-emerald-600 inline-flex">
              <CheckCircle2 className="w-5 h-5" />
            </div>
          }
          title="Approve Supplier Return"
          subtitle={
            <span>
              Return ID: <strong className="font-mono text-slate-700">{actionReturn.return_id}</strong>
            </span>
          }
          footer={
            <div className="flex items-center justify-end gap-2 w-full">
              <button
                type="button"
                onClick={() => {
                  setIsApproveModalOpen(false);
                  setActionReturn(null);
                }}
                className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 rounded-xl cursor-pointer"
              >
                Back
              </button>
              <button
                type="button"
                onClick={handleConfirmApprove}
                disabled={isActionLoading}
                className="px-5 py-2 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-xl transition-all shadow-mac-card active:scale-95 disabled:opacity-50 flex items-center gap-1.5 cursor-pointer"
              >
                {isActionLoading && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Authorize Return
              </button>
            </div>
          }
        >
          <div className="space-y-4">
            {actionError && (
              <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">
                {actionError}
              </div>
            )}

            <p className="text-xs text-slate-600 leading-relaxed">
              Are you sure you want to approve this supplier return? Once approved, warehouse staff can execute the
              physical dispatch to debit warehouse stock.
            </p>

            <div className="p-3 bg-slate-50 rounded-xl border border-black/[0.04] text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-slate-500">Reason:</span>
                <span className="font-medium text-slate-800">{actionReturn.return_reason}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Total Quantity:</span>
                <span className="font-semibold text-slate-900">{actionReturn.total_quantity} pcs</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Total Amount:</span>
                <span className="font-semibold text-slate-900 font-mono">
                  {formatCurrency(actionReturn.total_amount)}
                </span>
              </div>
            </div>
          </div>
        </Modal>
      )}

      {/* ==================================================== */}
      {/* REJECT RETURN MODAL                                  */}
      {/* ==================================================== */}
      {actionReturn && (
        <Modal
          isOpen={isRejectModalOpen}
          onClose={() => {
            setIsRejectModalOpen(false);
            setActionReturn(null);
          }}
          maxWidth="max-w-md"
          icon={
            <div className="p-2 rounded-xl bg-rose-50 text-rose-600 inline-flex">
              <XCircle className="w-5 h-5" />
            </div>
          }
          title="Reject Supplier Return"
          subtitle={
            <span>
              Return ID: <strong className="font-mono text-slate-700">{actionReturn.return_id}</strong>
            </span>
          }
          footer={
            <div className="flex items-center justify-end gap-2 w-full">
              <button
                type="button"
                onClick={() => {
                  setIsRejectModalOpen(false);
                  setActionReturn(null);
                }}
                className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 rounded-xl cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmReject}
                disabled={isActionLoading || !rejectionReason.trim()}
                className="px-5 py-2 text-xs font-semibold text-white bg-rose-600 hover:bg-rose-700 rounded-xl transition-all shadow-mac-card active:scale-95 disabled:opacity-50 flex items-center gap-1.5 cursor-pointer"
              >
                {isActionLoading && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Confirm Rejection
              </button>
            </div>
          }
        >
          <div className="space-y-4">
            {actionError && (
              <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">
                {actionError}
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Rejection Reason <span className="text-rose-500">*</span>
              </label>
              <textarea
                rows={3}
                placeholder="State the reason for rejecting this return..."
                value={rejectionReason}
                onChange={(e) => setRejectionReason(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 border border-black/[0.08] focus:outline-none focus:ring-2 focus:ring-rose-500/20 text-slate-800"
              />
            </div>
          </div>
        </Modal>
      )}

      {/* ==================================================== */}
      {/* CANCEL RETURN MODAL                                  */}
      {/* ==================================================== */}
      {actionReturn && (
        <Modal
          isOpen={isCancelModalOpen}
          onClose={() => {
            setIsCancelModalOpen(false);
            setActionReturn(null);
          }}
          maxWidth="max-w-md"
          icon={
            <div className="p-2 rounded-xl bg-zinc-100 text-zinc-600 inline-flex">
              <Ban className="w-5 h-5" />
            </div>
          }
          title="Cancel Draft Return"
          subtitle={
            <span>
              Return ID: <strong className="font-mono text-slate-700">{actionReturn.return_id}</strong>
            </span>
          }
          footer={
            <div className="flex items-center justify-end gap-2 w-full">
              <button
                type="button"
                onClick={() => {
                  setIsCancelModalOpen(false);
                  setActionReturn(null);
                }}
                className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 rounded-xl cursor-pointer"
              >
                Back
              </button>
              <button
                type="button"
                onClick={handleConfirmCancel}
                disabled={isActionLoading}
                className="px-5 py-2 text-xs font-semibold text-white bg-zinc-800 hover:bg-zinc-900 rounded-xl transition-all shadow-mac-card active:scale-95 disabled:opacity-50 flex items-center gap-1.5 cursor-pointer"
              >
                {isActionLoading && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Confirm Cancellation
              </button>
            </div>
          }
        >
          <div className="space-y-4">
            {actionError && (
              <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">
                {actionError}
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Cancellation Reason (Optional)
              </label>
              <input
                type="text"
                placeholder="Why is this draft return being cancelled?"
                value={cancellationReason}
                onChange={(e) => setCancellationReason(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 border border-black/[0.08] focus:outline-none focus:ring-2 focus:ring-slate-900/10 text-slate-800"
              />
            </div>
          </div>
        </Modal>
      )}

      {/* ==================================================== */}
      {/* DISPATCH CONFIRMATION MODAL (EXPLICIT WARNING)       */}
      {/* ==================================================== */}
      {actionReturn && (
        <Modal
          isOpen={isDispatchModalOpen}
          onClose={() => {
            setIsDispatchModalOpen(false);
            setActionReturn(null);
          }}
          maxWidth="max-w-lg"
          icon={
            <div className="p-2 rounded-xl bg-emerald-50 text-emerald-600 inline-flex">
              <Truck className="w-5 h-5" />
            </div>
          }
          title="Dispatch Supplier Return"
          subtitle={
            <span>
              Return ID: <strong className="font-mono text-slate-700">{actionReturn.return_id}</strong>
            </span>
          }
          footer={
            <div className="flex items-center justify-end gap-2 w-full">
              <button
                type="button"
                onClick={() => {
                  setIsDispatchModalOpen(false);
                  setActionReturn(null);
                }}
                className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 rounded-xl cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDispatch}
                disabled={isActionLoading}
                className="px-5 py-2 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-xl transition-all shadow-mac-card active:scale-95 disabled:opacity-50 flex items-center gap-1.5 cursor-pointer"
              >
                {isActionLoading && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Confirm & Dispatch Stock
              </button>
            </div>
          }
        >
          <div className="space-y-5">
            {/* Warning Alert Banner */}
            <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900 flex items-start gap-2.5">
              <AlertTriangle className="w-5 h-5 text-amber-600 flex-shrink-0 mt-0.5" />
              <div className="leading-relaxed">
                <strong className="font-semibold block mb-0.5">Physical Inventory Reduction:</strong>
                Dispatching will immediately deduct{' '}
                <strong className="font-semibold">{actionReturn.total_quantity} pcs</strong> from warehouse{' '}
                <strong className="font-semibold">{actionReturn.warehouse_id}</strong> inventory and create an
                irreversible <em>'Supplier Return'</em> stock transaction.
              </div>
            </div>

            {actionError && (
              <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">
                {actionError}
              </div>
            )}

            {/* Items to be deducted */}
            <div className="border border-black/[0.06] rounded-xl overflow-hidden max-h-48 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="bg-slate-50 text-[11px] font-semibold text-slate-500 border-b border-black/[0.06]">
                    <th className="py-2 px-3">SKU</th>
                    <th className="py-2 px-3">Product Name</th>
                    <th className="py-2 px-3 text-right">Deduction Qty</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-black/[0.04]">
                  {actionReturn.items.map((item) => (
                    <tr key={item.sku}>
                      <td className="py-2 px-3 font-mono font-medium text-slate-900">{item.sku}</td>
                      <td className="py-2 px-3 text-slate-700">{item.product_name}</td>
                      <td className="py-2 px-3 text-right font-bold text-rose-600">
                        -{item.return_quantity} pcs
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </Modal>
      )}

      {/* ==================================================== */}
      {/* TRACKING & CHRONOLOGICAL AUDIT TIMELINE DRAWER       */}
      {/* ==================================================== */}
      {isTrackingDrawerOpen &&
        createPortal(
          <div
            className="fixed inset-0 z-[9999] flex justify-end bg-black/40 backdrop-blur-sm animate-modal-backdrop"
            onClick={(e) => {
              if (e.target === e.currentTarget) {
                setIsTrackingDrawerOpen(false);
                setTrackingData(null);
              }
            }}
          >
          <div className="bg-white w-full max-w-xl h-full shadow-mac-pop border-l border-black/[0.08] flex flex-col overflow-hidden animate-slide-left">
            {/* Drawer Header */}
            <div className="px-6 py-4 border-b border-black/[0.06] flex items-center justify-between bg-slate-50/70">
              <div className="flex items-center gap-2.5">
                <div className="p-2 rounded-xl bg-slate-900 text-white">
                  <History className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-base font-semibold text-slate-900">
                    Return Tracking & Timeline
                  </h3>
                  <p className="text-[11px] text-slate-500 font-mono">
                    {trackingData?.return_id || 'Loading...'}
                  </p>
                </div>
              </div>
              <button
                onClick={() => {
                  setIsTrackingDrawerOpen(false);
                  setTrackingData(null);
                }}
                className="text-slate-400 hover:text-slate-600 p-1.5 rounded-lg hover:bg-slate-100 transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Drawer Body */}
            <div className="flex-1 overflow-y-auto p-6 space-y-6">
              {isLoadingTracking || !trackingData ? (
                <div className="p-12 text-center text-slate-400 flex flex-col items-center justify-center gap-3">
                  <Loader2 className="w-8 h-8 animate-spin text-slate-600" />
                  <p className="text-xs font-medium text-slate-500">Loading audit history...</p>
                </div>
              ) : (
                <>
                  {/* Status & Key Meta Card */}
                  <div className="p-4 rounded-xl bg-slate-50 border border-black/[0.06] space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs text-slate-500 font-medium">Lifecycle Status:</span>
                      {renderStatusBadge(trackingData.status)}
                    </div>
                    <div className="grid grid-cols-2 gap-2 text-xs border-t border-black/[0.04] pt-2">
                      <div>
                        <span className="text-slate-400 block text-[11px]">Supplier</span>
                        <strong className="text-slate-800">{trackingData.supplier.supplier_name}</strong>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[11px]">Warehouse</span>
                        <strong className="text-slate-800">{trackingData.warehouse.warehouse_name}</strong>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[11px]">PO Reference</span>
                        <span className="font-mono text-slate-700">{trackingData.purchase_order_id}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[11px]">GR Reference</span>
                        <span className="font-mono text-slate-700">{trackingData.goods_receipt_id}</span>
                      </div>
                    </div>
                  </div>

                  {/* Financial & Quantities Summary */}
                  <div className="grid grid-cols-2 gap-3">
                    <div className="p-3 bg-white rounded-xl border border-black/[0.06] shadow-sm">
                      <span className="text-[11px] text-slate-500 uppercase tracking-wider block">
                        Total Quantity
                      </span>
                      <span className="text-lg font-bold text-slate-900 mt-1 block">
                        {trackingData.financial_totals.total_quantity} pcs
                      </span>
                    </div>
                    <div className="p-3 bg-white rounded-xl border border-black/[0.06] shadow-sm">
                      <span className="text-[11px] text-slate-500 uppercase tracking-wider block">
                        Total Value
                      </span>
                      <span className="text-lg font-bold text-slate-900 mt-1 block font-mono">
                        {formatCurrency(trackingData.financial_totals.total_amount)}
                      </span>
                    </div>
                  </div>

                  {/* Financial Credit Integration Banner */}
                  {(trackingData.credit_id || trackingData.status === 'Dispatched') && (
                    <div className="p-3 bg-indigo-50/70 border border-indigo-200/80 rounded-xl flex items-center justify-between">
                      <div className="flex items-center gap-2.5">
                        <div className="w-8 h-8 rounded-lg bg-indigo-100 flex items-center justify-center text-indigo-700">
                          <Receipt className="w-4 h-4" />
                        </div>
                        <div>
                          <span className="text-xs font-semibold text-indigo-950 block">Supplier Credit Note</span>
                          <span className="text-[10px] text-indigo-700 font-mono">
                            {trackingData.credit_id ? `Credit Ref: ${trackingData.credit_id}` : 'Automatic Credit on Dispatch'}
                          </span>
                        </div>
                      </div>
                      <div className="text-right">
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-indigo-100 text-indigo-800 border border-indigo-200/60">
                          {trackingData.credit_status || 'Applied'}
                        </span>
                        <span className="text-xs font-bold text-indigo-900 block mt-0.5 font-mono">
                          {formatCurrency(trackingData.credit_amount ?? trackingData.financial_totals.total_amount)}
                        </span>
                      </div>
                    </div>
                  )}

                  {/* Items List */}
                  <div>
                    <h4 className="text-xs font-semibold text-slate-800 mb-2">Authorized Items</h4>
                    <div className="border border-black/[0.06] rounded-xl overflow-hidden">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr className="bg-slate-50 text-[11px] font-semibold text-slate-500 border-b border-black/[0.06]">
                            <th className="py-2 px-3">SKU</th>
                            <th className="py-2 px-3">Product</th>
                            <th className="py-2 px-3 text-center">Qty</th>
                            <th className="py-2 px-3 text-right">Amount</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-black/[0.04]">
                          {trackingData.items.map((it) => (
                            <tr key={it.sku}>
                              <td className="py-2 px-3 font-mono font-medium text-slate-900">{it.sku}</td>
                              <td className="py-2 px-3 text-slate-700">{it.product_name}</td>
                              <td className="py-2 px-3 text-center font-semibold text-slate-800">
                                {it.requested_quantity}
                              </td>
                              <td className="py-2 px-3 text-right font-mono text-slate-800">
                                {formatCurrency(it.line_total)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Chronological Audit Timeline */}
                  <div>
                    <h4 className="text-xs font-semibold text-slate-800 mb-3 flex items-center gap-1.5">
                      <Clock className="w-3.5 h-3.5 text-slate-400" />
                      Chronological Audit History
                    </h4>

                    {trackingData.audit_history.length === 0 ? (
                      <p className="text-xs text-slate-400 italic">No audit records found.</p>
                    ) : (
                      <div className="relative pl-6 space-y-4 before:absolute before:left-2.5 before:top-2 before:bottom-2 before:w-0.5 before:bg-slate-200">
                        {trackingData.audit_history.map((event) => {
                          let icon = <Info className="w-3 h-3 text-slate-600" />;
                          let badgeBg = 'bg-slate-100 text-slate-700';

                          if (event.event_type.includes('CREATED')) {
                            icon = <Plus className="w-3 h-3 text-slate-600" />;
                            badgeBg = 'bg-slate-100 text-slate-700';
                          } else if (event.event_type.includes('SUBMITTED')) {
                            icon = <Send className="w-3 h-3 text-amber-600" />;
                            badgeBg = 'bg-amber-50 text-amber-700';
                          } else if (event.event_type.includes('APPROVED')) {
                            icon = <Check className="w-3 h-3 text-sky-600" />;
                            badgeBg = 'bg-sky-50 text-sky-700';
                          } else if (event.event_type.includes('DISPATCHED')) {
                            icon = <Truck className="w-3 h-3 text-emerald-600" />;
                            badgeBg = 'bg-emerald-50 text-emerald-700';
                          } else if (event.event_type.includes('REJECTED')) {
                            icon = <X className="w-3 h-3 text-rose-600" />;
                            badgeBg = 'bg-rose-50 text-rose-700';
                          } else if (event.event_type.includes('CANCELLED')) {
                            icon = <Ban className="w-3 h-3 text-zinc-600" />;
                            badgeBg = 'bg-zinc-100 text-zinc-700';
                          }

                          return (
                            <div key={event.audit_id} className="relative group">
                              {/* Dot Icon */}
                              <div className="absolute -left-6 top-1 w-5 h-5 rounded-full bg-white border border-black/[0.1] shadow-xs flex items-center justify-center">
                                {icon}
                              </div>

                              <div className="p-3 bg-white rounded-xl border border-black/[0.06] shadow-2xs space-y-1.5">
                                <div className="flex items-center justify-between">
                                  <span
                                    className={`px-2 py-0.5 rounded-md text-[10px] font-semibold uppercase tracking-wider ${badgeBg}`}
                                  >
                                    {event.event_type.replace('RETURN_', '')}
                                  </span>
                                  <span className="text-[10px] text-slate-400 font-mono">
                                    {formatDateTime(event.timestamp)}
                                  </span>
                                </div>

                                <div className="text-xs text-slate-700">
                                  Actor:{' '}
                                  <strong className="text-slate-900">{event.username}</strong>{' '}
                                  <span className="text-[11px] text-slate-400 font-mono">({event.user_id})</span>
                                </div>

                                {event.reason && (
                                  <div className="text-xs text-slate-600 bg-slate-50 p-2 rounded-lg border border-black/[0.04]">
                                    <strong className="text-slate-700">Reason:</strong> {event.reason}
                                  </div>
                                )}

                                {event.notes && (
                                  <div className="text-xs text-slate-500 italic">Notes: {event.notes}</div>
                                )}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                </>
              )}
            </div>
          </div>
        </div>,
        document.body
      )}
    </div>
  );
};

