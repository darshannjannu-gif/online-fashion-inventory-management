import React, { useState, useMemo, useEffect, useCallback } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { api } from '../../services/api';
import { ExcessStockResponse, ExcessStockItem } from '../../types/inventory';
import {
  RefreshCw,
  Search,
  Filter,
  Download,
  Database,
  Layers,
  AlertTriangle,
  SlidersHorizontal,
  Package,
  Boxes,
  ShieldCheck,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  TrendingUp,
  ArrowUpRight,
  Info,
  Sparkles,
  Trash2
} from 'lucide-react';
import { AdjustStockModal } from '../modals/AdjustStockModal';
import { ConsistencyAuditModal } from '../modals/ConsistencyAuditModal';
import { canAdjustStock, canRunAudit, canDeleteInventoryRecord } from '../../utils/permissions';

export const InventoryView: React.FC = () => {
  const {
    locations,
    matrixData,
    detailedInventory,
    isLoading,
    refreshData,
    showToast,
    currentUser,
    deleteInventoryRecord
  } = useInventory();

  const [activeTab, setActiveTab] = useState<'detailed' | 'matrix' | 'excess'>('detailed');
  const [search, setSearch] = useState('');
  const [selectedLocationFilter, setSelectedLocationFilter] = useState<string>('all');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [currentPage, setCurrentPage] = useState<number>(1);
  const pageSize = 35;

  // E6 - Excess Stock State
  const [excessData, setExcessData] = useState<ExcessStockResponse | null>(null);
  const [isExcessLoading, setIsExcessLoading] = useState<boolean>(false);
  const [excessPage, setExcessPage] = useState<number>(1);
  const [excessSortBy, setExcessSortBy] = useState<string>('excess_quantity');
  const [excessSortOrder, setExcessSortOrder] = useState<string>('desc');
  const excessPageSize = 35;

  // Selected item for modal
  const [adjustModalOpen, setAdjustModalOpen] = useState<boolean>(false);
  const [auditModalOpen, setAuditModalOpen] = useState<boolean>(false);
  const [modalTargetSku, setModalTargetSku] = useState<string>('');
  const [modalTargetLoc, setModalTargetLoc] = useState<string>('WH01');

  // E6 - Excess Stock Fetcher
  const loadExcessStock = useCallback(async () => {
    setIsExcessLoading(true);
    try {
      const res = await api.getExcessStock({
        location_id: selectedLocationFilter,
        category: categoryFilter,
        search: search,
        sort_by: excessSortBy,
        sort_order: excessSortOrder,
        limit: 1000
      });
      setExcessData(res);
      setExcessPage(1);
    } catch (err: any) {
      console.error('Failed to load excess stock:', err);
      showToast(err.message || 'Failed to load excess stock');
    } finally {
      setIsExcessLoading(false);
    }
  }, [selectedLocationFilter, categoryFilter, search, excessSortBy, excessSortOrder, showToast]);

  useEffect(() => {
    if (activeTab === 'excess') {
      loadExcessStock();
    }
  }, [activeTab, loadExcessStock]);

  const openAdjustmentModal = (sku: string, locationId: string) => {
    setModalTargetSku(sku);
    setModalTargetLoc(locationId);
    setAdjustModalOpen(true);
  };

  // Derive unique categories dynamically
  const categories = useMemo(() => {
    const set = new Set<string>();
    detailedInventory.forEach((i) => {
      if (i.category) set.add(i.category);
    });
    return Array.from(set).sort();
  }, [detailedInventory]);

  // Filtered detailed inventory
  const filteredInventory = useMemo(() => {
    return detailedInventory.filter((item) => {
      const q = search.toLowerCase().trim();
      const matchesSearch =
        !q ||
        (item.sku && item.sku.toLowerCase().includes(q)) ||
        (item.productName && item.productName.toLowerCase().includes(q)) ||
        (item.brand && item.brand.toLowerCase().includes(q)) ||
        (item.category && item.category.toLowerCase().includes(q));

      const matchesLocation =
        selectedLocationFilter === 'all' || item.locationId === selectedLocationFilter;

      const matchesCategory =
        categoryFilter === 'all' || item.category === categoryFilter;

      const qoh = item.quantityOnHand ?? item.quantity;
      const reorder = item.reorderLevel ?? 12;

      let matchesStatus = true;
      if (statusFilter === 'out') {
        matchesStatus = qoh === 0;
      } else if (statusFilter === 'low') {
        matchesStatus = qoh > 0 && qoh <= reorder;
      } else if (statusFilter === 'normal') {
        matchesStatus = qoh > reorder;
      } else if (statusFilter === 'excess') {
        const threshold = Math.ceil((item.reorderLevel ?? 10) * 2.5);
        matchesStatus = qoh > threshold;
      }

      return matchesSearch && matchesLocation && matchesCategory && matchesStatus;
    });
  }, [detailedInventory, search, selectedLocationFilter, categoryFilter, statusFilter]);

  // Paginated detailed inventory
  const totalPages = Math.max(1, Math.ceil(filteredInventory.length / pageSize));
  const paginatedInventory = useMemo(() => {
    const start = (currentPage - 1) * pageSize;
    return filteredInventory.slice(start, start + pageSize);
  }, [filteredInventory, currentPage, pageSize]);

  // Excess items pagination & views
  const excessItems = excessData?.items || [];
  const excessTotalPages = Math.max(1, Math.ceil(excessItems.length / excessPageSize));
  const paginatedExcessItems = useMemo(() => {
    const start = (excessPage - 1) * excessPageSize;
    return excessItems.slice(start, start + excessPageSize);
  }, [excessItems, excessPage, excessPageSize]);

  // Filtered matrix
  const filteredMatrix = useMemo(() => {
    return matrixData.filter((item) => {
      const q = search.toLowerCase().trim();
      const matchesSearch =
        !q ||
        item.sku.toLowerCase().includes(q) ||
        item.product_name.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q) ||
        (item.brand && item.brand.toLowerCase().includes(q));

      const matchesCategory = categoryFilter === 'all' || item.category === categoryFilter;
      return matchesSearch && matchesCategory;
    });
  }, [matrixData, search, categoryFilter]);

  const displayedLocations = useMemo(() => {
    return selectedLocationFilter === 'all'
      ? locations
      : locations.filter((l) => l.id === selectedLocationFilter);
  }, [locations, selectedLocationFilter]);

  // Calculated totals for metrics ribbon
  const totalQOH = useMemo(() => {
    return filteredInventory.reduce((acc, i) => acc + (i.quantityOnHand ?? i.quantity ?? 0), 0);
  }, [filteredInventory]);

  const totalReserved = useMemo(() => {
    return filteredInventory.reduce((acc, i) => acc + (i.reservedQuantity ?? i.reserved ?? 0), 0);
  }, [filteredInventory]);

  const totalAvailable = totalQOH - totalReserved;

  const handleExportExcessCSV = () => {
    if (!excessData || excessData.items.length === 0) {
      showToast('No excess stock records to export.');
      return;
    }
    let csv =
      'SKU,Product Name,Category,Brand,Size,Colour,Price (INR),Location ID,Location Name,On Hand,Reserved,Available,Reorder Level,Excess Threshold (2.5x),Excess Qty,Transferable Excess,Excess Valuation (INR),Transferable Valuation (INR)\n';

    excessData.items.forEach((item) => {
      csv += `"${item.sku}","${item.product_name || ''}","${item.category || ''}","${
        item.brand || ''
      }","${item.size || ''}","${item.colour || ''}",${item.price_inr || 0},"${item.location_id}","${
        item.location_name || ''
      }",${item.quantity_on_hand},${item.reserved_quantity},${item.available_quantity},${item.reorder_level},${
        item.excess_threshold
      },${item.excess_quantity},${item.transferable_excess},${item.excess_value_inr},${item.transferable_value_inr}\n`;
    });

    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.setAttribute('href', url);
    link.setAttribute('download', `excess_stock_optimization_${new Date().toISOString().split('T')[0]}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    showToast(`Downloaded excess stock report (${excessData.items.length} records).`);
  };

  const handleExportCSV = () => {
    if (activeTab === 'excess') {
      handleExportExcessCSV();
      return;
    }

    let csv =
      'SKU,Product Name,Category,Brand,Size,Colour,Price (INR),Location ID,Location Name,On Hand,Reserved,Available,Reorder Level,Status\n';

    filteredInventory.forEach((item) => {
      const qoh = item.quantityOnHand ?? item.quantity ?? 0;
      const res = item.reservedQuantity ?? item.reserved ?? 0;
      const avail = item.availableQuantity ?? qoh - res;
      const reorder = item.reorderLevel ?? 12;
      const status = qoh === 0 ? 'OUT_OF_STOCK' : qoh <= reorder ? 'LOW_STOCK' : 'NORMAL';

      csv += `"${item.sku}","${item.productName || ''}","${item.category || ''}","${
        item.brand || ''
      }","${item.size || ''}","${item.colour || ''}",${item.priceInr || 0},"${item.locationId}","${
        item.locationName || ''
      }",${qoh},${res},${avail},${reorder},"${status}"\n`;
    });

    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.setAttribute('href', url);
    link.setAttribute('download', `fashion_inventory_engine_${new Date().toISOString().split('T')[0]}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    showToast(`Downloaded inventory report (${filteredInventory.length} records).`);
  };

  return (
    <div className="space-y-5 animate-mac-fade text-left">
      {/* Modal instances */}
      <AdjustStockModal
        isOpen={adjustModalOpen}
        onClose={() => setAdjustModalOpen(false)}
        defaultSku={modalTargetSku}
        defaultLocationId={modalTargetLoc}
      />

      <ConsistencyAuditModal
        isOpen={auditModalOpen}
        onClose={() => setAuditModalOpen(false)}
      />

      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900 flex items-center gap-2">
            <span>E1 • Inventory Management Engine</span>
            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
              Live MongoDB Atlas
            </span>
            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 flex items-center gap-1">
              <ShieldCheck className="w-3 h-3 text-emerald-600" />
              <span>Invariants Clean</span>
            </span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Real-time stock management with on-hand, reserved, and available quantity balances across retail stores and Central Warehouse.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {/* Tri-Tab Switcher (E1 / Matrix / E6 Excess Stock) */}
          <div className="flex items-center p-1 bg-slate-100 rounded-xl">
            <button
              onClick={() => setActiveTab('detailed')}
              className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-all cursor-pointer ${
                activeTab === 'detailed'
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              Facility Allocations
            </button>
            <button
              onClick={() => setActiveTab('matrix')}
              className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-all cursor-pointer ${
                activeTab === 'matrix'
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              Stock Matrix
            </button>
            <button
              onClick={() => setActiveTab('excess')}
              className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-all cursor-pointer flex items-center gap-1.5 ${
                activeTab === 'excess'
                  ? 'bg-purple-600 text-white shadow-xs'
                  : 'text-purple-600 hover:text-purple-900 hover:bg-purple-50/50'
              }`}
            >
              <Layers className="w-3.5 h-3.5" />
              <span>Excess Stock (S0)</span>
            </button>
          </div>

          {(() => {
            const auditPerm = canRunAudit(currentUser);
            return (
              <button
                onClick={() => {
                  if (auditPerm.allowed) {
                    setAuditModalOpen(true);
                  } else {
                    showToast(auditPerm.reason || 'Permission denied.');
                  }
                }}
                disabled={!auditPerm.allowed}
                className={`px-3.5 py-1.5 text-xs font-semibold rounded-xl border shadow-xs transition-colors flex items-center gap-1.5 ${
                  auditPerm.allowed
                    ? 'bg-amber-50 hover:bg-amber-100/80 border-amber-200/80 text-amber-900 cursor-pointer'
                    : 'bg-slate-100 border-slate-200 text-slate-400 cursor-not-allowed opacity-60'
                }`}
                title={auditPerm.allowed ? 'E3 Stock Consistency Audit & Reconciliation Engine' : auditPerm.reason}
              >
                <ShieldCheck className={`w-3.5 h-3.5 ${auditPerm.allowed ? 'text-amber-700' : 'text-slate-400'}`} />
                <span>Consistency Engine</span>
              </button>
            );
          })()}

          <button
            onClick={handleExportCSV}
            className="px-3.5 py-1.5 text-xs font-semibold rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 shadow-xs transition-colors flex items-center gap-1.5 cursor-pointer"
          >
            <Download className="w-3.5 h-3.5 text-slate-500" />
            <span>Export CSV</span>
          </button>

          <button
            onClick={() => {
              refreshData();
              showToast('Refreshed inventory dataset from Atlas');
            }}
            className="px-3.5 py-1.5 bg-slate-900 hover:bg-black text-white text-xs font-semibold rounded-xl shadow-xs transition-colors flex items-center gap-1.5 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Stock Summary Metrics Cards */}
      {activeTab === 'excess' ? (
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-5 gap-3">
          <div className="p-3.5 rounded-2xl bg-white border border-purple-200/80 shadow-mac-sm">
            <div className="text-[10px] text-purple-700 uppercase font-semibold flex items-center gap-1">
              <Layers className="w-3 h-3 text-purple-600" />
              <span>Excess Batches</span>
            </div>
            <div className="text-lg font-bold font-mono text-purple-900 mt-1">
              {isExcessLoading ? '...' : (excessData?.count ?? 0).toLocaleString()} <span className="text-xs font-normal text-purple-600">items</span>
            </div>
          </div>

          <div className="p-3.5 rounded-2xl bg-white border border-purple-200/80 shadow-mac-sm">
            <div className="text-[10px] text-purple-700 uppercase font-semibold flex items-center gap-1">
              <TrendingUp className="w-3 h-3 text-purple-600" />
              <span>Excess Units</span>
            </div>
            <div className="text-lg font-bold font-mono text-purple-900 mt-1">
              {isExcessLoading ? '...' : (excessData?.total_excess_units ?? 0).toLocaleString()} <span className="text-xs font-normal text-purple-600">units</span>
            </div>
          </div>

          <div className="p-3.5 rounded-2xl bg-white border border-emerald-200/80 shadow-mac-sm">
            <div className="text-[10px] text-emerald-700 uppercase font-semibold flex items-center gap-1">
              <CheckCircle2 className="w-3 h-3 text-emerald-600" />
              <span>Transferable Excess</span>
            </div>
            <div className="text-lg font-bold font-mono text-emerald-700 mt-1">
              {isExcessLoading ? '...' : (excessData?.total_transferable_units ?? 0).toLocaleString()} <span className="text-xs font-normal text-emerald-600">avail</span>
            </div>
          </div>

          <div className="p-3.5 rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm">
            <div className="text-[10px] text-slate-500 uppercase font-semibold">Excess Valuation</div>
            <div className="text-lg font-bold font-mono text-slate-900 mt-1">
              ₹{isExcessLoading ? '...' : (excessData?.total_excess_valuation_inr ?? 0).toLocaleString()}
            </div>
          </div>

          <div className="p-3.5 rounded-2xl bg-purple-50/60 border border-purple-200/80 shadow-mac-sm col-span-2 sm:col-span-4 lg:col-span-1 flex flex-col justify-between">
            <div className="text-[10px] text-purple-800 uppercase font-bold flex items-center gap-1">
              <Sparkles className="w-3 h-3 text-purple-600" />
              <span>S0 Model Formula</span>
            </div>
            <div className="text-[11px] font-mono text-purple-900 mt-1 font-semibold">
              QOH &gt; ⌈2.5 × Reorder⌉
            </div>
            <div className="text-[10px] text-purple-600 mt-0.5">
              Read-Only Derived Invariant
            </div>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="p-3.5 rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm">
            <div className="text-[10px] text-slate-400 uppercase font-semibold">Tracked Allocations</div>
            <div className="text-lg font-bold font-mono text-slate-900 mt-1">
              {filteredInventory.length} <span className="text-xs font-normal text-slate-500">items</span>
            </div>
          </div>

          <div className="p-3.5 rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm">
            <div className="text-[10px] text-slate-400 uppercase font-semibold">Quantity on Hand</div>
            <div className="text-lg font-bold font-mono text-slate-900 mt-1">
              {totalQOH.toLocaleString()} <span className="text-xs font-normal text-slate-500">units</span>
            </div>
          </div>

          <div className="p-3.5 rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm">
            <div className="text-[10px] text-amber-700/80 uppercase font-semibold">Reserved Stock</div>
            <div className="text-lg font-bold font-mono text-amber-700 mt-1">
              {totalReserved.toLocaleString()} <span className="text-xs font-normal text-amber-600">units</span>
            </div>
          </div>

          <div className="p-3.5 rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm">
            <div className="text-[10px] text-emerald-700/80 uppercase font-semibold">Available Stock</div>
            <div className="text-lg font-bold font-mono text-emerald-700 mt-1">
              {totalAvailable.toLocaleString()} <span className="text-xs font-normal text-emerald-600">units</span>
            </div>
          </div>
        </div>
      )}

      {/* Search & Filter Bar */}
      <div className="p-4 rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm flex flex-col md:flex-row items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5 w-full md:w-auto flex-1">
          {/* Search */}
          <div className="relative flex-1 min-w-[200px]">
            <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setCurrentPage(1);
              }}
              placeholder={activeTab === 'excess' ? 'Search excess items by SKU, name, brand...' : 'Search by SKU, product name, brand...'}
              className="w-full pl-8 pr-3 py-1.5 text-xs rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-slate-900/10"
            />
          </div>

          {/* Location Filter */}
          <select
            value={selectedLocationFilter}
            onChange={(e) => {
              setSelectedLocationFilter(e.target.value);
              setCurrentPage(1);
            }}
            className="px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-700 outline-none text-xs font-medium cursor-pointer"
          >
            <option value="all">All Facilities</option>
            {locations.map((loc) => (
              <option key={loc.id} value={loc.id}>
                [{loc.code || loc.id}] {loc.name.split('(')[0]}
              </option>
            ))}
          </select>

          {/* Category Filter */}
          <select
            value={categoryFilter}
            onChange={(e) => {
              setCategoryFilter(e.target.value);
              setCurrentPage(1);
            }}
            className="px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-700 outline-none text-xs font-medium cursor-pointer"
          >
            <option value="all">All Categories</option>
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>

          {/* Status Filter (Detailed View) */}
          {activeTab === 'detailed' && (
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setCurrentPage(1);
              }}
              className="px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-700 outline-none text-xs font-medium cursor-pointer"
            >
              <option value="all">All Stock Statuses</option>
              <option value="normal">In Stock / Normal</option>
              <option value="low">Low Stock (≤ Reorder)</option>
              <option value="out">Out of Stock (= 0)</option>
              <option value="excess">Excess Stock (&gt; 2.5× Reorder)</option>
            </select>
          )}

          {/* Sort selector for Excess Tab */}
          {activeTab === 'excess' && (
            <select
              value={excessSortBy}
              onChange={(e) => {
                setExcessSortBy(e.target.value);
              }}
              className="px-2.5 py-1.5 bg-purple-50 border border-purple-200 rounded-xl text-purple-900 outline-none text-xs font-medium cursor-pointer"
            >
              <option value="excess_quantity">Sort: Excess Quantity (Desc)</option>
              <option value="transferable_excess">Sort: Transferable Units</option>
              <option value="excess_value_inr">Sort: Excess Valuation (₹)</option>
              <option value="quantity_on_hand">Sort: On Hand Stock</option>
              <option value="sku">Sort: SKU Code</option>
            </select>
          )}
        </div>

        <div className="text-xs text-slate-400 self-end md:self-center font-mono">
          {activeTab === 'detailed'
            ? `Showing ${paginatedInventory.length} of ${filteredInventory.length} items`
            : activeTab === 'matrix'
            ? `Showing ${filteredMatrix.length} matrix rows`
            : `Showing ${paginatedExcessItems.length} of ${excessItems.length} excess items`}
        </div>
      </div>

      {/* Main Table: Either Detailed Allocations or Matrix */}
      {activeTab === 'detailed' ? (
        <div className="rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm overflow-hidden">
          {isLoading ? (
            <div className="p-12 space-y-4">
              {[1, 2, 3, 4, 5].map((i) => (
                <div key={i} className="animate-pulse flex gap-4">
                  <div className="h-4 bg-slate-100 rounded w-1/4"></div>
                  <div className="h-4 bg-slate-100 rounded flex-1"></div>
                  <div className="h-4 bg-slate-100 rounded flex-1"></div>
                </div>
              ))}
            </div>
          ) : filteredInventory.length === 0 ? (
            <div className="p-12 text-center text-xs text-slate-400">
              No inventory records match your filters.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50/90 border-b border-slate-200 text-slate-500 font-semibold uppercase tracking-wider text-[10px]">
                  <tr>
                    <th className="py-3 px-4 min-w-[200px]">Product / SKU</th>
                    <th className="py-3 px-3">Facility Location</th>
                    <th className="py-3 px-3 text-right">On-Hand</th>
                    <th className="py-3 px-3 text-right text-amber-700">Reserved</th>
                    <th className="py-3 px-3 text-right text-emerald-700 font-bold">Available</th>
                    <th className="py-3 px-3 text-center">Reorder Point</th>
                    <th className="py-3 px-3 text-center">Status</th>
                    <th className="py-3 px-4 text-right">Adjustment Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {paginatedInventory.map((item) => {
                    const qoh = item.quantityOnHand ?? item.quantity ?? 0;
                    const res = item.reservedQuantity ?? item.reserved ?? 0;
                    const avail = item.availableQuantity ?? qoh - res;
                    const reorder = item.reorderLevel ?? 12;

                    const isOut = qoh === 0;
                    const isLow = qoh > 0 && qoh <= reorder;

                    return (
                      <tr key={item.id} className="hover:bg-slate-50/60 transition-colors">
                        <td className="py-3 px-4">
                          <div className="font-semibold text-slate-900 truncate max-w-[200px]" title={item.productName}>
                            {item.productName || 'Garment Item'}
                          </div>
                          <div className="text-[11px] font-mono text-slate-400 mt-0.5">
                            {item.sku} • {item.size} • {item.colour}
                          </div>
                        </td>

                        <td className="py-3 px-3">
                          <div className="font-medium text-slate-800">
                            {item.locationName ? item.locationName.split('(')[0] : item.locationId}
                          </div>
                          <div className="text-[10px] font-mono text-slate-400">
                            [{item.locationId}] {item.city}
                          </div>
                        </td>

                        <td className="py-3 px-3 text-right font-mono font-bold text-slate-900">
                          {qoh}
                        </td>

                        <td className="py-3 px-3 text-right font-mono font-semibold text-amber-700">
                          {res}
                        </td>

                        <td className="py-3 px-3 text-right font-mono font-bold text-emerald-700 bg-emerald-50/30">
                          {avail}
                        </td>

                        <td className="py-3 px-3 text-center font-mono text-slate-500">
                          {reorder}
                        </td>

                        <td className="py-3 px-3 text-center">
                          {(() => {
                            const thresh = Math.ceil(reorder * 2.5);
                            const isExcess = qoh > thresh;
                            if (isOut) {
                              return (
                                <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-rose-50 text-rose-700 border border-rose-200">
                                  Out of Stock
                                </span>
                              );
                            }
                            if (isLow) {
                              return (
                                <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200">
                                  Low Stock
                                </span>
                              );
                            }
                            if (isExcess) {
                              return (
                                <span
                                  className="inline-flex items-center gap-1 text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-purple-50 text-purple-700 border border-purple-200 cursor-help"
                                  title={`Excess Stock (S0): +${qoh - thresh} units over threshold (${thresh})`}
                                >
                                  <Layers className="w-2.5 h-2.5 text-purple-600" />
                                  <span>Excess (+{qoh - thresh})</span>
                                </span>
                              );
                            }
                            return (
                              <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                                In Stock
                              </span>
                            );
                          })()}
                        </td>

                        <td className="py-3 px-4 text-right">
                          {(() => {
                            const adjustPerm = canAdjustStock(currentUser, item.locationId);
                            const delPerm = canDeleteInventoryRecord(currentUser, item.locationId);
                            const isZeroStock = item.quantity === 0 && item.reserved === 0;

                            return (
                              <div className="flex items-center justify-end gap-1.5">
                                {isZeroStock && delPerm.allowed && (
                                  <button
                                    onClick={async () => {
                                      if (
                                        window.confirm(
                                          `FR-04 Record Maintenance:\nAre you sure you want to delete zero-stock inventory record for SKU ${item.sku} at ${item.locationName || item.locationId}?\nThis action will be recorded in the immutable audit ledger.`
                                        )
                                      ) {
                                        await deleteInventoryRecord(
                                          item.sku || '',
                                          item.locationId,
                                          'Zero-stock inventory record retired per FR-04'
                                        );
                                      }
                                    }}
                                    className="p-1 rounded-lg text-rose-500 hover:text-rose-700 hover:bg-rose-50 transition-colors"
                                    title="FR-04: Safe deletion of zero-stock record"
                                  >
                                    <Trash2 className="w-3.5 h-3.5" />
                                  </button>
                                )}
                                <button
                                  onClick={() => {
                                    if (adjustPerm.allowed) {
                                      openAdjustmentModal(item.sku || '', item.locationId);
                                    } else {
                                      showToast(adjustPerm.reason || 'Unauthorized');
                                    }
                                  }}
                                  disabled={!adjustPerm.allowed}
                                  className={`px-2.5 py-1 text-xs font-semibold rounded-lg transition-colors flex items-center gap-1 ${
                                    adjustPerm.allowed
                                      ? 'bg-slate-100 hover:bg-slate-200 text-slate-700 cursor-pointer'
                                      : 'bg-slate-50 text-slate-300 border border-slate-100 cursor-not-allowed opacity-45'
                                  }`}
                                  title={adjustPerm.allowed ? 'Adjust stock for this SKU at facility' : adjustPerm.reason}
                                >
                                  <RefreshCw className={`w-3 h-3 ${adjustPerm.allowed ? 'text-slate-500' : 'text-slate-300'}`} />
                                  <span>Adjust</span>
                                </button>
                              </div>
                            );
                          })()}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {/* Pagination bar */}
          {totalPages > 1 && (
            <div className="px-4 py-3 bg-slate-50/50 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
              <div>
                Page <span className="font-bold">{currentPage}</span> of <span className="font-bold">{totalPages}</span>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  disabled={currentPage <= 1}
                  onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                  className="px-2.5 py-1 border border-slate-200 rounded-lg bg-white disabled:opacity-40 hover:bg-slate-50 font-medium flex items-center gap-1 cursor-pointer"
                >
                  <ChevronLeft className="w-3.5 h-3.5" /> Previous
                </button>
                <button
                  disabled={currentPage >= totalPages}
                  onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                  className="px-2.5 py-1 border border-slate-200 rounded-lg bg-white disabled:opacity-40 hover:bg-slate-50 font-medium flex items-center gap-1 cursor-pointer"
                >
                  Next <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>
      ) : activeTab === 'matrix' ? (
        /* Matrix View Tab */
        <div className="rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm overflow-hidden">
          {isLoading ? (
            <div className="p-12 space-y-4">
              {[1, 2, 3, 4, 5].map((i) => (
                <div key={i} className="animate-pulse flex gap-4">
                  <div className="h-4 bg-slate-100 rounded w-1/4"></div>
                  <div className="h-4 bg-slate-100 rounded flex-1"></div>
                  <div className="h-4 bg-slate-100 rounded flex-1"></div>
                </div>
              ))}
            </div>
          ) : filteredMatrix.length === 0 ? (
            <div className="p-12 text-center text-xs text-slate-400">
              No items match your matrix filter.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50/90 border-b border-slate-200 text-slate-500 font-semibold uppercase tracking-wider text-[10px]">
                  <tr>
                    <th className="py-3 px-4 min-w-[220px]">Product / SKU</th>
                    <th className="py-3 px-3 text-center">Brand & Size</th>
                    <th className="py-3 px-3 text-center">MSRP</th>
                    {displayedLocations.map((loc) => (
                      <th key={loc.id} className="py-3 px-3 text-center min-w-[130px]">
                        <div className="text-slate-800 font-bold normal-case text-xs">
                          {loc.name}
                        </div>
                        <div className="text-[10px] text-slate-400 uppercase font-mono">
                          {loc.code || loc.id} ({loc.city})
                        </div>
                      </th>
                    ))}
                    <th className="py-3 px-4 text-center min-w-[100px]">Total Stock</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredMatrix.map((item) => {
                    const allocationsMap: Record<string, any> = {};
                    (item.allocations || []).forEach((a: any) => {
                      allocationsMap[a.location_id] = a;
                    });

                    return (
                      <tr key={item.sku} className="hover:bg-slate-50/50 transition-colors">
                        <td className="py-3 px-4">
                          <div className="font-semibold text-slate-900 truncate max-w-[220px]" title={item.product_name}>
                            {item.product_name}
                          </div>
                          <div className="text-[11px] font-mono text-slate-400 mt-0.5">
                            {item.sku} • {item.category}
                          </div>
                        </td>

                        <td className="py-3 px-3 text-center">
                          <div className="font-medium text-slate-800">{item.brand}</div>
                          <div className="text-[10px] text-slate-500 font-mono">
                            Size {item.size} • {item.colour}
                          </div>
                        </td>

                        <td className="py-3 px-3 text-center font-bold font-mono text-slate-900">
                          ₹{item.price_inr}
                        </td>

                        {displayedLocations.map((loc) => {
                          const alloc = allocationsMap[loc.id];
                          const qty = alloc ? alloc.quantity : 0;
                          const res = alloc ? alloc.reserved : 0;
                          const avail = alloc ? (alloc.available ?? qty - res) : qty - res;
                          const reorder = alloc ? alloc.reorder_level : 12;
                          const isLow = qty <= reorder;

                          return (
                            <td key={loc.id} className="py-3 px-3 text-center">
                              <div className="inline-flex items-center gap-1.5 p-1 rounded-xl bg-slate-50 border border-slate-200/60">
                                <span
                                  className={`text-xs font-bold font-mono px-2 py-0.5 rounded-md ${
                                    qty === 0
                                      ? 'bg-rose-50 text-rose-700'
                                      : isLow
                                      ? 'bg-amber-50 text-amber-700'
                                      : 'text-slate-800'
                                  }`}
                                  title={`On Hand: ${qty} | Reserved: ${res} | Available: ${avail}`}
                                >
                                  {qty}
                                </span>
                                {(() => {
                                  const matrixPerm = canAdjustStock(currentUser, loc.id);
                                  return (
                                    <button
                                      onClick={() => {
                                        if (matrixPerm.allowed) {
                                          openAdjustmentModal(item.sku, loc.id);
                                        } else {
                                          showToast(matrixPerm.reason || 'Unauthorized');
                                        }
                                      }}
                                      disabled={!matrixPerm.allowed}
                                      className={`w-5 h-5 rounded flex items-center justify-center transition-colors text-[10px] font-bold shadow-xs ${
                                        matrixPerm.allowed
                                          ? 'bg-white hover:bg-slate-200 text-slate-700 cursor-pointer'
                                          : 'bg-slate-100 text-slate-300 cursor-not-allowed opacity-40'
                                      }`}
                                      title={matrixPerm.allowed ? 'Adjust stock for this SKU at facility' : matrixPerm.reason}
                                    >
                                      ±
                                    </button>
                                  );
                                })()}
                              </div>
                              <div className="text-[9px] font-mono text-slate-400 mt-0.5">
                                Avail: <span className="font-semibold text-emerald-700">{avail}</span>
                              </div>
                            </td>
                          );
                        })}

                        <td className="py-3 px-4 text-center">
                          <span className="font-bold font-mono text-xs px-2.5 py-1 rounded-full bg-slate-100 text-slate-800">
                            {item.total_stock} units
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : (
        /* Excess Stock Optimization Tab (E6 / S0 Requirement) */
        <div className="rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm overflow-hidden">
          {isExcessLoading ? (
            <div className="p-12 space-y-4">
              {[1, 2, 3, 4, 5].map((i) => (
                <div key={i} className="animate-pulse flex gap-4">
                  <div className="h-4 bg-purple-100/50 rounded w-1/4"></div>
                  <div className="h-4 bg-slate-100 rounded flex-1"></div>
                  <div className="h-4 bg-slate-100 rounded flex-1"></div>
                </div>
              ))}
            </div>
          ) : excessItems.length === 0 ? (
            <div className="p-16 text-center">
              <div className="w-12 h-12 rounded-2xl bg-emerald-50 text-emerald-600 flex items-center justify-center mx-auto mb-3 border border-emerald-200">
                <ShieldCheck className="w-6 h-6" />
              </div>
              <h3 className="text-sm font-bold text-slate-800">No Excess Inventory Detected</h3>
              <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
                All inventory quantities are safely below the excess threshold (⌈2.5 × reorder level⌉) for the selected facility and category filter.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50/90 border-b border-slate-200 text-slate-500 font-semibold uppercase tracking-wider text-[10px]">
                  <tr>
                    <th className="py-3 px-4 min-w-[200px]">Product / SKU</th>
                    <th className="py-3 px-3">Facility</th>
                    <th className="py-3 px-3 text-right">On Hand</th>
                    <th className="py-3 px-3 text-right">Reserved</th>
                    <th className="py-3 px-3 text-right">Available</th>
                    <th className="py-3 px-3 text-center">Reorder</th>
                    <th className="py-3 px-3 text-center">Threshold (2.5×)</th>
                    <th className="py-3 px-3 text-right text-purple-700 bg-purple-50/40">Excess Qty</th>
                    <th className="py-3 px-3 text-right text-emerald-700 bg-emerald-50/40">Transferable</th>
                    <th className="py-3 px-3 text-right">MSRP</th>
                    <th className="py-3 px-3 text-right">Excess Value</th>
                    <th className="py-3 px-3 text-center">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {paginatedExcessItems.map((item) => (
                    <tr key={`${item.sku}-${item.location_id}`} className="hover:bg-purple-50/20 transition-colors">
                      <td className="py-3 px-4">
                        <div className="font-semibold text-slate-900 truncate max-w-[200px]" title={item.product_name}>
                          {item.product_name}
                        </div>
                        <div className="text-[11px] font-mono text-slate-400 mt-0.5">
                          {item.sku} • {item.size} • {item.colour}
                        </div>
                      </td>

                      <td className="py-3 px-3">
                        <div className="font-medium text-slate-800">
                          {item.location_name ? item.location_name.split('(')[0] : item.location_id}
                        </div>
                        <div className="text-[10px] font-mono text-slate-400">
                          [{item.location_id}] {item.city}
                        </div>
                      </td>

                      <td className="py-3 px-3 text-right font-mono font-bold text-slate-900">
                        {item.quantity_on_hand}
                      </td>

                      <td className="py-3 px-3 text-right font-mono font-semibold text-amber-700">
                        {item.reserved_quantity}
                      </td>

                      <td className="py-3 px-3 text-right font-mono font-bold text-emerald-700 bg-emerald-50/20">
                        {item.available_quantity}
                      </td>

                      <td className="py-3 px-3 text-center font-mono text-slate-500">
                        {item.reorder_level}
                      </td>

                      <td className="py-3 px-3 text-center font-mono font-semibold text-purple-800">
                        {item.excess_threshold}
                      </td>

                      <td className="py-3 px-3 text-right font-mono font-bold text-purple-700 bg-purple-50/40">
                        +{item.excess_quantity}
                      </td>

                      <td className="py-3 px-3 text-right font-mono font-bold text-emerald-700 bg-emerald-50/40">
                        {item.transferable_excess}
                      </td>

                      <td className="py-3 px-3 text-right font-mono text-slate-600">
                        ₹{item.price_inr.toLocaleString()}
                      </td>

                      <td className="py-3 px-3 text-right font-mono font-bold text-slate-900">
                        ₹{item.excess_value_inr.toLocaleString()}
                      </td>

                      <td className="py-3 px-3 text-center">
                        <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase px-2.5 py-0.5 rounded-full bg-purple-100 text-purple-800 border border-purple-200 shadow-xs">
                          <Layers className="w-2.5 h-2.5 text-purple-600" />
                          <span>EXCESS</span>
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Excess Stock Pagination bar */}
          {excessTotalPages > 1 && (
            <div className="px-4 py-3 bg-slate-50/50 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
              <div>
                Page <span className="font-bold">{excessPage}</span> of <span className="font-bold">{excessTotalPages}</span>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  disabled={excessPage <= 1}
                  onClick={() => setExcessPage((p) => Math.max(1, p - 1))}
                  className="px-2.5 py-1 border border-slate-200 rounded-lg bg-white disabled:opacity-40 hover:bg-slate-50 font-medium flex items-center gap-1 cursor-pointer"
                >
                  <ChevronLeft className="w-3.5 h-3.5" /> Previous
                </button>
                <button
                  disabled={excessPage >= excessTotalPages}
                  onClick={() => setExcessPage((p) => Math.min(excessTotalPages, p + 1))}
                  className="px-2.5 py-1 border border-slate-200 rounded-lg bg-white disabled:opacity-40 hover:bg-slate-50 font-medium flex items-center gap-1 cursor-pointer"
                >
                  Next <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

