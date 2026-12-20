import React, { useState, useMemo } from 'react';
import { useInventory } from '../../context/InventoryContext';
import {
  Download,
  Search,
  ArrowDownLeft,
  ArrowUpRight,
  ArrowLeftRight,
  RefreshCw,
  Clock,
  ChevronLeft,
  ChevronRight,
  AlertCircle
} from 'lucide-react';

export const TransactionHistoryView: React.FC = () => {
  const { transactions, locations, showToast, isLoading, error, refreshData } = useInventory();

  const [typeFilter, setTypeFilter] = useState<string>('all');
  const [locationFilter, setLocationFilter] = useState<string>('all');
  const [search, setSearch] = useState<string>('');
  const [currentPage, setCurrentPage] = useState<number>(1);
  const pageSize = 50;

  // Derive unique transaction types dynamically from database transactions
  const availableTypes = useMemo(() => {
    const set = new Set<string>();
    transactions.forEach((tx) => {
      if (tx.type) set.add(tx.type);
    });
    return Array.from(set).sort();
  }, [transactions]);

  const filteredTransactions = useMemo(() => {
    return transactions.filter((tx) => {
      const matchesType = typeFilter === 'all' || tx.type === typeFilter;
      const matchesLocation = locationFilter === 'all' || tx.locationId === locationFilter;
      const q = search.toLowerCase().trim();
      const matchesSearch =
        !q ||
        tx.sku.toLowerCase().includes(q) ||
        (tx.productName && tx.productName.toLowerCase().includes(q)) ||
        (tx.reference && tx.reference.toLowerCase().includes(q)) ||
        (tx.performedBy && tx.performedBy.toLowerCase().includes(q)) ||
        (tx.reason && tx.reason.toLowerCase().includes(q));

      return matchesType && matchesLocation && matchesSearch;
    });
  }, [transactions, typeFilter, locationFilter, search]);

  const totalPages = Math.max(1, Math.ceil(filteredTransactions.length / pageSize));
  const paginatedTransactions = useMemo(() => {
    const start = (currentPage - 1) * pageSize;
    return filteredTransactions.slice(start, start + pageSize);
  }, [filteredTransactions, currentPage, pageSize]);

  const handleFilterChange = (setter: React.Dispatch<React.SetStateAction<string>>, value: string) => {
    setter(value);
    setCurrentPage(1);
  };

  const exportCSV = () => {
    let csv = 'Transaction ID,Timestamp,Type,Reference,SKU,Product Name,Quantity Change,Facility,Performed By,Reason\n';
    filteredTransactions.forEach((tx) => {
      csv += `"${tx.id}","${tx.timestamp}","${tx.type}","${tx.reference}","${tx.sku}","${tx.productName || ''}",${tx.quantity},"${tx.locationName}","${tx.performedBy}","${tx.reason || ''}"\n`;
    });

    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.setAttribute('href', url);
    link.setAttribute('download', `inventory_transactions_audit_${new Date().toISOString().split('T')[0]}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    showToast(`Exported ${filteredTransactions.length} audit records to CSV.`);
  };

  if (isLoading && transactions.length === 0) {
    return (
      <div className="space-y-4 animate-mac-fade">
        <div className="h-10 bg-slate-200/60 rounded-xl w-1/3 animate-pulse"></div>
        <div className="h-64 bg-slate-100 rounded-2xl animate-pulse flex items-center justify-center text-slate-400 text-xs">
          Loading 1,200 audit transactions from MongoDB Atlas...
        </div>
      </div>
    );
  }

  if (error && transactions.length === 0) {
    return (
      <div className="p-8 bg-red-50/80 border border-red-200 rounded-2xl text-center space-y-3">
        <AlertCircle className="w-8 h-8 text-red-500 mx-auto" />
        <h3 className="text-sm font-bold text-red-800">Failed to load transaction audit ledger</h3>
        <p className="text-xs text-red-600 max-w-md mx-auto">{error}</p>
        <button
          onClick={() => refreshData()}
          className="px-4 py-2 bg-red-600 text-white rounded-xl text-xs font-semibold hover:bg-red-700 shadow-sm"
        >
          Retry Database Connection
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-5 animate-mac-fade text-left">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">
            Stock Transaction & Audit Ledger
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Chronological records of receipts, customer dispatches, transfers, and variance counts ({transactions.length} total events in MongoDB Atlas).
          </p>
        </div>

        <button
          onClick={exportCSV}
          className="px-4 py-2 bg-white hover:bg-slate-50 border border-slate-200 text-slate-800 text-xs font-semibold rounded-xl shadow-sm transition-colors flex items-center gap-1.5 self-start md:self-auto cursor-pointer"
        >
          <Download className="w-3.5 h-3.5 text-slate-500" />
          <span>Export Audit CSV ({filteredTransactions.length})</span>
        </button>
      </div>

      {/* Filter Toolbar */}
      <div className="p-4 rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm flex flex-col md:flex-row items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3 w-full md:w-auto flex-1">
          {/* Search */}
          <div className="relative flex-1 min-w-[220px]">
            <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => handleFilterChange(setSearch, e.target.value)}
              placeholder="Search reference, SKU, operator..."
              className="w-full pl-8 pr-3 py-1.5 text-xs rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-slate-900/10"
            />
          </div>

          {/* Type Filter */}
          <select
            value={typeFilter}
            onChange={(e) => handleFilterChange(setTypeFilter, e.target.value)}
            className="px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-700 outline-none text-xs font-medium"
          >
            <option value="all">All Movement Types ({transactions.length})</option>
            {availableTypes.map((type) => (
              <option key={type} value={type}>
                {type}
              </option>
            ))}
          </select>

          {/* Location Filter */}
          <select
            value={locationFilter}
            onChange={(e) => handleFilterChange(setLocationFilter, e.target.value)}
            className="px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-slate-700 outline-none text-xs font-medium"
          >
            <option value="all">All Facilities</option>
            {locations.map((loc) => (
              <option key={loc.id} value={loc.id}>
                {loc.name.split('(')[0]}
              </option>
            ))}
          </select>
        </div>

        <div className="text-xs text-slate-400 self-end md:self-center font-mono">
          Showing {paginatedTransactions.length} of {filteredTransactions.length} events
        </div>
      </div>

      {/* Ledger Table */}
      <div className="rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50/80 border-b border-slate-200 text-slate-500 font-semibold uppercase tracking-wider text-[10px]">
              <tr>
                <th className="py-3 px-4">Timestamp & Ref</th>
                <th className="py-3 px-3">Type</th>
                <th className="py-3 px-3">Garment & SKU</th>
                <th className="py-3 px-3 text-right">Qty Delta</th>
                <th className="py-3 px-3">Facility</th>
                <th className="py-3 px-3">Logged By</th>
                <th className="py-3 px-4">Audit Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {paginatedTransactions.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400">
                    <Clock className="w-8 h-8 text-slate-300 mx-auto mb-2" />
                    No transactions match the specified filters.
                  </td>
                </tr>
              ) : (
                paginatedTransactions.map((tx) => {
                  const isPositive = tx.quantity > 0;
                  const isNeutral = tx.quantity === 0;

                  const typeLower = (tx.type || '').toLowerCase();
                  const typeIcon = typeLower.includes('receipt') || typeLower.includes('in') ? (
                    <ArrowDownLeft className="w-3 h-3 text-emerald-600" />
                  ) : typeLower.includes('sale') || typeLower.includes('out') || typeLower.includes('dispatch') ? (
                    <ArrowUpRight className="w-3 h-3 text-amber-600" />
                  ) : typeLower.includes('transfer') ? (
                    <ArrowLeftRight className="w-3 h-3 text-sky-600" />
                  ) : (
                    <RefreshCw className="w-3 h-3 text-purple-600" />
                  );

                  const typeBadge = typeLower.includes('receipt') || typeLower.includes('in')
                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    : typeLower.includes('sale') || typeLower.includes('out') || typeLower.includes('dispatch')
                    ? 'bg-amber-50 text-amber-700 border-amber-200'
                    : typeLower.includes('transfer')
                    ? 'bg-sky-50 text-sky-700 border-sky-200'
                    : 'bg-purple-50 text-purple-700 border-purple-200';

                  return (
                    <tr key={tx.id} className="hover:bg-slate-50/50 transition-colors">
                      <td className="py-3 px-4">
                        <div className="font-mono font-bold text-slate-900">
                          {tx.reference || tx.id}
                        </div>
                        <div className="text-[10px] text-slate-400 mt-0.5">
                          {tx.timestamp}
                        </div>
                      </td>

                      <td className="py-3 px-3">
                        <span
                          className={`inline-flex items-center gap-1 text-[10px] font-bold uppercase px-2 py-0.5 rounded-full border ${typeBadge}`}
                        >
                          {typeIcon}
                          <span>{tx.type}</span>
                        </span>
                      </td>

                      <td className="py-3 px-3">
                        <div className="font-semibold text-slate-900 line-clamp-1">
                          {tx.productName || 'Garment Style'}
                        </div>
                        <div className="text-[10px] font-mono text-slate-400">
                          {tx.sku}
                        </div>
                      </td>

                      <td className="py-3 px-3 text-right">
                        <span
                          className={`font-mono font-bold text-xs ${
                            isNeutral ? 'text-slate-500' : isPositive ? 'text-emerald-600' : 'text-slate-800'
                          }`}
                        >
                          {isPositive ? `+${tx.quantity}` : tx.quantity}
                        </span>
                      </td>

                      <td className="py-3 px-3">
                        <span className="font-medium text-slate-700">
                          {tx.locationName ? tx.locationName.split('(')[0] : tx.locationId}
                        </span>
                      </td>

                      <td className="py-3 px-3">
                        <span className="text-slate-600 font-medium">
                          {tx.performedBy || 'System Agent'}
                        </span>
                      </td>

                      <td className="py-3 px-4 text-slate-500 italic max-w-xs truncate" title={tx.reason}>
                        {tx.reason || 'Standard inventory movement'}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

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
                className="px-2.5 py-1 border border-slate-200 rounded-lg bg-white disabled:opacity-40 hover:bg-slate-50 font-medium flex items-center gap-1"
              >
                <ChevronLeft className="w-3.5 h-3.5" /> Previous
              </button>
              <button
                disabled={currentPage >= totalPages}
                onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                className="px-2.5 py-1 border border-slate-200 rounded-lg bg-white disabled:opacity-40 hover:bg-slate-50 font-medium flex items-center gap-1"
              >
                Next <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

