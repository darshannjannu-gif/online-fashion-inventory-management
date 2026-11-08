import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { api } from '../../services/api';
import { SupplierPayment, PaymentMethod } from '../../types/inventory';
import { canViewPayments } from '../../utils/permissions';
import {
  CreditCard,
  Search,
  Calendar,
  X,
  RefreshCw,
  ShieldAlert,
  Loader2,
  DollarSign,
  Receipt,
  Eye,
  CheckCircle2,
  FileText,
  Building2
} from 'lucide-react';

export const SupplierPaymentsView: React.FC = () => {
  const { currentUser, showToast } = useInventory();

  // State: Payments list & loading
  const [payments, setPayments] = useState<SupplierPayment[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [methodFilter, setMethodFilter] = useState<string>('all');
  const [startDate, setStartDate] = useState<string>('');
  const [endDate, setEndDate] = useState<string>('');

  // State: Detail Modal
  const [selectedPayment, setSelectedPayment] = useState<SupplierPayment | null>(null);
  const [isDetailModalOpen, setIsDetailModalOpen] = useState<boolean>(false);

  // Permissions
  const viewPermission = canViewPayments(currentUser);

  // Load Payments
  const loadPayments = useCallback(async () => {
    if (!viewPermission.allowed) {
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    try {
      const res = await api.getSupplierPayments({
        payment_method: methodFilter !== 'all' ? methodFilter : undefined,
        search: searchQuery.trim() || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined
      });
      if (res.success) {
        setPayments(res.payments || []);
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to load supplier payments');
    } finally {
      setIsLoading(false);
    }
  }, [viewPermission.allowed, methodFilter, searchQuery, startDate, endDate, showToast]);

  useEffect(() => {
    loadPayments();
  }, [loadPayments]);

  // KPI Calculations
  const metrics = useMemo(() => {
    let totalDisbursed = 0;
    const methodCounts: { [m: string]: number } = {};

    payments.forEach((p) => {
      totalDisbursed += p.amount || 0;
      methodCounts[p.payment_method] = (methodCounts[p.payment_method] || 0) + 1;
    });

    let topMethod = '—';
    let maxCount = 0;
    Object.entries(methodCounts).forEach(([m, c]) => {
      if (c > maxCount) {
        maxCount = c;
        topMethod = m;
      }
    });

    return {
      totalDisbursed: Math.round((totalDisbursed + Number.EPSILON) * 100) / 100,
      paymentsCount: payments.length,
      topMethod: topMethod !== '—' ? `${topMethod} (${maxCount})` : '—'
    };
  }, [payments]);

  // Method Badge Helper
  const renderMethodBadge = (method: PaymentMethod) => {
    const colorMap: { [k in PaymentMethod]: string } = {
      'Bank Transfer': 'bg-sky-50 text-sky-700 border-sky-200',
      'UPI': 'bg-violet-50 text-violet-700 border-violet-200',
      'Cheque': 'bg-amber-50 text-amber-700 border-amber-200',
      'Cash': 'bg-emerald-50 text-emerald-700 border-emerald-200',
      'Other': 'bg-slate-50 text-slate-700 border-slate-200'
    };
    return (
      <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-semibold border ${colorMap[method] || colorMap['Other']}`}>
        {method}
      </span>
    );
  };

  // Render Access Denied state if unauthorized
  if (!viewPermission.allowed) {
    return (
      <div className="flex flex-col items-center justify-center p-12 bg-white rounded-2xl border border-black/[0.08] shadow-sm max-w-xl mx-auto my-12 text-center">
        <ShieldAlert className="w-16 h-16 text-rose-500 mb-4" />
        <h2 className="text-xl font-bold text-slate-900 mb-2">Access Restricted</h2>
        <p className="text-sm text-slate-600 mb-6">{viewPermission.reason}</p>
        <div className="p-3 bg-amber-50 rounded-xl border border-amber-200 text-xs text-amber-800 text-left">
          <strong>Security Policy:</strong> Supplier Payments history is restricted to Platform Administrators and authorized Warehouse Managers.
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
            <span className="p-2 rounded-xl bg-emerald-50 border border-emerald-100/80 text-emerald-600">
              <CreditCard className="w-5 h-5" />
            </span>
            <div>
              <h1 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
                Supplier Payments
                <span className="text-[11px] font-normal px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                  E5.4 Active
                </span>
              </h1>
              <p className="text-xs text-slate-500">
                Track immutable financial disbursements and payment receipts recorded against supplier invoices.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => loadPayments()}
            disabled={isLoading}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium text-slate-600 bg-white border border-slate-200/80 hover:bg-slate-50 shadow-sm transition-all disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {/* Total Payments Disbursed */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">Total Disbursed</span>
            <DollarSign className="w-4 h-4 text-emerald-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-emerald-700">₹{metrics.totalDisbursed.toLocaleString()}</span>
            <span className="text-xs text-slate-500">settled to suppliers</span>
          </div>
        </div>

        {/* Payments Count */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">Payment Records</span>
            <Receipt className="w-4 h-4 text-sky-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-slate-900">{metrics.paymentsCount}</span>
            <span className="text-xs text-slate-500">transactions</span>
          </div>
        </div>

        {/* Primary Method */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">Most Common Method</span>
            <CreditCard className="w-4 h-4 text-violet-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-lg font-bold text-slate-900">{metrics.topMethod}</span>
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
            placeholder="Search Payment ID, Invoice ID, or Ref #..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3 py-1.5 text-xs rounded-xl bg-slate-50 border border-slate-200/80 focus:outline-none focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500 transition-all"
          />
        </div>

        {/* Filters */}
        <div className="flex flex-wrap items-center gap-2 w-full md:w-auto">
          {/* Method Filter */}
          <select
            value={methodFilter}
            onChange={(e) => setMethodFilter(e.target.value)}
            className="text-xs bg-slate-50 border border-slate-200/80 rounded-xl px-2.5 py-1.5 text-slate-700 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
          >
            <option value="all">All Payment Methods</option>
            <option value="Bank Transfer">Bank Transfer (NEFT/RTGS)</option>
            <option value="UPI">UPI</option>
            <option value="Cheque">Cheque</option>
            <option value="Cash">Cash</option>
            <option value="Other">Other</option>
          </select>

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

      {/* Payments Table */}
      <div className="bg-white rounded-2xl border border-black/[0.06] shadow-sm overflow-hidden">
        {isLoading ? (
          <div className="p-12 flex flex-col items-center justify-center text-slate-400">
            <Loader2 className="w-8 h-8 animate-spin text-emerald-500 mb-2" />
            <p className="text-xs">Loading payment records...</p>
          </div>
        ) : payments.length === 0 ? (
          <div className="p-12 text-center">
            <CreditCard className="w-12 h-12 text-slate-300 mx-auto mb-3" />
            <p className="text-sm font-semibold text-slate-800">No payment records found</p>
            <p className="text-xs text-slate-500 max-w-sm mx-auto mt-1">
              {searchQuery || methodFilter !== 'all' || startDate || endDate
                ? 'No payments match the applied filter criteria.'
                : 'No supplier payments have been recorded yet. Settle supplier invoices in the Supplier Invoices tab to record payments.'}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-black/[0.04] text-slate-500 font-medium">
                <tr>
                  <th className="py-3 px-4">Payment ID</th>
                  <th className="py-3 px-4">Invoice ID</th>
                  <th className="py-3 px-4">Supplier</th>
                  <th className="py-3 px-4">Payment Date</th>
                  <th className="py-3 px-4">Method</th>
                  <th className="py-3 px-4">Reference #</th>
                  <th className="py-3 px-4 text-right">Amount Settled</th>
                  <th className="py-3 px-4">Recorded By</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-black/[0.03]">
                {payments.map((p) => (
                  <tr key={p.payment_id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3 px-4 font-mono font-semibold text-emerald-700">
                      {p.payment_id}
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-800 font-medium">
                      {p.invoice_id}
                    </td>
                    <td className="py-3 px-4 font-semibold text-slate-800">
                      {p.supplier_name}
                    </td>
                    <td className="py-3 px-4 text-slate-600 whitespace-nowrap">
                      {p.payment_date}
                    </td>
                    <td className="py-3 px-4">
                      {renderMethodBadge(p.payment_method)}
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-500">
                      {p.reference_number || '—'}
                    </td>
                    <td className="py-3 px-4 text-right font-bold text-emerald-700">
                      ₹{p.amount?.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                    </td>
                    <td className="py-3 px-4 text-slate-600">
                      <span className="font-medium text-slate-800">{p.recorded_by_name || p.recorded_by}</span>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => {
                          setSelectedPayment(p);
                          setIsDetailModalOpen(true);
                        }}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-slate-600 hover:text-emerald-600 hover:bg-emerald-50 transition-all font-medium"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        Receipt
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* MODAL: Payment Receipt Voucher */}
      {isDetailModalOpen && selectedPayment && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-fade-in">
          <div className="bg-white rounded-2xl border border-black/[0.08] shadow-2xl max-w-lg w-full flex flex-col overflow-hidden animate-scale-up">
            <div className="p-4 border-b border-black/[0.06] flex items-center justify-between bg-slate-50/80">
              <div className="flex items-center gap-2">
                <span className="p-1.5 rounded-lg bg-emerald-100 text-emerald-700">
                  <Receipt className="w-4 h-4" />
                </span>
                <div>
                  <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                    Payment Voucher
                    <span className="font-mono text-emerald-600">{selectedPayment.payment_id}</span>
                  </h3>
                  <p className="text-xs text-slate-500">Immutable internal settlement record</p>
                </div>
              </div>
              <button
                onClick={() => setIsDetailModalOpen(false)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-all"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-6 space-y-4 text-xs">
              {/* Voucher amount banner */}
              <div className="p-4 bg-emerald-50/80 rounded-xl border border-emerald-200/80 text-center">
                <span className="text-[10px] uppercase font-bold text-emerald-800 tracking-wider block mb-1">
                  Settled Amount
                </span>
                <span className="text-3xl font-extrabold text-emerald-700">
                  ₹{selectedPayment.amount?.toFixed(2)}
                </span>
              </div>

              {/* Grid details */}
              <div className="grid grid-cols-2 gap-3 p-4 bg-slate-50 rounded-xl border border-slate-200/60">
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Supplier</span>
                  <span className="font-semibold text-slate-800">{selectedPayment.supplier_name}</span>
                  <span className="text-slate-400 block text-[10px] font-mono">({selectedPayment.supplier_id})</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Linked Invoice</span>
                  <span className="font-mono font-semibold text-slate-800">{selectedPayment.invoice_id}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Payment Date</span>
                  <span className="font-medium text-slate-800">{selectedPayment.payment_date}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Payment Method</span>
                  <div className="mt-0.5">{renderMethodBadge(selectedPayment.payment_method)}</div>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Reference / UTR #</span>
                  <span className="font-mono text-slate-700">{selectedPayment.reference_number || '—'}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Recorded By</span>
                  <span className="font-medium text-slate-800">{selectedPayment.recorded_by_name || selectedPayment.recorded_by}</span>
                </div>
              </div>

              {selectedPayment.notes && (
                <div className="p-3 bg-slate-50 rounded-xl border border-slate-200/60 text-slate-600">
                  <span className="font-semibold text-slate-700 block mb-0.5">Voucher Remarks:</span>
                  {selectedPayment.notes}
                </div>
              )}

              <div className="p-3 bg-slate-100/70 rounded-xl text-[11px] text-slate-500">
                Timestamp: <code>{selectedPayment.created_at}</code>
              </div>
            </div>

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
    </div>
  );
};

