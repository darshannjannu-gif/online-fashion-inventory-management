import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { api } from '../../services/api';
import { SupplierFinancialSummary, SupplierPurchaseHistoryItem, SupplierPayment } from '../../types/inventory';
import { canViewFinancialSummary } from '../../utils/permissions';
import {
  BarChart3,
  Search,
  RefreshCw,
  ShieldAlert,
  Loader2,
  DollarSign,
  FileText,
  Building2,
  Receipt,
  PackageCheck,
  CreditCard,
  AlertTriangle,
  CheckCircle2,
  Calendar,
  X,
  ChevronRight,
  TrendingUp,
  Percent
} from 'lucide-react';
import { Modal } from '../modals/Modal';

export const SupplierFinancialSummaryView: React.FC = () => {
  const { currentUser, showToast } = useInventory();

  // Permissions
  const permission = canViewFinancialSummary(currentUser);

  // Global Financial Summary State
  const [summaryData, setSummaryData] = useState<{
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
  } | null>(null);

  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [filterMode, setFilterMode] = useState<'all' | 'outstanding' | 'settled'>('all');

  // Supplier History Detail Modal
  const [selectedSupplierId, setSelectedSupplierId] = useState<string | null>(null);
  const [selectedSupplierName, setSelectedSupplierName] = useState<string>('');
  const [purchaseHistory, setPurchaseHistory] = useState<SupplierPurchaseHistoryItem[]>([]);
  const [supplierFinancials, setSupplierFinancials] = useState<SupplierFinancialSummary | null>(null);
  const [isLoadingHistory, setIsLoadingHistory] = useState<boolean>(false);
  const [isHistoryModalOpen, setIsHistoryModalOpen] = useState<boolean>(false);

  // Load Global Summary
  const loadGlobalSummary = useCallback(async () => {
    if (!permission.allowed) {
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    try {
      const res = await api.getGlobalSupplierFinancialSummary();
      if (res.success) {
        setSummaryData(res);
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to load supplier financial summary');
    } finally {
      setIsLoading(false);
    }
  }, [permission.allowed, showToast]);

  useEffect(() => {
    loadGlobalSummary();
  }, [loadGlobalSummary]);

  // Open Supplier Purchase History Modal
  const handleOpenPurchaseHistory = async (supplierId: string, supplierName: string) => {
    setSelectedSupplierId(supplierId);
    setSelectedSupplierName(supplierName);
    setIsHistoryModalOpen(true);
    setIsLoadingHistory(true);
    try {
      const [histRes, finRes] = await Promise.all([
        api.getSupplierPurchaseHistory(supplierId),
        api.getSupplierFinancialSummary(supplierId)
      ]);
      if (histRes.success) {
        setPurchaseHistory(histRes.history || []);
      }
      if (finRes.success) {
        setSupplierFinancials(finRes);
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to load supplier purchase history');
    } finally {
      setIsLoadingHistory(false);
    }
  };

  // Filtered Suppliers Breakdown
  const filteredSuppliers = useMemo(() => {
    if (!summaryData?.suppliers_breakdown) return [];
    let list = summaryData.suppliers_breakdown;

    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      list = list.filter(
        (s) =>
          s.supplier_id.toLowerCase().includes(q) ||
          s.supplier_name.toLowerCase().includes(q)
      );
    }

    if (filterMode === 'outstanding') {
      list = list.filter((s) => s.total_outstanding > 0.005);
    } else if (filterMode === 'settled') {
      list = list.filter((s) => s.total_outstanding <= 0.005 && s.total_invoiced > 0);
    }

    return list;
  }, [summaryData, searchQuery, filterMode]);

  // If unauthorized
  if (!permission.allowed) {
    return (
      <div className="bg-white rounded-3xl p-8 shadow-mac-card border border-black/[0.04] text-center max-w-lg mx-auto mt-12 animate-mac-fade">
        <div className="w-14 h-14 bg-rose-50 text-rose-600 rounded-2xl flex items-center justify-center mx-auto mb-4 border border-rose-100">
          <ShieldAlert className="w-7 h-7" />
        </div>
        <h2 className="text-xl font-semibold text-slate-900 tracking-tight mb-2">
          Access Restricted
        </h2>
        <p className="text-sm text-slate-500 leading-relaxed">
          {permission.reason || 'You do not have permission to view supplier financial reports.'}
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6 pb-12 animate-mac-fade">
      {/* Top Banner & Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200/60">
              E5.4 Accounts Payable
            </span>
            <span className="text-xs text-slate-400">Financial Insights</span>
          </div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight mt-1 flex items-center gap-2.5">
            <BarChart3 className="w-6 h-6 text-emerald-600" />
            Supplier Financial Summary & History
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Complete audit trail of procurement spend, settled payments, and outstanding payables across all approved suppliers.
          </p>
        </div>

        <button
          onClick={loadGlobalSummary}
          disabled={isLoading}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-white text-slate-700 text-xs font-semibold border border-slate-200 hover:bg-slate-50 active:scale-95 transition shadow-sm self-start md:self-auto"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin text-emerald-600' : ''}`} />
          Refresh Data
        </button>
      </div>

      {/* Global Financial KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {/* Total Invoiced */}
        <div className="bg-white rounded-2xl p-5 border border-black/[0.04] shadow-mac-card hover:shadow-mac-pop transition duration-300">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">
              Total Invoiced
            </span>
            <div className="w-8 h-8 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center border border-blue-100">
              <FileText className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3">
            <div className="text-2xl font-bold text-slate-900 tracking-tight">
              ₹{(summaryData?.total_invoiced_amount || 0).toLocaleString('en-IN', {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2
              })}
            </div>
            <div className="text-xs text-slate-500 mt-1 flex items-center gap-1.5">
              <span>{summaryData?.total_invoices_count || 0} total invoices recorded</span>
            </div>
          </div>
        </div>

        {/* Total Settled */}
        <div className="bg-white rounded-2xl p-5 border border-black/[0.04] shadow-mac-card hover:shadow-mac-pop transition duration-300">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">
              Total Settled (Paid)
            </span>
            <div className="w-8 h-8 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center border border-emerald-100">
              <CheckCircle2 className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3">
            <div className="text-2xl font-bold text-emerald-700 tracking-tight">
              ₹{(summaryData?.total_paid_amount || 0).toLocaleString('en-IN', {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2
              })}
            </div>
            <div className="text-xs text-slate-500 mt-1 flex items-center gap-1.5">
              <span>{summaryData?.total_payments_count || 0} payment vouchers logged</span>
            </div>
          </div>
        </div>

        {/* Return Credits */}
        <div className="bg-white rounded-2xl p-5 border border-black/[0.04] shadow-mac-card hover:shadow-mac-pop transition duration-300">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">
              Return Credits
            </span>
            <div className="w-8 h-8 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center border border-indigo-100">
              <Receipt className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3">
            <div className="text-2xl font-bold text-indigo-700 tracking-tight">
              ₹{(summaryData?.total_credited_amount || 0).toLocaleString('en-IN', {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2
              })}
            </div>
            <div className="text-xs text-slate-500 mt-1 flex items-center gap-1.5">
              <span>{summaryData?.total_credits_count || 0} credit note{(summaryData?.total_credits_count || 0) !== 1 ? 's' : ''} logged</span>
            </div>
          </div>
        </div>

        {/* Total Outstanding */}
        <div className="bg-white rounded-2xl p-5 border border-black/[0.04] shadow-mac-card hover:shadow-mac-pop transition duration-300">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">
              Outstanding Balance
            </span>
            <div className="w-8 h-8 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center border border-amber-100">
              <DollarSign className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3">
            <div className="text-2xl font-bold text-amber-700 tracking-tight">
              ₹{(summaryData?.total_outstanding_amount || 0).toLocaleString('en-IN', {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2
              })}
            </div>
            <div className="text-xs text-slate-500 mt-1 flex items-center gap-1.5">
              <span>
                {(summaryData?.unpaid_invoices_count || 0) + (summaryData?.partially_paid_invoices_count || 0)} pending
              </span>
            </div>
          </div>
        </div>

        {/* Overdue / Risk Alert */}
        <div className="bg-white rounded-2xl p-5 border border-black/[0.04] shadow-mac-card hover:shadow-mac-pop transition duration-300">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">
              Overdue Invoices
            </span>
            <div
              className={`w-8 h-8 rounded-xl flex items-center justify-center border ${
                (summaryData?.overdue_invoices_count || 0) > 0
                  ? 'bg-rose-50 text-rose-600 border-rose-200'
                  : 'bg-slate-50 text-slate-500 border-slate-200'
              }`}
            >
              <AlertTriangle className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3">
            <div
              className={`text-2xl font-bold tracking-tight ${
                (summaryData?.overdue_invoices_count || 0) > 0 ? 'text-rose-600' : 'text-slate-900'
              }`}
            >
              {summaryData?.overdue_invoices_count || 0}
            </div>
            <div className="text-xs text-slate-500 mt-1">
              {(summaryData?.overdue_invoices_count || 0) > 0 ? (
                <span className="text-rose-600 font-medium">Payment past due date</span>
              ) : (
                <span className="text-emerald-600 font-medium">All invoices within terms</span>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Main Table: Supplier Balances Ledger */}
      <div className="bg-white rounded-2xl border border-black/[0.06] shadow-mac-card overflow-hidden">
        {/* Table Controls */}
        <div className="p-4 border-b border-black/[0.06] flex flex-col md:flex-row md:items-center justify-between gap-3 bg-slate-50/50">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative min-w-[240px]">
              <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                placeholder="Search by supplier name or ID..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full pl-9 pr-3 py-1.5 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500 bg-white shadow-sm"
              />
            </div>

            <div className="flex items-center gap-1 bg-slate-100 p-0.5 rounded-xl border border-slate-200/80">
              <button
                onClick={() => setFilterMode('all')}
                className={`px-3 py-1 rounded-lg text-xs font-medium transition ${
                  filterMode === 'all'
                    ? 'bg-white text-slate-900 shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                All Suppliers
              </button>
              <button
                onClick={() => setFilterMode('outstanding')}
                className={`px-3 py-1 rounded-lg text-xs font-medium transition ${
                  filterMode === 'outstanding'
                    ? 'bg-white text-amber-700 shadow-sm font-semibold'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                With Balances
              </button>
              <button
                onClick={() => setFilterMode('settled')}
                className={`px-3 py-1 rounded-lg text-xs font-medium transition ${
                  filterMode === 'settled'
                    ? 'bg-white text-emerald-700 shadow-sm font-semibold'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Fully Settled
              </button>
            </div>
          </div>

          <div className="text-xs text-slate-500 font-medium">
            Showing <span className="font-semibold text-slate-800">{filteredSuppliers.length}</span> supplier account{filteredSuppliers.length !== 1 ? 's' : ''}
          </div>
        </div>

        {/* Ledger Table */}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-black/[0.06] bg-slate-50 text-slate-500 font-semibold tracking-wider uppercase text-[10px]">
                <th className="py-3 px-4">Supplier</th>
                <th className="py-3 px-4 text-center">Invoices</th>
                <th className="py-3 px-4 text-right">Total Invoiced</th>
                <th className="py-3 px-4 text-right">Total Settled</th>
                <th className="py-3 px-4 text-right">Return Credits</th>
                <th className="py-3 px-4 text-right">Outstanding Dues</th>
                <th className="py-3 px-4 text-center">Settlement Status</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-black/[0.04]">
              {isLoading ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-slate-400">
                    <Loader2 className="w-6 h-6 animate-spin mx-auto text-emerald-600 mb-2" />
                    <span>Loading financial balances...</span>
                  </td>
                </tr>
              ) : filteredSuppliers.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-slate-400">
                    <div className="w-10 h-10 rounded-2xl bg-slate-50 flex items-center justify-center mx-auto mb-2 text-slate-400 border border-slate-100">
                      <BarChart3 className="w-5 h-5" />
                    </div>
                    <p className="font-medium text-slate-600">No supplier records found</p>
                    <p className="text-[11px] text-slate-400 mt-0.5">
                      {searchQuery
                        ? 'Try clearing your search query or filter.'
                        : 'No suppliers registered or invoiced in the system yet.'}
                    </p>
                  </td>
                </tr>
              ) : (
                filteredSuppliers.map((sup) => {
                  const settlementPercent =
                    sup.total_invoiced > 0
                      ? Math.min(100, Math.round((sup.total_paid / sup.total_invoiced) * 100))
                      : 100;
                  const isSettled = sup.total_outstanding <= 0.005;

                  return (
                    <tr
                      key={sup.supplier_id}
                      className="hover:bg-slate-50/70 transition duration-150 group"
                    >
                      <td className="py-3.5 px-4">
                        <div className="flex items-center gap-2.5">
                          <div className="w-8 h-8 rounded-xl bg-slate-100 text-slate-600 flex items-center justify-center font-bold text-xs border border-slate-200">
                            <Building2 className="w-4 h-4 text-slate-500" />
                          </div>
                          <div>
                            <div className="font-semibold text-slate-900 group-hover:text-emerald-700 transition">
                              {sup.supplier_name}
                            </div>
                            <div className="text-[11px] text-slate-400 font-mono">
                              {sup.supplier_id}
                            </div>
                          </div>
                        </div>
                      </td>

                      <td className="py-3.5 px-4 text-center font-medium text-slate-600">
                        <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 text-[11px] font-semibold border border-slate-200">
                          {sup.invoices_count} inv
                        </span>
                      </td>

                      <td className="py-3.5 px-4 text-right font-medium text-slate-900">
                        ₹{sup.total_invoiced.toLocaleString('en-IN', {
                          minimumFractionDigits: 2,
                          maximumFractionDigits: 2
                        })}
                      </td>

                      <td className="py-3.5 px-4 text-right font-medium text-emerald-700">
                        ₹{sup.total_paid.toLocaleString('en-IN', {
                          minimumFractionDigits: 2,
                          maximumFractionDigits: 2
                        })}
                      </td>

                      <td className="py-3.5 px-4 text-right font-medium text-indigo-700">
                        ₹{(sup.total_credited || 0).toLocaleString('en-IN', {
                          minimumFractionDigits: 2,
                          maximumFractionDigits: 2
                        })}
                      </td>

                      <td className="py-3.5 px-4 text-right font-semibold">
                        {isSettled ? (
                          <span className="text-slate-400 font-normal">₹0.00</span>
                        ) : (
                          <span className="text-amber-700">
                            ₹{sup.total_outstanding.toLocaleString('en-IN', {
                              minimumFractionDigits: 2,
                              maximumFractionDigits: 2
                            })}
                          </span>
                        )}
                      </td>

                      <td className="py-3.5 px-4">
                        <div className="flex flex-col items-center max-w-[120px] mx-auto">
                          <div className="flex items-center justify-between w-full text-[10px] text-slate-500 mb-1">
                            <span>{settlementPercent}%</span>
                            <span className={isSettled ? 'text-emerald-600 font-semibold' : 'text-amber-600 font-semibold'}>
                              {isSettled ? 'Settled' : 'Pending'}
                            </span>
                          </div>
                          <div className="w-full h-1.5 bg-slate-100 rounded-full overflow-hidden">
                            <div
                              className={`h-full rounded-full transition-all duration-300 ${
                                isSettled ? 'bg-emerald-500' : 'bg-amber-500'
                              }`}
                              style={{ width: `${settlementPercent}%` }}
                            />
                          </div>
                        </div>
                      </td>

                      <td className="py-3.5 px-4 text-right">
                        <button
                          onClick={() => handleOpenPurchaseHistory(sup.supplier_id, sup.supplier_name)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-100 text-slate-700 hover:bg-emerald-50 hover:text-emerald-700 hover:border-emerald-200 border border-slate-200 text-xs font-semibold active:scale-95 transition"
                        >
                          <span>Purchase Trail</span>
                          <ChevronRight className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Supplier Purchase History & Ledger Modal */}
      <Modal
        isOpen={isHistoryModalOpen}
        onClose={() => setIsHistoryModalOpen(false)}
        maxWidth="max-w-5xl"
        icon={
          <div className="w-8 h-8 rounded-xl bg-emerald-100 text-emerald-700 flex items-center justify-center font-bold border border-emerald-200 inline-flex">
            <Building2 className="w-4 h-4" />
          </div>
        }
        title={
          <div className="flex items-center gap-2">
            <span className="text-base font-bold text-slate-900 tracking-tight">
              {selectedSupplierName}
            </span>
            <span className="px-2 py-0.5 rounded-full text-xs font-mono font-medium bg-slate-200 text-slate-700">
              {selectedSupplierId}
            </span>
          </div>
        }
        subtitle="Comprehensive procurement history: Purchase Orders, Receipts, Invoices, and Payments."
        footer={
          <button
            type="button"
            onClick={() => setIsHistoryModalOpen(false)}
            className="px-4 py-2 rounded-xl bg-slate-200 text-slate-700 font-semibold text-xs hover:bg-slate-300 transition cursor-pointer"
          >
            Close History
          </button>
        }
      >
        <div className="space-y-4">

            {/* Modal Financial Summary Ribbon */}
            {supplierFinancials && (
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 p-4 bg-slate-100/60 border-b border-black/[0.04] text-xs">
                <div className="bg-white p-3 rounded-xl border border-black/[0.04]">
                  <div className="text-[10px] text-slate-400 font-semibold uppercase">Total Invoiced</div>
                  <div className="text-base font-bold text-slate-900 mt-0.5">
                    ₹{supplierFinancials.total_invoiced_amount.toLocaleString('en-IN', {
                      minimumFractionDigits: 2,
                      maximumFractionDigits: 2
                    })}
                  </div>
                </div>
                <div className="bg-white p-3 rounded-xl border border-black/[0.04]">
                  <div className="text-[10px] text-slate-400 font-semibold uppercase">Total Settled</div>
                  <div className="text-base font-bold text-emerald-700 mt-0.5">
                    ₹{supplierFinancials.total_paid_amount.toLocaleString('en-IN', {
                      minimumFractionDigits: 2,
                      maximumFractionDigits: 2
                    })}
                  </div>
                </div>
                <div className="bg-white p-3 rounded-xl border border-black/[0.04]">
                  <div className="text-[10px] text-slate-400 font-semibold uppercase">Return Credits</div>
                  <div className="text-base font-bold text-indigo-700 mt-0.5">
                    ₹{(supplierFinancials.total_credited_amount || 0).toLocaleString('en-IN', {
                      minimumFractionDigits: 2,
                      maximumFractionDigits: 2
                    })}
                  </div>
                </div>
                <div className="bg-white p-3 rounded-xl border border-black/[0.04]">
                  <div className="text-[10px] text-slate-400 font-semibold uppercase">Outstanding Balance</div>
                  <div className="text-base font-bold text-amber-700 mt-0.5">
                    ₹{supplierFinancials.total_outstanding_amount.toLocaleString('en-IN', {
                      minimumFractionDigits: 2,
                      maximumFractionDigits: 2
                    })}
                  </div>
                </div>
                <div className="bg-white p-3 rounded-xl border border-black/[0.04]">
                  <div className="text-[10px] text-slate-400 font-semibold uppercase">Invoices Overdue</div>
                  <div className={`text-base font-bold mt-0.5 ${supplierFinancials.overdue_invoices_count > 0 ? 'text-rose-600' : 'text-slate-900'}`}>
                    {supplierFinancials.overdue_invoices_count}
                  </div>
                </div>
              </div>
            )}

            {/* Modal Body: Purchase Orders & Trail */}
            <div className="space-y-4">
              {isLoadingHistory ? (
                <div className="py-20 text-center text-slate-400">
                  <Loader2 className="w-8 h-8 animate-spin mx-auto text-emerald-600 mb-3" />
                  <p className="font-medium text-slate-600">Retrieving full purchase history...</p>
                </div>
              ) : purchaseHistory.length === 0 ? (
                <div className="py-16 text-center text-slate-400">
                  <div className="w-12 h-12 rounded-2xl bg-slate-100 flex items-center justify-center mx-auto mb-3 text-slate-400">
                    <FileText className="w-6 h-6" />
                  </div>
                  <p className="font-semibold text-slate-700 text-sm">No Purchase History Found</p>
                  <p className="text-xs text-slate-400 mt-1">
                    No purchase orders or invoices have been created for this supplier yet.
                  </p>
                </div>
              ) : (
                purchaseHistory.map((item) => {
                  const grs = item.goods_receipts || [];
                  const invoices = item.invoices || [];
                  const payments: SupplierPayment[] = invoices.flatMap((inv) => inv.payments || []);

                  return (
                    <div
                      key={item.purchase_order_id}
                      className="bg-white rounded-2xl border border-slate-200/90 shadow-sm overflow-hidden"
                    >
                      {/* PO Card Header */}
                      <div className="p-4 bg-slate-50/70 border-b border-slate-200/70 flex flex-wrap items-center justify-between gap-3">
                        <div className="flex items-center gap-3">
                          <div className="w-8 h-8 rounded-lg bg-indigo-50 text-indigo-700 flex items-center justify-center font-bold text-xs border border-indigo-200">
                            PO
                          </div>
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="font-mono font-bold text-slate-900 text-xs">
                                {item.purchase_order_id}
                              </span>
                              {item.po_status && (
                                <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200">
                                  {item.po_status}
                                </span>
                              )}
                            </div>
                            <div className="text-[11px] text-slate-500 mt-0.5">
                              {item.order_date ? `Ordered on ${item.order_date}` : 'Purchase Order'}
                            </div>
                          </div>
                        </div>

                        <div className="text-right">
                          <div className="text-xs text-slate-500 font-medium">PO Amount</div>
                          <div className="font-bold text-slate-900 text-sm">
                            ₹{(item.po_total_amount || 0).toLocaleString('en-IN', {
                              minimumFractionDigits: 2,
                              maximumFractionDigits: 2
                            })}
                          </div>
                        </div>
                      </div>

                      {/* PO Details Body */}
                      <div className="p-4 space-y-4 text-xs">
                        {/* 1. Goods Receipts Section */}
                        <div>
                          <div className="font-semibold text-slate-700 mb-2 flex items-center gap-1.5 text-xs">
                            <PackageCheck className="w-4 h-4 text-teal-600" />
                            <span>Goods Receipts ({grs.length})</span>
                          </div>
                          {grs.length === 0 ? (
                            <div className="p-2.5 rounded-xl bg-slate-50 text-slate-400 text-xs italic">
                              No goods receipts logged for this purchase order.
                            </div>
                          ) : (
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                              {grs.map((gr) => (
                                <div
                                  key={gr.goods_receipt_id}
                                  className="p-3 rounded-xl bg-slate-50 border border-slate-200/70 flex items-start justify-between"
                                >
                                  <div>
                                    <div className="font-mono font-semibold text-slate-900 text-xs">
                                      {gr.goods_receipt_id}
                                    </div>
                                    <div className="text-[11px] text-slate-500 mt-0.5">
                                      Receipt Date: {gr.receipt_date || '—'}
                                    </div>
                                    <div className="text-[11px] text-slate-500">
                                      Received: {gr.total_received_quantity} units
                                    </div>
                                  </div>
                                  <span className="px-2 py-0.5 rounded-md text-[10px] font-semibold bg-teal-50 text-teal-700 border border-teal-200">
                                    Received
                                  </span>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>

                        {/* 2. Invoices Section */}
                        <div>
                          <div className="font-semibold text-slate-700 mb-2 flex items-center gap-1.5 text-xs">
                            <Receipt className="w-4 h-4 text-blue-600" />
                            <span>Supplier Invoices ({invoices.length})</span>
                          </div>
                          {invoices.length === 0 ? (
                            <div className="p-2.5 rounded-xl bg-slate-50 text-slate-400 text-xs italic">
                              No invoices created for this purchase order yet.
                            </div>
                          ) : (
                            <div className="space-y-2">
                              {invoices.map((inv) => (
                                <div
                                  key={inv.invoice_id}
                                  className="p-3 rounded-xl bg-slate-50 border border-slate-200/70 flex flex-wrap items-center justify-between gap-3"
                                >
                                  <div>
                                    <div className="flex items-center gap-2">
                                      <span className="font-mono font-bold text-slate-900 text-xs">
                                        {inv.invoice_id}
                                      </span>
                                      <span className="text-slate-400 text-xs">/</span>
                                      <span className="text-slate-600 font-medium text-xs">
                                        Ref: #{inv.supplier_invoice_number}
                                      </span>
                                      <span
                                        className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                                          inv.payment_status === 'Paid'
                                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                            : inv.payment_status === 'Partially Paid'
                                            ? 'bg-amber-50 text-amber-700 border-amber-200'
                                            : inv.payment_status === 'Overdue'
                                            ? 'bg-rose-50 text-rose-700 border-rose-200'
                                            : 'bg-slate-100 text-slate-700 border-slate-200'
                                        }`}
                                      >
                                        {inv.payment_status}
                                      </span>
                                    </div>
                                    <div className="text-[11px] text-slate-500 mt-1">
                                      Date: {inv.invoice_date} • Due: {inv.due_date}
                                    </div>
                                  </div>

                                  <div className="text-right">
                                    <div className="font-semibold text-slate-900 text-xs">
                                      Total: ₹{inv.total_amount.toFixed(2)}
                                    </div>
                                    <div className="text-[11px] text-slate-500 mt-0.5">
                                      Paid: <span className="text-emerald-700 font-medium">₹{inv.paid_amount.toFixed(2)}</span> • Outstanding: <span className="text-amber-700 font-semibold">₹{inv.outstanding_amount.toFixed(2)}</span>
                                    </div>
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>

                        {/* 3. Payments Section */}
                        <div>
                          <div className="font-semibold text-slate-700 mb-2 flex items-center gap-1.5 text-xs">
                            <CreditCard className="w-4 h-4 text-emerald-600" />
                            <span>Payment Vouchers Logged ({payments.length})</span>
                          </div>
                          {payments.length === 0 ? (
                            <div className="p-2.5 rounded-xl bg-slate-50 text-slate-400 text-xs italic">
                              No payments recorded against this purchase order's invoices.
                            </div>
                          ) : (
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                              {payments.map((p: SupplierPayment) => (
                                <div
                                  key={p.payment_id}
                                  className="p-3 rounded-xl bg-emerald-50/40 border border-emerald-100 flex items-center justify-between"
                                >
                                  <div>
                                    <div className="flex items-center gap-1.5">
                                      <span className="font-mono font-bold text-slate-900 text-xs">
                                        {p.payment_id}
                                      </span>
                                      <span className="text-[10px] text-slate-400">
                                        ({p.invoice_id})
                                      </span>
                                    </div>
                                    <div className="text-[11px] text-slate-500 mt-0.5">
                                      Paid on {p.payment_date} via {p.payment_method}
                                    </div>
                                    {p.reference_number && (
                                      <div className="text-[10px] text-slate-400 font-mono">
                                        Ref: {p.reference_number}
                                      </div>
                                    )}
                                  </div>

                                  <div className="text-right">
                                    <div className="font-bold text-emerald-700 text-xs">
                                      ₹{p.amount.toFixed(2)}
                                    </div>
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </Modal>
    </div>
  );
};
