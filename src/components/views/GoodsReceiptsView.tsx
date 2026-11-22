import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { Modal } from '../modals/Modal';
import { api } from '../../services/api';
import {
  GoodsReceipt,
  PurchaseOrder,
  PurchaseOrderItem,
  CreateGoodsReceiptItemPayload
} from '../../types/inventory';
import { canViewGoodsReceipts, canCreateGoodsReceipt } from '../../utils/permissions';
import {
  PackageCheck,
  Plus,
  Search,
  Filter,
  CheckCircle2,
  AlertCircle,
  Eye,
  Warehouse,
  Building2,
  Clock,
  ArrowDownToLine,
  FileText,
  Package,
  Calendar,
  X,
  RefreshCw,
  ShieldAlert,
  Loader2,
  Layers,
  Sparkles
} from 'lucide-react';

export const GoodsReceiptsView: React.FC = () => {
  const { currentUser, showToast, locations, refreshData, activePOForReceipt, setActivePOForReceipt } = useInventory();

  // State: Receipts list and loading
  const [receipts, setReceipts] = useState<GoodsReceipt[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [warehouseFilter, setWarehouseFilter] = useState<string>('all');
  const [startDate, setStartDate] = useState<string>('');
  const [endDate, setEndDate] = useState<string>('');

  // State: Eligible Purchase Orders for Inward Receipt
  const [eligiblePOs, setEligiblePOs] = useState<PurchaseOrder[]>([]);
  const [isLoadingEligible, setIsLoadingEligible] = useState<boolean>(false);

  // State: Detail Modal
  const [selectedReceipt, setSelectedReceipt] = useState<GoodsReceipt | null>(null);
  const [isDetailModalOpen, setIsDetailModalOpen] = useState<boolean>(false);

  // State: Inward Receipt Modal
  const [isInwardModalOpen, setIsInwardModalOpen] = useState<boolean>(false);
  const [selectedPOId, setSelectedPOId] = useState<string>('');
  const [selectedPO, setSelectedPO] = useState<PurchaseOrder | null>(null);
  const [receiptItems, setReceiptItems] = useState<{ [sku: string]: number }>({});
  const [receiptNotes, setReceiptNotes] = useState<string>('');
  const [isSubmittingInward, setIsSubmittingInward] = useState<boolean>(false);
  const [inwardError, setInwardError] = useState<string | null>(null);

  // Permissions
  const viewPermission = canViewGoodsReceipts(currentUser);
  const createPermission = canCreateGoodsReceipt(currentUser);

  // Filter warehouse locations only (e.g. WH01)
  const warehouseLocations = useMemo(() => {
    return locations.filter((loc) => loc.type?.toLowerCase() === 'warehouse' || loc.id?.startsWith('WH'));
  }, [locations]);

  // Load goods receipts
  const loadReceipts = useCallback(async () => {
    if (!viewPermission.allowed) {
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    try {
      const res = await api.getGoodsReceipts({
        warehouse_id: warehouseFilter !== 'all' ? warehouseFilter : undefined,
        search: searchQuery.trim() || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined
      });
      if (res.success) {
        setReceipts(res.goods_receipts || []);
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to load goods receipts');
    } finally {
      setIsLoading(false);
    }
  }, [viewPermission.allowed, warehouseFilter, searchQuery, startDate, endDate, showToast]);

  // Load eligible purchase orders
  const loadEligiblePOs = useCallback(async () => {
    if (!createPermission.allowed) return;
    setIsLoadingEligible(true);
    try {
      const whScope = currentUser?.role === 'Warehouse Manager' ? currentUser.facility_id : undefined;
      const res = await api.getEligiblePurchaseOrders(whScope);
      if (res.success) {
        setEligiblePOs(res.purchase_orders || []);
      }
    } catch (err: any) {
      console.error('Failed to load eligible purchase orders:', err);
    } finally {
      setIsLoadingEligible(false);
    }
  }, [createPermission.allowed, currentUser]);

  useEffect(() => {
    loadReceipts();
  }, [loadReceipts]);

  useEffect(() => {
    if (createPermission.allowed) {
      loadEligiblePOs();
    }
  }, [createPermission.allowed, loadEligiblePOs]);

  // Handle PO selection in inward modal
  const handleSelectPO = (poId: string) => {
    setSelectedPOId(poId);
    setInwardError(null);
    const po = eligiblePOs.find((p) => p.purchase_order_id === poId);
    if (po) {
      setSelectedPO(po);
      // Prepopulate items with 0 or outstanding quantity
      const initialItems: { [sku: string]: number } = {};
      po.items.forEach((it) => {
        const ordered = it.quantity || 0;
        const prev = it.received_quantity || 0;
        const outstanding = Math.max(0, ordered - prev);
        initialItems[it.sku] = outstanding; // Default to full outstanding for convenience
      });
      setReceiptItems(initialItems);
    } else {
      setSelectedPO(null);
      setReceiptItems({});
    }
  };

  // E5.3 Integration: Auto-select and open inward receipt modal when navigated from Purchase Orders
  useEffect(() => {
    if (activePOForReceipt && !isLoadingEligible) {
      const targetPO = eligiblePOs.find((p) => p.purchase_order_id === activePOForReceipt);
      if (targetPO) {
        handleSelectPO(activePOForReceipt);
        setIsInwardModalOpen(true);
      } else if (eligiblePOs.length > 0) {
        showToast(`Purchase order ${activePOForReceipt} is not in Approved or Partially Received status for receiving goods.`);
      }
      setActivePOForReceipt(null);
    }
  }, [activePOForReceipt, eligiblePOs, isLoadingEligible, setActivePOForReceipt, showToast]);

  // Set all items to full outstanding quantity
  const handleReceiveAllOutstanding = () => {
    if (!selectedPO) return;
    const allItems: { [sku: string]: number } = {};
    selectedPO.items.forEach((it) => {
      const ordered = it.quantity || 0;
      const prev = it.received_quantity || 0;
      allItems[it.sku] = Math.max(0, ordered - prev);
    });
    setReceiptItems(allItems);
  };

  // Set all items to 0
  const handleClearAllQuantities = () => {
    if (!selectedPO) return;
    const cleared: { [sku: string]: number } = {};
    selectedPO.items.forEach((it) => {
      cleared[it.sku] = 0;
    });
    setReceiptItems(cleared);
  };

  // Handle quantity change for a specific item
  const handleItemQtyChange = (sku: string, valStr: string) => {
    setInwardError(null);
    const val = parseInt(valStr, 10);
    setReceiptItems((prev) => ({
      ...prev,
      [sku]: isNaN(val) ? 0 : val
    }));
  };

  // Submit Goods Receipt
  const handleSubmitInwardReceipt = async () => {
    if (!selectedPO) {
      setInwardError('Please select an eligible Purchase Order.');
      return;
    }

    const payloadItems: CreateGoodsReceiptItemPayload[] = [];
    let totalUnits = 0;

    for (const it of selectedPO.items) {
      const inputQty = receiptItems[it.sku] || 0;
      const ordered = it.quantity || 0;
      const prev = it.received_quantity || 0;
      const outstanding = Math.max(0, ordered - prev);

      if (inputQty < 0) {
        setInwardError(`Received quantity for SKU ${it.sku} cannot be negative.`);
        return;
      }
      if (inputQty > outstanding) {
        setInwardError(`Received quantity for SKU ${it.sku} (${inputQty}) exceeds outstanding quantity (${outstanding}).`);
        return;
      }

      if (inputQty > 0) {
        payloadItems.push({
          sku: it.sku,
          received_quantity: inputQty
        });
        totalUnits += inputQty;
      }
    }

    if (totalUnits <= 0) {
      setInwardError('Please specify at least one item with received quantity greater than zero.');
      return;
    }

    setIsSubmittingInward(true);
    setInwardError(null);

    try {
      const res = await api.createGoodsReceipt({
        purchase_order_id: selectedPO.purchase_order_id,
        warehouse_id: selectedPO.destination_location_id,
        received_items: payloadItems,
        notes: receiptNotes.trim() || undefined
      });

      if (res.success) {
        showToast(`Goods Receipt ${res.goods_receipt.goods_receipt_id} recorded! Warehouse stock updated.`);
        setIsInwardModalOpen(false);
        setSelectedPOId('');
        setSelectedPO(null);
        setReceiptItems({});
        setReceiptNotes('');
        // Refresh receipts, eligible POs and global inventory
        await loadReceipts();
        await loadEligiblePOs();
        await refreshData();
      }
    } catch (err: any) {
      setInwardError(err.message || 'Failed to process goods receipt.');
    } finally {
      setIsSubmittingInward(false);
    }
  };

  // KPI Calculations
  const metrics = useMemo(() => {
    const totalReceipts = receipts.length;
    const totalUnitsReceived = receipts.reduce((sum, r) => sum + (r.total_received_quantity || 0), 0);
    const eligibleCount = eligiblePOs.length;
    return {
      totalReceipts,
      totalUnitsReceived,
      eligibleCount
    };
  }, [receipts, eligiblePOs]);

  // Render Access Denied state if unauthorized
  if (!viewPermission.allowed) {
    return (
      <div className="flex flex-col items-center justify-center p-12 bg-white rounded-2xl border border-black/[0.08] shadow-sm max-w-xl mx-auto my-12 text-center">
        <ShieldAlert className="w-16 h-16 text-rose-500 mb-4" />
        <h2 className="text-xl font-bold text-slate-900 mb-2">Access Restricted</h2>
        <p className="text-sm text-slate-600 mb-6">{viewPermission.reason}</p>
        <div className="p-3 bg-amber-50 rounded-xl border border-amber-200 text-xs text-amber-800 text-left">
          <strong>Security Note:</strong> Goods Receipt & Inward Stock management is restricted to authorized Administrators and Warehouse Managers under strict facility scoping.
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* View Header with macOS styling */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-black/[0.06]">
        <div>
          <div className="flex items-center gap-2">
            <span className="p-2 rounded-xl bg-indigo-50 border border-indigo-100/80 text-indigo-600">
              <PackageCheck className="w-5 h-5" />
            </span>
            <div>
              <h1 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
                Goods Receipts & Inward Stock
                <span className="text-[11px] font-normal px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                  E5.3 Active
                </span>
              </h1>
              <p className="text-xs text-slate-500">
                Receive ordered stock into central warehouses, increment physical inventory, and record immutable ledger transactions.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => {
              loadReceipts();
              if (createPermission.allowed) loadEligiblePOs();
            }}
            disabled={isLoading}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium text-slate-600 bg-white border border-slate-200/80 hover:bg-slate-50 shadow-sm transition-all disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
            Refresh
          </button>

          {createPermission.allowed && (
            <button
              onClick={() => {
                setIsInwardModalOpen(true);
                loadEligiblePOs();
              }}
              className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white bg-indigo-600 hover:bg-indigo-700 shadow-sm transition-all"
            >
              <ArrowDownToLine className="w-4 h-4" />
              Receive Goods (Inward)
            </button>
          )}
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {/* Total Receipts */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">Total Goods Receipts</span>
            <PackageCheck className="w-4 h-4 text-indigo-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-slate-900">{metrics.totalReceipts}</span>
            <span className="text-xs text-slate-500">manifests processed</span>
          </div>
        </div>

        {/* Total Inward Units */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">Total Units Inwarded</span>
            <Layers className="w-4 h-4 text-emerald-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-emerald-700">{metrics.totalUnitsReceived.toLocaleString()}</span>
            <span className="text-xs text-slate-500">units added to warehouse stock</span>
          </div>
        </div>

        {/* Eligible POs Awaiting Inward */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">Eligible Orders Awaiting Inward</span>
            <Clock className="w-4 h-4 text-amber-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-amber-700">{metrics.eligibleCount}</span>
            <span className="text-xs text-slate-500">Approved / Partial POs</span>
          </div>
        </div>
      </div>

      {/* Filter Toolbar */}
      <div className="p-3 bg-white rounded-2xl border border-black/[0.06] shadow-sm flex flex-col md:flex-row items-center justify-between gap-3">
        {/* Search */}
        <div className="relative w-full md:w-80">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Search Receipt ID, PO ID, or Supplier..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3 py-1.5 text-xs rounded-xl bg-slate-50 border border-slate-200/80 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
          />
        </div>

        {/* Warehouse Filter */}
        <div className="flex flex-wrap items-center gap-2 w-full md:w-auto">
          {currentUser?.role === 'Admin' && (
            <div className="flex items-center gap-1.5">
              <Warehouse className="w-3.5 h-3.5 text-slate-400" />
              <select
                value={warehouseFilter}
                onChange={(e) => setWarehouseFilter(e.target.value)}
                className="text-xs bg-slate-50 border border-slate-200/80 rounded-xl px-2.5 py-1.5 text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
              >
                <option value="all">All Warehouses</option>
                {warehouseLocations.map((wh) => (
                  <option key={wh.id} value={wh.id}>
                    {wh.name} ({wh.id})
                  </option>
                ))}
              </select>
            </div>
          )}

          {/* Date range inputs */}
          <div className="flex items-center gap-1.5">
            <Calendar className="w-3.5 h-3.5 text-slate-400" />
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              title="Start Date"
              className="text-xs bg-slate-50 border border-slate-200/80 rounded-xl px-2 py-1 text-slate-700 focus:outline-none"
            />
            <span className="text-xs text-slate-400">to</span>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              title="End Date"
              className="text-xs bg-slate-50 border border-slate-200/80 rounded-xl px-2 py-1 text-slate-700 focus:outline-none"
            />
            {(startDate || endDate) && (
              <button
                onClick={() => {
                  setStartDate('');
                  setEndDate('');
                }}
                className="text-xs text-slate-400 hover:text-slate-600 px-1"
                title="Clear dates"
              >
                <X className="w-3 h-3" />
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Receipts Table */}
      <div className="bg-white rounded-2xl border border-black/[0.06] shadow-sm overflow-hidden">
        {isLoading ? (
          <div className="p-12 flex flex-col items-center justify-center text-slate-400">
            <Loader2 className="w-8 h-8 animate-spin text-indigo-500 mb-2" />
            <p className="text-xs">Loading goods receipt manifests...</p>
          </div>
        ) : receipts.length === 0 ? (
          <div className="p-12 text-center">
            <PackageCheck className="w-12 h-12 text-slate-300 mx-auto mb-3" />
            <p className="text-sm font-semibold text-slate-800">No goods receipts found</p>
            <p className="text-xs text-slate-500 max-w-sm mx-auto mt-1">
              {searchQuery || warehouseFilter !== 'all' || startDate || endDate
                ? 'No goods receipts match the applied filter criteria.'
                : 'No inward deliveries have been received yet. Click "Receive Goods" to inward stock from an approved Purchase Order.'}
            </p>
            {createPermission.allowed && (
              <button
                onClick={() => {
                  setIsInwardModalOpen(true);
                  loadEligiblePOs();
                }}
                className="mt-4 inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-indigo-600 rounded-xl hover:bg-indigo-700 transition-all shadow-sm"
              >
                <ArrowDownToLine className="w-3.5 h-3.5" />
                Inward First Batch
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-black/[0.04] text-slate-500 font-medium">
                <tr>
                  <th className="py-3 px-4">Receipt ID</th>
                  <th className="py-3 px-4">Purchase Order</th>
                  <th className="py-3 px-4">Supplier</th>
                  <th className="py-3 px-4">Warehouse</th>
                  <th className="py-3 px-4">Date</th>
                  <th className="py-3 px-4 text-center">Items Count</th>
                  <th className="py-3 px-4 text-right">Units Inwarded</th>
                  <th className="py-3 px-4">Received By</th>
                  <th className="py-3 px-4 text-center">Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-black/[0.03]">
                {receipts.map((rcpt) => (
                  <tr key={rcpt.goods_receipt_id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3 px-4 font-mono font-semibold text-indigo-700">
                      {rcpt.goods_receipt_id}
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-800 font-medium">
                      {rcpt.purchase_order_id}
                    </td>
                    <td className="py-3 px-4 font-medium text-slate-800">
                      {rcpt.supplier_name}
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-1.5 text-slate-700">
                        <Warehouse className="w-3.5 h-3.5 text-slate-400" />
                        <span>{rcpt.warehouse_name}</span>
                        <span className="text-[10px] text-slate-400">({rcpt.warehouse_id})</span>
                      </div>
                    </td>
                    <td className="py-3 px-4 text-slate-500 whitespace-nowrap">
                      {rcpt.receipt_date ? new Date(rcpt.receipt_date).toLocaleDateString() : '—'}
                    </td>
                    <td className="py-3 px-4 text-center font-medium text-slate-700">
                      {rcpt.received_items?.length || 0}
                    </td>
                    <td className="py-3 px-4 text-right font-bold text-emerald-700">
                      +{rcpt.total_received_quantity}
                    </td>
                    <td className="py-3 px-4 text-slate-600">
                      <span className="font-medium text-slate-800">{rcpt.received_by_name}</span>
                      <span className="text-[10px] text-slate-400 block font-mono">({rcpt.received_by})</span>
                    </td>
                    <td className="py-3 px-4 text-center">
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                        <CheckCircle2 className="w-3 h-3" />
                        Completed
                      </span>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => {
                          setSelectedReceipt(rcpt);
                          setIsDetailModalOpen(true);
                        }}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-slate-600 hover:text-indigo-600 hover:bg-indigo-50 transition-all font-medium"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        Details
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* MODAL: Goods Receipt Inspection Detail */}
      {isDetailModalOpen && selectedReceipt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-fade-in">
          <div className="bg-white rounded-2xl border border-black/[0.08] shadow-2xl max-w-3xl w-full max-h-[90vh] flex flex-col overflow-hidden animate-scale-up">
            {/* Modal Header */}
            <div className="p-4 border-b border-black/[0.06] flex items-center justify-between bg-slate-50/80">
              <div className="flex items-center gap-2">
                <span className="p-1.5 rounded-lg bg-indigo-100 text-indigo-700">
                  <PackageCheck className="w-4 h-4" />
                </span>
                <div>
                  <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                    Goods Receipt Manifest
                    <span className="font-mono text-indigo-600">{selectedReceipt.goods_receipt_id}</span>
                  </h3>
                  <p className="text-xs text-slate-500">
                    Linked PO: <span className="font-mono font-medium text-slate-700">{selectedReceipt.purchase_order_id}</span>
                  </p>
                </div>
              </div>
              <button
                onClick={() => setIsDetailModalOpen(false)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-all"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-6 overflow-y-auto space-y-5">
              {/* Receipt Summary Grid */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 p-4 bg-slate-50 rounded-xl border border-slate-200/60 text-xs">
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Supplier</span>
                  <span className="font-semibold text-slate-800">{selectedReceipt.supplier_name}</span>
                  <span className="text-slate-400 block text-[10px] font-mono">({selectedReceipt.supplier_id})</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Destination Warehouse</span>
                  <span className="font-semibold text-slate-800">{selectedReceipt.warehouse_name}</span>
                  <span className="text-slate-400 block text-[10px] font-mono">({selectedReceipt.warehouse_id})</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Receipt Date</span>
                  <span className="font-semibold text-slate-800">
                    {selectedReceipt.receipt_date ? new Date(selectedReceipt.receipt_date).toLocaleString() : '—'}
                  </span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Received By</span>
                  <span className="font-semibold text-slate-800">{selectedReceipt.received_by_name}</span>
                  <span className="text-slate-400 block text-[10px] font-mono">({selectedReceipt.received_by})</span>
                </div>
              </div>

              {/* Status & Invariant Confirmation Banner */}
              <div className="p-3 bg-emerald-50/80 rounded-xl border border-emerald-200/80 flex items-start gap-2.5 text-xs text-emerald-900">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                <div>
                  <strong className="font-semibold">Stock Inward Confirmed:</strong> Physical warehouse inventory (<code>quantity_on_hand</code>) was increased by <strong>{selectedReceipt.total_received_quantity} units</strong> across {selectedReceipt.received_items?.length || 0} product line(s). Immutable audit transactions (type: <code>Goods Receipt</code>) are recorded in the ledger.
                </div>
              </div>

              {selectedReceipt.notes && (
                <div className="p-3 bg-slate-50 rounded-xl border border-slate-200/60 text-xs text-slate-600">
                  <span className="font-semibold text-slate-700 block mb-0.5">Manifest Notes:</span>
                  {selectedReceipt.notes}
                </div>
              )}

              {/* Line Items Table */}
              <div>
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">
                  Received Line Items
                </h4>
                <div className="border border-black/[0.06] rounded-xl overflow-hidden">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 text-slate-500 font-medium border-b border-black/[0.04]">
                      <tr>
                        <th className="py-2.5 px-3">SKU</th>
                        <th className="py-2.5 px-3">Product Name</th>
                        <th className="py-2.5 px-3 text-right">Ordered</th>
                        <th className="py-2.5 px-3 text-right">Previously Received</th>
                        <th className="py-2.5 px-3 text-right font-bold text-emerald-700">Received (This Batch)</th>
                        <th className="py-2.5 px-3 text-right">Unit Price</th>
                        <th className="py-2.5 px-3 text-right">Line Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-black/[0.03]">
                      {selectedReceipt.received_items?.map((it, idx) => (
                        <tr key={idx} className="hover:bg-slate-50/50">
                          <td className="py-2 px-3 font-mono font-medium text-slate-900">{it.sku}</td>
                          <td className="py-2 px-3 text-slate-700">{it.product_name || '—'}</td>
                          <td className="py-2 px-3 text-right text-slate-600">{it.ordered_quantity}</td>
                          <td className="py-2 px-3 text-right text-slate-500">{it.previously_received_quantity}</td>
                          <td className="py-2 px-3 text-right font-bold text-emerald-700">+{it.received_quantity}</td>
                          <td className="py-2 px-3 text-right text-slate-600">₹{it.unit_price?.toFixed(2)}</td>
                          <td className="py-2 px-3 text-right font-semibold text-slate-900">₹{it.line_total?.toFixed(2)}</td>
                        </tr>
                      ))}
                    </tbody>
                    <tfoot className="bg-slate-50 font-bold border-t border-black/[0.06]">
                      <tr>
                        <td colSpan={4} className="py-2 px-3 text-right text-slate-700">
                          Total Received in Manifest:
                        </td>
                        <td className="py-2 px-3 text-right text-emerald-700">
                          +{selectedReceipt.total_received_quantity} units
                        </td>
                        <td colSpan={2}></td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              </div>
            </div>

            {/* Modal Footer */}
            <div className="p-3 border-t border-black/[0.06] bg-slate-50 flex justify-end">
              <button
                onClick={() => setIsDetailModalOpen(false)}
                className="px-4 py-1.5 rounded-xl text-xs font-semibold text-slate-700 bg-white border border-slate-200 hover:bg-slate-100 transition-all"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MODAL: Receive Goods (Inward Stock Workflow) */}
      {isInwardModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-fade-in">
          <div className="bg-white rounded-2xl border border-black/[0.08] shadow-2xl max-w-4xl w-full max-h-[92vh] flex flex-col overflow-hidden animate-scale-up">
            {/* Modal Header */}
            <div className="p-4 border-b border-black/[0.06] flex items-center justify-between bg-slate-50/80">
              <div className="flex items-center gap-2">
                <span className="p-1.5 rounded-lg bg-indigo-600 text-white shadow-sm">
                  <ArrowDownToLine className="w-4 h-4" />
                </span>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Receive Goods (Inward Stock)</h3>
                  <p className="text-xs text-slate-500">
                    Record delivered cargo against an Approved Purchase Order and increment warehouse inventory.
                  </p>
                </div>
              </div>
              <button
                onClick={() => {
                  if (!isSubmittingInward) {
                    setIsInwardModalOpen(false);
                    setSelectedPO(null);
                    setSelectedPOId('');
                    setInwardError(null);
                  }
                }}
                disabled={isSubmittingInward}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-all disabled:opacity-50"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Modal Content */}
            <div className="p-6 overflow-y-auto space-y-5">
              {inwardError && (
                <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-500" />
                  <span>{inwardError}</span>
                </div>
              )}

              {/* Step 1: Select Eligible Purchase Order */}
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  1. Select Eligible Purchase Order (Approved or Partially Received) *
                </label>
                {isLoadingEligible ? (
                  <div className="p-3 bg-slate-50 rounded-xl text-xs text-slate-500 flex items-center gap-2">
                    <Loader2 className="w-4 h-4 animate-spin text-indigo-500" />
                    Fetching eligible purchase orders from database...
                  </div>
                ) : eligiblePOs.length === 0 ? (
                  <div className="p-4 bg-amber-50 rounded-xl border border-amber-200 text-xs text-amber-800">
                    <strong>No eligible purchase orders found.</strong> Only purchase orders with status <code>Approved</code> or <code>Partially Received</code> can be inwarded. Please submit and approve purchase orders in the Purchase Orders tab first.
                  </div>
                ) : (
                  <select
                    value={selectedPOId}
                    onChange={(e) => handleSelectPO(e.target.value)}
                    disabled={isSubmittingInward}
                    className="w-full text-xs bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                  >
                    <option value="">-- Choose an order to receive --</option>
                    {eligiblePOs.map((po) => (
                      <option key={po.purchase_order_id} value={po.purchase_order_id}>
                        {po.purchase_order_id} — {po.supplier_name} → {po.destination_location_name} ({po.status}, {po.items?.length || 0} line items)
                      </option>
                    ))}
                  </select>
                )}
              </div>

              {/* Selected PO Details Card */}
              {selectedPO && (
                <>
                  <div className="p-4 bg-indigo-50/60 rounded-xl border border-indigo-100 text-xs grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div>
                      <span className="text-slate-400 block text-[10px] uppercase font-semibold">PO Number</span>
                      <span className="font-mono font-bold text-indigo-700">{selectedPO.purchase_order_id}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[10px] uppercase font-semibold">Supplier</span>
                      <span className="font-semibold text-slate-800">{selectedPO.supplier_name}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[10px] uppercase font-semibold">Destination Facility</span>
                      <span className="font-semibold text-slate-800">{selectedPO.destination_location_name}</span>
                      <span className="text-slate-400 text-[10px] font-mono"> ({selectedPO.destination_location_id})</span>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[10px] uppercase font-semibold">Current PO Status</span>
                      <span className="inline-block px-2 py-0.5 rounded-full text-[10px] font-semibold bg-indigo-100 text-indigo-800">
                        {selectedPO.status}
                      </span>
                    </div>
                  </div>

                  {/* Stock Inward Physical Confirmation Notice */}
                  <div className="p-3 bg-amber-50 rounded-xl border border-amber-200/80 text-xs text-amber-900 flex items-start gap-2">
                    <Sparkles className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                    <div>
                      <strong>Physical Stock Inward Rule:</strong> Confirming this receipt will directly increase <code>quantity_on_hand</code> for each SKU at warehouse <strong>{selectedPO.destination_location_name} ({selectedPO.destination_location_id})</strong>. Partial receipts are supported. If all ordered items are received, the PO will automatically update to <code>Received</code>.
                    </div>
                  </div>

                  {/* Step 2: Product Line Quantities */}
                  <div>
                    <div className="flex items-center justify-between mb-2">
                      <label className="text-xs font-semibold text-slate-700">
                        2. Verify & Enter Physical Received Quantities
                      </label>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={handleReceiveAllOutstanding}
                          className="text-[11px] font-semibold text-indigo-600 hover:text-indigo-800 underline"
                        >
                          Receive All Outstanding
                        </button>
                        <span className="text-slate-300">|</span>
                        <button
                          type="button"
                          onClick={handleClearAllQuantities}
                          className="text-[11px] font-semibold text-slate-500 hover:text-slate-700 underline"
                        >
                          Clear
                        </button>
                      </div>
                    </div>

                    <div className="border border-black/[0.08] rounded-xl overflow-hidden">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-slate-50 text-slate-500 font-medium border-b border-black/[0.04]">
                          <tr>
                            <th className="py-2.5 px-3">SKU</th>
                            <th className="py-2.5 px-3">Product Name</th>
                            <th className="py-2.5 px-3 text-right">Ordered</th>
                            <th className="py-2.5 px-3 text-right">Prev. Received</th>
                            <th className="py-2.5 px-3 text-right">Outstanding</th>
                            <th className="py-2.5 px-3 text-right w-36">Received (This Batch) *</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-black/[0.04]">
                          {selectedPO.items?.map((it) => {
                            const ordered = it.quantity || 0;
                            const prev = it.received_quantity || 0;
                            const outstanding = Math.max(0, ordered - prev);
                            const currentInput = receiptItems[it.sku] ?? 0;
                            const isFullyReceived = outstanding === 0;

                            return (
                              <tr
                                key={it.sku}
                                className={isFullyReceived ? 'bg-slate-50/60 opacity-60' : 'hover:bg-slate-50/50'}
                              >
                                <td className="py-2.5 px-3 font-mono font-medium text-slate-900">{it.sku}</td>
                                <td className="py-2.5 px-3 text-slate-700">
                                  {it.product_name}
                                  {(it.size || it.colour) && (
                                    <span className="text-[10px] text-slate-400 block">
                                      Size: {it.size || 'N/A'}, Colour: {it.colour || 'N/A'}
                                    </span>
                                  )}
                                </td>
                                <td className="py-2.5 px-3 text-right font-medium text-slate-700">{ordered}</td>
                                <td className="py-2.5 px-3 text-right text-slate-500">{prev}</td>
                                <td className="py-2.5 px-3 text-right font-bold text-slate-900">{outstanding}</td>
                                <td className="py-2.5 px-3 text-right">
                                  {isFullyReceived ? (
                                    <span className="inline-block text-[11px] text-emerald-600 font-medium">
                                      ✓ Fully Received
                                    </span>
                                  ) : (
                                    <input
                                      type="number"
                                      min={0}
                                      max={outstanding}
                                      value={currentInput}
                                      onChange={(e) => handleItemQtyChange(it.sku, e.target.value)}
                                      disabled={isSubmittingInward}
                                      className={`w-28 text-right font-bold px-2 py-1 rounded-lg border text-xs focus:outline-none focus:ring-2 ${currentInput > outstanding
                                        ? 'border-rose-400 bg-rose-50 text-rose-700 focus:ring-rose-200'
                                        : currentInput > 0
                                          ? 'border-indigo-400 bg-indigo-50/40 text-indigo-700 focus:ring-indigo-200'
                                          : 'border-slate-200 bg-white text-slate-700 focus:ring-slate-200'
                                        }`}
                                    />
                                  )}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Step 3: Optional Notes */}
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      3. Manifest / Delivery Notes (Optional)
                    </label>
                    <textarea
                      rows={2}
                      placeholder="e.g. Courier airway bill #, partial batch 1 of 2, goods inspected and undamaged..."
                      value={receiptNotes}
                      onChange={(e) => setReceiptNotes(e.target.value)}
                      disabled={isSubmittingInward}
                      className="w-full text-xs p-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                    />
                  </div>
                </>
              )}
            </div>

            {/* Modal Footer */}
            <div className="p-4 border-t border-black/[0.06] bg-slate-50 flex items-center justify-between">
              <div className="text-xs text-slate-500">
                {selectedPO && (
                  <span>
                    Total Units to Inward:{' '}
                    <strong className="text-emerald-700">
                      {Object.values(receiptItems).reduce((sum, v) => sum + (v > 0 ? v : 0), 0)} units
                    </strong>
                  </span>
                )}
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setIsInwardModalOpen(false)}
                  disabled={isSubmittingInward}
                  className="px-4 py-1.5 rounded-xl text-xs font-semibold text-slate-700 bg-white border border-slate-200 hover:bg-slate-100 transition-all disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleSubmitInwardReceipt}
                  disabled={isSubmittingInward || !selectedPO}
                  className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white bg-indigo-600 hover:bg-indigo-700 transition-all shadow-sm disabled:opacity-50"
                >
                  {isSubmittingInward ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      Inwarding Stock...
                    </>
                  ) : (
                    <>
                      <PackageCheck className="w-4 h-4" />
                      Confirm & Inward Stock
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

