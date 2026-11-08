import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { api } from '../../services/api';
import {
  SupplierInvoice,
  InvoicePaymentStatus,
  Supplier,
  PurchaseOrder,
  GoodsReceipt,
  CreateSupplierInvoicePayload,
  CreateSupplierPaymentPayload,
  PaymentMethod
} from '../../types/inventory';
import { canViewInvoices, canManageInvoices, canRecordPayment } from '../../utils/permissions';
import {
  FileText,
  Plus,
  Search,
  CheckCircle2,
  AlertCircle,
  Clock,
  Eye,
  Warehouse,
  Calendar,
  X,
  RefreshCw,
  ShieldAlert,
  Loader2,
  DollarSign,
  CreditCard,
  Building2,
  AlertTriangle,
  Receipt,
  ArrowRight
} from 'lucide-react';

export const SupplierInvoicesView: React.FC = () => {
  const { currentUser, showToast, locations, setActivePage } = useInventory();

  // State: Invoices list and loading
  const [invoices, setInvoices] = useState<SupplierInvoice[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [warehouseFilter, setWarehouseFilter] = useState<string>('all');
  const [startDate, setStartDate] = useState<string>('');
  const [endDate, setEndDate] = useState<string>('');

  // State: Suppliers list for filter
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);

  // State: Detail Modal
  const [selectedInvoice, setSelectedInvoice] = useState<SupplierInvoice | null>(null);
  const [isDetailModalOpen, setIsDetailModalOpen] = useState<boolean>(false);

  // State: Create Invoice Modal
  const [isCreateModalOpen, setIsCreateModalOpen] = useState<boolean>(false);
  const [candidates, setCandidates] = useState<{
    purchase_order: PurchaseOrder;
    goods_receipts: GoodsReceipt[];
    existing_invoices_count: number;
  }[]>([]);
  const [isLoadingCandidates, setIsLoadingCandidates] = useState<boolean>(false);

  const [createSupplierId, setCreateSupplierId] = useState<string>('');
  const [createPOId, setCreatePOId] = useState<string>('');
  const [createInvoiceNumber, setCreateInvoiceNumber] = useState<string>('');
  const [createInvoiceDate, setCreateInvoiceDate] = useState<string>(
    new Date().toISOString().split('T')[0]
  );
  const [createDueDate, setCreateDueDate] = useState<string>(
    new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString().split('T')[0]
  );
  const [createSelectedGRIds, setCreateSelectedGRIds] = useState<string[]>([]);
  const [createItemQuantities, setCreateItemQuantities] = useState<{ [sku: string]: number }>({});
  const [createTaxAmount, setCreateTaxAmount] = useState<number>(0);
  const [createDiscountAmount, setCreateDiscountAmount] = useState<number>(0);
  const [createNotes, setCreateNotes] = useState<string>('');
  const [isSubmittingCreate, setIsSubmittingCreate] = useState<boolean>(false);
  const [createError, setCreateError] = useState<string | null>(null);

  // State: Quick Record Payment Modal
  const [isPaymentModalOpen, setIsPaymentModalOpen] = useState<boolean>(false);
  const [paymentTargetInvoice, setPaymentTargetInvoice] = useState<SupplierInvoice | null>(null);
  const [paymentAmount, setPaymentAmount] = useState<number>(0);
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>('Bank Transfer');
  const [paymentRefNumber, setPaymentRefNumber] = useState<string>('');
  const [paymentDate, setPaymentDate] = useState<string>(new Date().toISOString().split('T')[0]);
  const [paymentNotes, setPaymentNotes] = useState<string>('');
  const [isSubmittingPayment, setIsSubmittingPayment] = useState<boolean>(false);
  const [paymentError, setPaymentError] = useState<string | null>(null);

  // Permissions
  const viewPermission = canViewInvoices(currentUser);
  const managePermission = canManageInvoices(currentUser);
  const paymentPermission = canRecordPayment(currentUser);

  // Filter warehouse locations only (e.g. WH01)
  const warehouseLocations = useMemo(() => {
    return locations.filter((loc) => loc.type?.toLowerCase() === 'warehouse' || loc.id?.startsWith('WH'));
  }, [locations]);

  // Load Invoices
  const loadInvoices = useCallback(async () => {
    if (!viewPermission.allowed) {
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    try {
      const res = await api.getSupplierInvoices({
        warehouse_id: warehouseFilter !== 'all' ? warehouseFilter : undefined,
        payment_status: statusFilter !== 'all' ? statusFilter : undefined,
        search: searchQuery.trim() || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined
      });
      if (res.success) {
        setInvoices(res.invoices || []);
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to load supplier invoices');
    } finally {
      setIsLoading(false);
    }
  }, [viewPermission.allowed, warehouseFilter, statusFilter, searchQuery, startDate, endDate, showToast]);

  // Load active suppliers
  useEffect(() => {
    api.getSuppliers().then((res) => {
      if (res.success) {
        setSuppliers(res.suppliers || []);
      }
    }).catch(() => {});
  }, []);

  useEffect(() => {
    loadInvoices();
  }, [loadInvoices]);

  // Load candidate POs and Goods Receipts for creation modal
  const loadCandidates = useCallback(async () => {
    setIsLoadingCandidates(true);
    try {
      const whScope = currentUser?.role === 'Warehouse Manager' ? currentUser.facility_id : undefined;
      const res = await api.getInvoicingCandidates({
        supplier_id: createSupplierId || undefined,
        warehouse_id: whScope
      });
      if (res.success) {
        setCandidates(res.candidates || []);
      }
    } catch (err: any) {
      console.error('Failed to load candidate POs for invoicing:', err);
    } finally {
      setIsLoadingCandidates(false);
    }
  }, [createSupplierId, currentUser]);

  useEffect(() => {
    if (isCreateModalOpen) {
      loadCandidates();
    }
  }, [isCreateModalOpen, loadCandidates]);

  // Selected candidate PO
  const selectedCandidate = useMemo(() => {
    return candidates.find((c) => c.purchase_order.purchase_order_id === createPOId) || null;
  }, [candidates, createPOId]);

  // Handle PO selection in Create Invoice
  const handleSelectPO = (poId: string) => {
    setCreatePOId(poId);
    setCreateError(null);
    const cand = candidates.find((c) => c.purchase_order.purchase_order_id === poId);
    if (cand) {
      setCreateSupplierId(cand.purchase_order.supplier_id);
      // Select all associated GRs by default
      setCreateSelectedGRIds(cand.goods_receipts.map((g) => g.goods_receipt_id));
      // Pre-fill item quantities with remaining uninvoiced
      const initialQtys: { [sku: string]: number } = {};
      cand.purchase_order.items.forEach((it: any) => {
        initialQtys[it.sku] = it.uninvoiced_quantity || 0;
      });
      setCreateItemQuantities(initialQtys);

      // Estimate tax (18% GST standard)
      const sub = cand.purchase_order.items.reduce((sum: number, it: any) => {
        const q = it.uninvoiced_quantity || 0;
        const p = it.unit_price || 0;
        return sum + q * p;
      }, 0);
      setCreateTaxAmount(round(sub * 0.18));
      setCreateDiscountAmount(0);
    } else {
      setCreateSelectedGRIds([]);
      setCreateItemQuantities({});
      setCreateTaxAmount(0);
      setCreateDiscountAmount(0);
    }
  };

  const round = (num: number) => Math.round((num + Number.EPSILON) * 100) / 100;

  // Calculate live subtotal & total for Create Invoice
  const createCalculatedTotals = useMemo(() => {
    if (!selectedCandidate) return { subtotal: 0, total: 0 };
    let sub = 0;
    selectedCandidate.purchase_order.items.forEach((it: any) => {
      const q = createItemQuantities[it.sku] || 0;
      const p = it.unit_price || 0;
      sub += q * p;
    });
    sub = round(sub);
    const tax = Number(createTaxAmount) || 0;
    const disc = Number(createDiscountAmount) || 0;
    const tot = round(sub + tax - disc);
    return { subtotal: sub, total: Math.max(0, tot) };
  }, [selectedCandidate, createItemQuantities, createTaxAmount, createDiscountAmount]);

  // Submit Create Invoice
  const handleSubmitCreateInvoice = async () => {
    if (!selectedCandidate) {
      setCreateError('Please select a Purchase Order.');
      return;
    }
    if (!createInvoiceNumber.trim()) {
      setCreateError('Supplier Invoice Number is required.');
      return;
    }
    if (createSelectedGRIds.length === 0) {
      setCreateError('At least one Goods Receipt must be linked.');
      return;
    }

    const itemsPayload: { sku: string; quantity: number; unit_price?: number }[] = [];
    let hasPositive = false;

    for (const it of selectedCandidate.purchase_order.items as any[]) {
      const q = createItemQuantities[it.sku] || 0;
      const maxAvailable = it.uninvoiced_quantity || 0;

      if (q < 0) {
        setCreateError(`Quantity for SKU ${it.sku} cannot be negative.`);
        return;
      }
      if (q > maxAvailable) {
        setCreateError(`Quantity for SKU ${it.sku} (${q}) exceeds uninvoiced received quantity (${maxAvailable}).`);
        return;
      }
      if (q > 0) {
        hasPositive = true;
        itemsPayload.push({
          sku: it.sku,
          quantity: q,
          unit_price: it.unit_price
        });
      }
    }

    if (!hasPositive) {
      setCreateError('At least one item must have a quantity greater than zero.');
      return;
    }

    setIsSubmittingCreate(true);
    setCreateError(null);

    try {
      const payload: CreateSupplierInvoicePayload = {
        supplier_id: selectedCandidate.purchase_order.supplier_id,
        purchase_order_id: selectedCandidate.purchase_order.purchase_order_id,
        supplier_invoice_number: createInvoiceNumber.trim(),
        invoice_date: createInvoiceDate,
        due_date: createDueDate,
        goods_receipt_ids: createSelectedGRIds,
        items: itemsPayload,
        tax_amount: Number(createTaxAmount) || 0,
        discount_amount: Number(createDiscountAmount) || 0,
        notes: createNotes.trim() || undefined
      };

      const res = await api.createSupplierInvoice(payload);
      if (res.success) {
        showToast(`Supplier Invoice '${res.invoice.invoice_id}' created successfully!`);
        setIsCreateModalOpen(false);
        setCreatePOId('');
        setCreateInvoiceNumber('');
        setCreateNotes('');
        await loadInvoices();
      }
    } catch (err: any) {
      setCreateError(err.message || 'Failed to create supplier invoice.');
    } finally {
      setIsSubmittingCreate(false);
    }
  };

  // Open Record Payment Modal
  const handleOpenPaymentModal = (invoice: SupplierInvoice) => {
    setPaymentTargetInvoice(invoice);
    setPaymentAmount(invoice.outstanding_amount || 0);
    setPaymentMethod('Bank Transfer');
    setPaymentRefNumber('');
    setPaymentDate(new Date().toISOString().split('T')[0]);
    setPaymentNotes('');
    setPaymentError(null);
    setIsPaymentModalOpen(true);
  };

  // Submit Payment
  const handleSubmitPayment = async () => {
    if (!paymentTargetInvoice) return;
    const amt = Number(paymentAmount);
    if (isNaN(amt) || amt <= 0) {
      setPaymentError('Payment amount must be greater than zero.');
      return;
    }
    if (amt > paymentTargetInvoice.outstanding_amount) {
      setPaymentError(`Payment amount (₹${amt}) cannot exceed invoice balance (₹${paymentTargetInvoice.outstanding_amount}).`);
      return;
    }

    setIsSubmittingPayment(true);
    setPaymentError(null);

    try {
      const payload: CreateSupplierPaymentPayload = {
        invoice_id: paymentTargetInvoice.invoice_id,
        amount: amt,
        payment_method: paymentMethod,
        payment_date: paymentDate,
        reference_number: paymentRefNumber.trim() || undefined,
        notes: paymentNotes.trim() || undefined
      };

      const res = await api.createSupplierPayment(payload);
      if (res.success) {
        showToast(`Payment ${res.payment.payment_id} recorded! Invoice status updated to ${res.invoice.payment_status}.`);
        setIsPaymentModalOpen(false);
        setPaymentTargetInvoice(null);
        await loadInvoices();
        if (selectedInvoice && selectedInvoice.invoice_id === res.invoice.invoice_id) {
          // Refresh detail view
          const detailRes = await api.getSupplierInvoiceById(res.invoice.invoice_id);
          if (detailRes.success) setSelectedInvoice(detailRes.invoice);
        }
      }
    } catch (err: any) {
      setPaymentError(err.message || 'Failed to record payment.');
    } finally {
      setIsSubmittingPayment(false);
    }
  };

  // KPI Calculations
  const metrics = useMemo(() => {
    let totalInvoiced = 0;
    let totalPaid = 0;
    let totalOutstanding = 0;
    let overdueCount = 0;

    invoices.forEach((inv) => {
      totalInvoiced += inv.total_amount || 0;
      totalPaid += inv.paid_amount || 0;
      totalOutstanding += inv.outstanding_amount || 0;
      if (inv.payment_status === 'Overdue') overdueCount++;
    });

    return {
      totalInvoiced: round(totalInvoiced),
      totalPaid: round(totalPaid),
      totalOutstanding: round(totalOutstanding),
      overdueCount,
      invoicesCount: invoices.length
    };
  }, [invoices]);

  // Status Badge Helper
  const renderStatusBadge = (status: InvoicePaymentStatus) => {
    switch (status) {
      case 'Paid':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
            <CheckCircle2 className="w-3 h-3" />
            Paid
          </span>
        );
      case 'Partially Paid':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-semibold bg-sky-50 text-sky-700 border border-sky-200">
            <Clock className="w-3 h-3" />
            Partially Paid
          </span>
        );
      case 'Overdue':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-semibold bg-rose-50 text-rose-700 border border-rose-200 animate-pulse">
            <AlertTriangle className="w-3 h-3" />
            Overdue
          </span>
        );
      case 'Unpaid':
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-semibold bg-amber-50 text-amber-700 border border-amber-200">
            <Clock className="w-3 h-3" />
            Unpaid
          </span>
        );
    }
  };

  // Render Access Denied state if unauthorized
  if (!viewPermission.allowed) {
    return (
      <div className="flex flex-col items-center justify-center p-12 bg-white rounded-2xl border border-black/[0.08] shadow-sm max-w-xl mx-auto my-12 text-center">
        <ShieldAlert className="w-16 h-16 text-rose-500 mb-4" />
        <h2 className="text-xl font-bold text-slate-900 mb-2">Access Restricted</h2>
        <p className="text-sm text-slate-600 mb-6">{viewPermission.reason}</p>
        <div className="p-3 bg-amber-50 rounded-xl border border-amber-200 text-xs text-amber-800 text-left">
          <strong>Security Policy:</strong> Supplier Invoices & Payments are restricted to Platform Administrators and authorized Warehouse Managers.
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
            <span className="p-2 rounded-xl bg-violet-50 border border-violet-100/80 text-violet-600">
              <FileText className="w-5 h-5" />
            </span>
            <div>
              <h1 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
                Supplier Invoices
                <span className="text-[11px] font-normal px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                  E5.4 Active
                </span>
              </h1>
              <p className="text-xs text-slate-500">
                Track supplier bills linked to Purchase Orders & Goods Receipts, manage payment terms, and reconcile balances.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => loadInvoices()}
            disabled={isLoading}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium text-slate-600 bg-white border border-slate-200/80 hover:bg-slate-50 shadow-sm transition-all disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
            Refresh
          </button>

          {managePermission.allowed && (
            <button
              onClick={() => {
                setIsCreateModalOpen(true);
                loadCandidates();
              }}
              className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white bg-violet-600 hover:bg-violet-700 shadow-sm transition-all"
            >
              <Plus className="w-4 h-4" />
              Create Invoice
            </button>
          )}
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        {/* Total Invoiced */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">Total Invoiced</span>
            <Receipt className="w-4 h-4 text-violet-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-slate-900">₹{metrics.totalInvoiced.toLocaleString()}</span>
            <span className="text-xs text-slate-500">{metrics.invoicesCount} invoices</span>
          </div>
        </div>

        {/* Total Paid */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">Total Paid</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-emerald-700">₹{metrics.totalPaid.toLocaleString()}</span>
            <span className="text-xs text-slate-500">settled to suppliers</span>
          </div>
        </div>

        {/* Outstanding Balance */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">Outstanding Balance</span>
            <DollarSign className="w-4 h-4 text-amber-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-amber-700">₹{metrics.totalOutstanding.toLocaleString()}</span>
            <span className="text-xs text-slate-500">pending payment</span>
          </div>
        </div>

        {/* Overdue Invoices */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">Overdue Invoices</span>
            <AlertTriangle className="w-4 h-4 text-rose-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-rose-700">{metrics.overdueCount}</span>
            <span className="text-xs text-slate-500">due date passed</span>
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
            placeholder="Search Invoice #, PO ID, or Supplier..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3 py-1.5 text-xs rounded-xl bg-slate-50 border border-slate-200/80 focus:outline-none focus:ring-2 focus:ring-violet-500/20 focus:border-violet-500 transition-all"
          />
        </div>

        {/* Filters */}
        <div className="flex flex-wrap items-center gap-2 w-full md:w-auto">
          {/* Status Filter */}
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="text-xs bg-slate-50 border border-slate-200/80 rounded-xl px-2.5 py-1.5 text-slate-700 focus:outline-none focus:ring-2 focus:ring-violet-500/20"
          >
            <option value="all">All Payment Statuses</option>
            <option value="Unpaid">Unpaid</option>
            <option value="Partially Paid">Partially Paid</option>
            <option value="Paid">Paid</option>
            <option value="Overdue">Overdue</option>
          </select>

          {/* Warehouse Filter (Admin) */}
          {currentUser?.role === 'Admin' && (
            <select
              value={warehouseFilter}
              onChange={(e) => setWarehouseFilter(e.target.value)}
              className="text-xs bg-slate-50 border border-slate-200/80 rounded-xl px-2.5 py-1.5 text-slate-700 focus:outline-none focus:ring-2 focus:ring-violet-500/20"
            >
              <option value="all">All Warehouses</option>
              {warehouseLocations.map((wh) => (
                <option key={wh.id} value={wh.id}>
                  {wh.name} ({wh.id})
                </option>
              ))}
            </select>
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

      {/* Invoices Table */}
      <div className="bg-white rounded-2xl border border-black/[0.06] shadow-sm overflow-hidden">
        {isLoading ? (
          <div className="p-12 flex flex-col items-center justify-center text-slate-400">
            <Loader2 className="w-8 h-8 animate-spin text-violet-500 mb-2" />
            <p className="text-xs">Loading supplier invoices...</p>
          </div>
        ) : invoices.length === 0 ? (
          <div className="p-12 text-center">
            <FileText className="w-12 h-12 text-slate-300 mx-auto mb-3" />
            <p className="text-sm font-semibold text-slate-800">No supplier invoices found</p>
            <p className="text-xs text-slate-500 max-w-sm mx-auto mt-1">
              {searchQuery || statusFilter !== 'all' || warehouseFilter !== 'all' || startDate || endDate
                ? 'No invoices match the applied filter criteria.'
                : 'No supplier invoices have been recorded yet. Click "Create Invoice" to bill received Purchase Orders.'}
            </p>
            {managePermission.allowed && (
              <button
                onClick={() => {
                  setIsCreateModalOpen(true);
                  loadCandidates();
                }}
                className="mt-4 inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-violet-600 rounded-xl hover:bg-violet-700 transition-all shadow-sm"
              >
                <Plus className="w-3.5 h-3.5" />
                Record First Invoice
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-black/[0.04] text-slate-500 font-medium">
                <tr>
                  <th className="py-3 px-4">Invoice ID</th>
                  <th className="py-3 px-4">Supplier Invoice #</th>
                  <th className="py-3 px-4">Supplier</th>
                  <th className="py-3 px-4">PO & Warehouse</th>
                  <th className="py-3 px-4">Dates</th>
                  <th className="py-3 px-4 text-right">Total Amount</th>
                  <th className="py-3 px-4 text-right">Outstanding</th>
                  <th className="py-3 px-4 text-center">Payment Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-black/[0.03]">
                {invoices.map((inv) => (
                  <tr key={inv.invoice_id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3 px-4 font-mono font-semibold text-violet-700">
                      {inv.invoice_id}
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-800 font-medium">
                      {inv.supplier_invoice_number}
                    </td>
                    <td className="py-3 px-4">
                      <span className="font-semibold text-slate-800 block">{inv.supplier_name}</span>
                      <span className="text-[10px] text-slate-400 font-mono">{inv.supplier_id}</span>
                    </td>
                    <td className="py-3 px-4">
                      <span className="font-mono text-slate-700 block font-medium">{inv.purchase_order_id}</span>
                      <span className="text-[10px] text-slate-400">{inv.warehouse_name} ({inv.warehouse_id})</span>
                    </td>
                    <td className="py-3 px-4 text-slate-600 whitespace-nowrap">
                      <div>Inv: <span className="text-slate-800">{inv.invoice_date ? new Date(inv.invoice_date).toLocaleDateString() : '—'}</span></div>
                      <div className="text-[10px] text-slate-400">Due: <span className="font-medium text-slate-600">{inv.due_date ? new Date(inv.due_date).toLocaleDateString() : '—'}</span></div>
                    </td>
                    <td className="py-3 px-4 text-right font-bold text-slate-900">
                      ₹{inv.total_amount?.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                    </td>
                    <td className="py-3 px-4 text-right font-bold">
                      {inv.outstanding_amount > 0 ? (
                        <span className="text-amber-700">
                          ₹{inv.outstanding_amount?.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                        </span>
                      ) : (
                        <span className="text-emerald-700 font-semibold">₹0.00</span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-center">
                      {renderStatusBadge(inv.payment_status)}
                    </td>
                    <td className="py-3 px-4 text-right whitespace-nowrap space-x-1">
                      <button
                        onClick={async () => {
                          const res = await api.getSupplierInvoiceById(inv.invoice_id);
                          if (res.success) {
                            setSelectedInvoice(res.invoice);
                            setIsDetailModalOpen(true);
                          }
                        }}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-slate-600 hover:text-violet-600 hover:bg-violet-50 transition-all font-medium"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        Details
                      </button>

                      {paymentPermission.allowed && inv.outstanding_amount > 0 && (
                        <button
                          onClick={() => handleOpenPaymentModal(inv)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-violet-700 bg-violet-50 hover:bg-violet-100 transition-all font-semibold"
                        >
                          <CreditCard className="w-3.5 h-3.5" />
                          Pay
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

      {/* MODAL: Invoice Inspection Detail */}
      {isDetailModalOpen && selectedInvoice && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-fade-in">
          <div className="bg-white rounded-2xl border border-black/[0.08] shadow-2xl max-w-4xl w-full max-h-[92vh] flex flex-col overflow-hidden animate-scale-up">
            {/* Header */}
            <div className="p-4 border-b border-black/[0.06] flex items-center justify-between bg-slate-50/80">
              <div className="flex items-center gap-2">
                <span className="p-1.5 rounded-lg bg-violet-100 text-violet-700">
                  <FileText className="w-4 h-4" />
                </span>
                <div>
                  <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                    Invoice Details
                    <span className="font-mono text-violet-600">{selectedInvoice.invoice_id}</span>
                  </h3>
                  <p className="text-xs text-slate-500">
                    Supplier Bill #: <span className="font-mono font-medium text-slate-700">{selectedInvoice.supplier_invoice_number}</span>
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

            {/* Content */}
            <div className="p-6 overflow-y-auto space-y-6">
              {/* Summary Grid */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 p-4 bg-slate-50 rounded-xl border border-slate-200/60 text-xs">
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Supplier</span>
                  <span className="font-semibold text-slate-800">{selectedInvoice.supplier_name}</span>
                  <span className="text-slate-400 block text-[10px] font-mono">({selectedInvoice.supplier_id})</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Purchase Order</span>
                  <span className="font-mono font-semibold text-slate-800">{selectedInvoice.purchase_order_id}</span>
                  <span className="text-slate-400 block text-[10px]">{selectedInvoice.warehouse_name}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Billing Dates</span>
                  <span className="text-slate-800 font-medium">Inv: {new Date(selectedInvoice.invoice_date).toLocaleDateString()}</span>
                  <span className="text-slate-500 block text-[10px]">Due: {new Date(selectedInvoice.due_date).toLocaleDateString()}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Payment Status</span>
                  <div className="mt-0.5">{renderStatusBadge(selectedInvoice.payment_status)}</div>
                </div>
              </div>

              {/* Linked Goods Receipts */}
              <div>
                <span className="text-slate-400 block text-[10px] uppercase font-semibold mb-1">Linked Goods Receipts</span>
                <div className="flex flex-wrap gap-1.5">
                  {selectedInvoice.goods_receipt_ids?.map((gid) => (
                    <span key={gid} className="px-2 py-0.5 rounded-md bg-indigo-50 border border-indigo-200 text-indigo-700 font-mono text-[11px] font-semibold">
                      {gid}
                    </span>
                  ))}
                </div>
              </div>

              {/* Line items table */}
              <div>
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">Invoiced Line Items</h4>
                <div className="border border-black/[0.06] rounded-xl overflow-hidden">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 text-slate-500 font-medium border-b border-black/[0.04]">
                      <tr>
                        <th className="py-2 px-3">SKU</th>
                        <th className="py-2 px-3">Product Name</th>
                        <th className="py-2 px-3 text-right">Invoiced Qty</th>
                        <th className="py-2 px-3 text-right">Unit Price</th>
                        <th className="py-2 px-3 text-right">Line Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-black/[0.03]">
                      {selectedInvoice.items?.map((it, idx) => (
                        <tr key={idx}>
                          <td className="py-2 px-3 font-mono font-medium text-slate-900">{it.sku}</td>
                          <td className="py-2 px-3 text-slate-700">{it.product_name}</td>
                          <td className="py-2 px-3 text-right font-medium text-slate-800">{it.quantity}</td>
                          <td className="py-2 px-3 text-right text-slate-600">₹{it.unit_price?.toFixed(2)}</td>
                          <td className="py-2 px-3 text-right font-semibold text-slate-900">₹{it.line_total?.toFixed(2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Financial Totals Breakdown Card */}
              <div className="flex justify-end">
                <div className="w-72 bg-slate-50 p-4 rounded-xl border border-slate-200/80 space-y-1.5 text-xs">
                  <div className="flex justify-between text-slate-600">
                    <span>Subtotal:</span>
                    <span className="font-medium text-slate-800">₹{selectedInvoice.subtotal?.toFixed(2)}</span>
                  </div>
                  <div className="flex justify-between text-slate-600">
                    <span>Tax Amount:</span>
                    <span className="font-medium text-slate-800">+₹{selectedInvoice.tax_amount?.toFixed(2)}</span>
                  </div>
                  {selectedInvoice.discount_amount > 0 && (
                    <div className="flex justify-between text-emerald-700">
                      <span>Discount:</span>
                      <span className="font-medium">-₹{selectedInvoice.discount_amount?.toFixed(2)}</span>
                    </div>
                  )}
                  <div className="border-t border-slate-200 pt-1.5 flex justify-between font-bold text-slate-900 text-sm">
                    <span>Total Amount:</span>
                    <span>₹{selectedInvoice.total_amount?.toFixed(2)}</span>
                  </div>
                  <div className="flex justify-between text-emerald-700 font-semibold pt-1">
                    <span>Paid to Date:</span>
                    <span>₹{selectedInvoice.paid_amount?.toFixed(2)}</span>
                  </div>
                  <div className="flex justify-between text-amber-700 font-bold border-t border-slate-200/60 pt-1">
                    <span>Outstanding:</span>
                    <span>₹{selectedInvoice.outstanding_amount?.toFixed(2)}</span>
                  </div>
                </div>
              </div>

              {/* Payment History Section */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Payment History ({selectedInvoice.payments?.length || 0})
                  </h4>
                  {paymentPermission.allowed && selectedInvoice.outstanding_amount > 0 && (
                    <button
                      onClick={() => handleOpenPaymentModal(selectedInvoice)}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-violet-600 hover:text-violet-800"
                    >
                      <Plus className="w-3.5 h-3.5" />
                      Record New Payment
                    </button>
                  )}
                </div>

                {!selectedInvoice.payments || selectedInvoice.payments.length === 0 ? (
                  <div className="p-4 bg-slate-50 rounded-xl border border-dashed border-slate-200 text-center text-xs text-slate-500">
                    No payments recorded yet for this invoice.
                  </div>
                ) : (
                  <div className="border border-black/[0.06] rounded-xl overflow-hidden">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 text-slate-500 font-medium border-b border-black/[0.04]">
                        <tr>
                          <th className="py-2 px-3">Payment ID</th>
                          <th className="py-2 px-3">Date</th>
                          <th className="py-2 px-3">Method</th>
                          <th className="py-2 px-3">Reference #</th>
                          <th className="py-2 px-3 text-right">Amount</th>
                          <th className="py-2 px-3">Recorded By</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-black/[0.03]">
                        {selectedInvoice.payments.map((p) => (
                          <tr key={p.payment_id}>
                            <td className="py-2 px-3 font-mono font-medium text-emerald-700">{p.payment_id}</td>
                            <td className="py-2 px-3 text-slate-600">{p.payment_date}</td>
                            <td className="py-2 px-3 text-slate-700">{p.payment_method}</td>
                            <td className="py-2 px-3 font-mono text-slate-500">{p.reference_number || '—'}</td>
                            <td className="py-2 px-3 text-right font-bold text-emerald-700">₹{p.amount?.toFixed(2)}</td>
                            <td className="py-2 px-3 text-slate-500">{p.recorded_by_name || p.recorded_by}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>

            {/* Footer */}
            <div className="p-3 border-t border-black/[0.06] bg-slate-50 flex justify-between items-center">
              <div className="text-xs text-slate-500">
                Created by <span className="font-medium text-slate-700">{selectedInvoice.created_by_name}</span> on {new Date(selectedInvoice.created_at).toLocaleDateString()}
              </div>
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

      {/* MODAL: Create Supplier Invoice */}
      {isCreateModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-fade-in">
          <div className="bg-white rounded-2xl border border-black/[0.08] shadow-2xl max-w-4xl w-full max-h-[92vh] flex flex-col overflow-hidden animate-scale-up">
            <div className="p-4 border-b border-black/[0.06] flex items-center justify-between bg-slate-50/80">
              <div className="flex items-center gap-2">
                <span className="p-1.5 rounded-lg bg-violet-600 text-white shadow-sm">
                  <FileText className="w-4 h-4" />
                </span>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Create Supplier Invoice</h3>
                  <p className="text-xs text-slate-500">
                    Record supplier bill against physical goods received under an approved Purchase Order.
                  </p>
                </div>
              </div>
              <button
                onClick={() => setIsCreateModalOpen(false)}
                disabled={isSubmittingCreate}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-all disabled:opacity-50"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-6 overflow-y-auto space-y-5">
              {createError && (
                <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-500" />
                  <span>{createError}</span>
                </div>
              )}

              {/* Step 1: Select Eligible Purchase Order */}
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  1. Select Inwarded Purchase Order (with Uninvoiced Received Goods) *
                </label>
                {isLoadingCandidates ? (
                  <div className="p-3 bg-slate-50 rounded-xl text-xs text-slate-500 flex items-center gap-2">
                    <Loader2 className="w-4 h-4 animate-spin text-violet-500" />
                    Fetching candidate orders...
                  </div>
                ) : candidates.length === 0 ? (
                  <div className="p-4 bg-amber-50 rounded-xl border border-amber-200 text-xs text-amber-800">
                    <strong>No eligible purchase orders with received stock available.</strong> Invoices can only be created against purchase orders with confirmed goods receipts that have not already been fully invoiced.
                  </div>
                ) : (
                  <select
                    value={createPOId}
                    onChange={(e) => handleSelectPO(e.target.value)}
                    disabled={isSubmittingCreate}
                    className="w-full text-xs bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 focus:outline-none focus:ring-2 focus:ring-violet-500/20"
                  >
                    <option value="">-- Choose an eligible Purchase Order --</option>
                    {candidates.map((cand) => (
                      <option key={cand.purchase_order.purchase_order_id} value={cand.purchase_order.purchase_order_id}>
                        {cand.purchase_order.purchase_order_id} — {cand.purchase_order.supplier_name} ({cand.goods_receipts.length} Goods Receipts linked)
                      </option>
                    ))}
                  </select>
                )}
              </div>

              {selectedCandidate && (
                <>
                  {/* Step 2: Invoice Metadata Form */}
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 p-4 bg-violet-50/50 rounded-xl border border-violet-100 text-xs">
                    <div>
                      <label className="block text-slate-600 font-semibold mb-1">Supplier Invoice Number *</label>
                      <input
                        type="text"
                        placeholder="e.g. INV-RAY-2026-001"
                        value={createInvoiceNumber}
                        onChange={(e) => setCreateInvoiceNumber(e.target.value)}
                        disabled={isSubmittingCreate}
                        className="w-full p-2 rounded-lg border border-slate-200 bg-white font-mono text-xs focus:outline-none focus:ring-2 focus:ring-violet-400"
                      />
                    </div>
                    <div>
                      <label className="block text-slate-600 font-semibold mb-1">Invoice Date *</label>
                      <input
                        type="date"
                        value={createInvoiceDate}
                        onChange={(e) => setCreateInvoiceDate(e.target.value)}
                        disabled={isSubmittingCreate}
                        className="w-full p-2 rounded-lg border border-slate-200 bg-white text-xs focus:outline-none focus:ring-2 focus:ring-violet-400"
                      />
                    </div>
                    <div>
                      <label className="block text-slate-600 font-semibold mb-1">Payment Due Date *</label>
                      <input
                        type="date"
                        value={createDueDate}
                        onChange={(e) => setCreateDueDate(e.target.value)}
                        disabled={isSubmittingCreate}
                        className="w-full p-2 rounded-lg border border-slate-200 bg-white text-xs focus:outline-none focus:ring-2 focus:ring-violet-400"
                      />
                    </div>
                  </div>

                  {/* Step 3: Linked Goods Receipts */}
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      2. Linked Goods Receipts ({selectedCandidate.goods_receipts.length})
                    </label>
                    <div className="flex flex-wrap gap-2 p-3 bg-slate-50 rounded-xl border border-slate-200/60 text-xs">
                      {selectedCandidate.goods_receipts.map((gr) => (
                        <div key={gr.goods_receipt_id} className="flex items-center gap-1.5 px-2.5 py-1 bg-white border border-slate-200 rounded-lg shadow-2xs">
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                          <span className="font-mono font-semibold text-slate-800">{gr.goods_receipt_id}</span>
                          <span className="text-[10px] text-slate-500">({gr.total_received_quantity} units)</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Step 4: Line Items Table with Uninvoiced Quantities */}
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      3. Specify Invoiced Quantities
                    </label>
                    <div className="border border-black/[0.08] rounded-xl overflow-hidden">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-slate-50 text-slate-500 font-medium border-b border-black/[0.04]">
                          <tr>
                            <th className="py-2 px-3">SKU</th>
                            <th className="py-2 px-3">Product Name</th>
                            <th className="py-2 px-3 text-right">Received</th>
                            <th className="py-2 px-3 text-right">Prev. Invoiced</th>
                            <th className="py-2 px-3 text-right">Available to Invoice</th>
                            <th className="py-2 px-3 text-right w-32">Invoice Qty *</th>
                            <th className="py-2 px-3 text-right">Unit Price</th>
                            <th className="py-2 px-3 text-right">Line Total</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-black/[0.04]">
                          {selectedCandidate.purchase_order.items.map((it: any) => {
                            const avail = it.uninvoiced_quantity || 0;
                            const currentQty = createItemQuantities[it.sku] ?? 0;
                            const lineTot = round(currentQty * (it.unit_price || 0));

                            return (
                              <tr key={it.sku} className={avail === 0 ? 'bg-slate-50 opacity-60' : 'hover:bg-slate-50/50'}>
                                <td className="py-2 px-3 font-mono font-medium text-slate-900">{it.sku}</td>
                                <td className="py-2 px-3 text-slate-700">{it.product_name}</td>
                                <td className="py-2 px-3 text-right text-slate-600">{it.total_received_quantity || 0}</td>
                                <td className="py-2 px-3 text-right text-slate-500">{it.already_invoiced_quantity || 0}</td>
                                <td className="py-2 px-3 text-right font-bold text-slate-900">{avail}</td>
                                <td className="py-2 px-3 text-right">
                                  {avail === 0 ? (
                                    <span className="text-[11px] text-emerald-600 font-medium">✓ Fully Invoiced</span>
                                  ) : (
                                    <input
                                      type="number"
                                      min={0}
                                      max={avail}
                                      value={currentQty}
                                      onChange={(e) => {
                                        const v = parseInt(e.target.value, 10);
                                        setCreateItemQuantities((prev) => ({
                                          ...prev,
                                          [it.sku]: isNaN(v) ? 0 : v
                                        }));
                                      }}
                                      disabled={isSubmittingCreate}
                                      className={`w-24 text-right font-bold px-2 py-1 rounded-lg border text-xs focus:outline-none focus:ring-2 ${
                                        currentQty > avail
                                          ? 'border-rose-400 bg-rose-50 text-rose-700'
                                          : currentQty > 0
                                          ? 'border-violet-400 bg-violet-50/40 text-violet-700'
                                          : 'border-slate-200 bg-white'
                                      }`}
                                    />
                                  )}
                                </td>
                                <td className="py-2 px-3 text-right text-slate-600">₹{it.unit_price?.toFixed(2)}</td>
                                <td className="py-2 px-3 text-right font-semibold text-slate-900">₹{lineTot.toFixed(2)}</td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Step 5: Adjustments & Total Calculation */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">Invoice Notes (Optional)</label>
                      <textarea
                        rows={3}
                        placeholder="e.g. Terms Net 30, payment via RTGS..."
                        value={createNotes}
                        onChange={(e) => setCreateNotes(e.target.value)}
                        disabled={isSubmittingCreate}
                        className="w-full text-xs p-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:outline-none focus:ring-2 focus:ring-violet-400"
                      />
                    </div>
                    <div className="bg-slate-50 p-4 rounded-xl border border-slate-200/80 space-y-2 text-xs">
                      <div className="flex justify-between text-slate-600">
                        <span>Items Subtotal:</span>
                        <span className="font-semibold text-slate-800">₹{createCalculatedTotals.subtotal.toFixed(2)}</span>
                      </div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-slate-600">Tax (GST):</span>
                        <div className="flex items-center gap-1">
                          <span>+₹</span>
                          <input
                            type="number"
                            min={0}
                            step="0.01"
                            value={createTaxAmount}
                            onChange={(e) => setCreateTaxAmount(parseFloat(e.target.value) || 0)}
                            className="w-24 text-right px-2 py-0.5 rounded border border-slate-200 text-xs font-medium"
                          />
                        </div>
                      </div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-slate-600">Discount:</span>
                        <div className="flex items-center gap-1 text-emerald-700">
                          <span>-₹</span>
                          <input
                            type="number"
                            min={0}
                            step="0.01"
                            value={createDiscountAmount}
                            onChange={(e) => setCreateDiscountAmount(parseFloat(e.target.value) || 0)}
                            className="w-24 text-right px-2 py-0.5 rounded border border-slate-200 text-xs font-medium"
                          />
                        </div>
                      </div>
                      <div className="border-t border-slate-200 pt-2 flex justify-between font-bold text-slate-900 text-sm">
                        <span>Net Invoice Total:</span>
                        <span className="text-violet-700">₹{createCalculatedTotals.total.toFixed(2)}</span>
                      </div>
                    </div>
                  </div>
                </>
              )}
            </div>

            <div className="p-4 border-t border-black/[0.06] bg-slate-50 flex items-center justify-between">
              <div className="text-xs text-slate-500">
                {selectedCandidate && (
                  <span>
                    Net Payable Amount:{' '}
                    <strong className="text-violet-700">₹{createCalculatedTotals.total.toFixed(2)}</strong>
                  </span>
                )}
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setIsCreateModalOpen(false)}
                  disabled={isSubmittingCreate}
                  className="px-4 py-1.5 rounded-xl text-xs font-semibold text-slate-700 bg-white border border-slate-200 hover:bg-slate-100 transition-all disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleSubmitCreateInvoice}
                  disabled={isSubmittingCreate || !selectedCandidate}
                  className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white bg-violet-600 hover:bg-violet-700 transition-all shadow-sm disabled:opacity-50"
                >
                  {isSubmittingCreate ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      Creating Invoice...
                    </>
                  ) : (
                    <>
                      <FileText className="w-4 h-4" />
                      Save & Issue Invoice
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* MODAL: Quick Record Payment */}
      {isPaymentModalOpen && paymentTargetInvoice && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-fade-in">
          <div className="bg-white rounded-2xl border border-black/[0.08] shadow-2xl max-w-lg w-full flex flex-col overflow-hidden animate-scale-up">
            <div className="p-4 border-b border-black/[0.06] flex items-center justify-between bg-slate-50/80">
              <div className="flex items-center gap-2">
                <span className="p-1.5 rounded-lg bg-emerald-600 text-white shadow-sm">
                  <CreditCard className="w-4 h-4" />
                </span>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Record Supplier Payment</h3>
                  <p className="text-xs text-slate-500">
                    Settle invoice <span className="font-mono font-semibold">{paymentTargetInvoice.invoice_id}</span> ({paymentTargetInvoice.supplier_name})
                  </p>
                </div>
              </div>
              <button
                onClick={() => setIsPaymentModalOpen(false)}
                disabled={isSubmittingPayment}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-all disabled:opacity-50"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-6 space-y-4">
              {paymentError && (
                <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-500" />
                  <span>{paymentError}</span>
                </div>
              )}

              {/* Invoice balance info */}
              <div className="p-3 bg-slate-50 rounded-xl border border-slate-200/60 text-xs flex justify-between items-center">
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Total Invoiced</span>
                  <span className="font-semibold text-slate-800">₹{paymentTargetInvoice.total_amount?.toFixed(2)}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Already Paid</span>
                  <span className="font-semibold text-emerald-700">₹{paymentTargetInvoice.paid_amount?.toFixed(2)}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Remaining Due</span>
                  <span className="font-bold text-amber-700">₹{paymentTargetInvoice.outstanding_amount?.toFixed(2)}</span>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Payment Amount (₹) *</label>
                <input
                  type="number"
                  min={0.01}
                  step="0.01"
                  max={paymentTargetInvoice.outstanding_amount}
                  value={paymentAmount}
                  onChange={(e) => setPaymentAmount(parseFloat(e.target.value) || 0)}
                  disabled={isSubmittingPayment}
                  className="w-full p-2.5 rounded-xl border border-slate-200 text-sm font-bold text-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-400"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Payment Method *</label>
                  <select
                    value={paymentMethod}
                    onChange={(e) => setPaymentMethod(e.target.value as PaymentMethod)}
                    disabled={isSubmittingPayment}
                    className="w-full p-2 rounded-xl border border-slate-200 text-xs bg-slate-50 focus:outline-none focus:ring-2 focus:ring-emerald-400"
                  >
                    <option value="Bank Transfer">Bank Transfer (NEFT/RTGS)</option>
                    <option value="UPI">UPI</option>
                    <option value="Cheque">Cheque</option>
                    <option value="Cash">Cash</option>
                    <option value="Other">Other</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Payment Date *</label>
                  <input
                    type="date"
                    value={paymentDate}
                    onChange={(e) => setPaymentDate(e.target.value)}
                    disabled={isSubmittingPayment}
                    className="w-full p-2 rounded-xl border border-slate-200 text-xs bg-slate-50 focus:outline-none focus:ring-2 focus:ring-emerald-400"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Reference / UTR / Cheque Number</label>
                <input
                  type="text"
                  placeholder="e.g. UTR123456789 or Cheque #987654"
                  value={paymentRefNumber}
                  onChange={(e) => setPaymentRefNumber(e.target.value)}
                  disabled={isSubmittingPayment}
                  className="w-full p-2 rounded-xl border border-slate-200 font-mono text-xs bg-slate-50 focus:outline-none focus:ring-2 focus:ring-emerald-400"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Notes (Optional)</label>
                <textarea
                  rows={2}
                  placeholder="Payment remarks..."
                  value={paymentNotes}
                  onChange={(e) => setPaymentNotes(e.target.value)}
                  disabled={isSubmittingPayment}
                  className="w-full p-2 rounded-xl border border-slate-200 text-xs bg-slate-50 focus:outline-none focus:ring-2 focus:ring-emerald-400"
                />
              </div>

              <div className="p-3 bg-amber-50 rounded-xl border border-amber-200 text-[11px] text-amber-800">
                <strong>Accounting Record Notice:</strong> This action records a verified financial settlement in the internal ledger and updates invoice status. It does not trigger external bank API transactions.
              </div>
            </div>

            <div className="p-4 border-t border-black/[0.06] bg-slate-50 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setIsPaymentModalOpen(false)}
                disabled={isSubmittingPayment}
                className="px-4 py-1.5 rounded-xl text-xs font-semibold text-slate-700 bg-white border border-slate-200 hover:bg-slate-100 transition-all disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSubmitPayment}
                disabled={isSubmittingPayment}
                className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 transition-all shadow-sm disabled:opacity-50"
              >
                {isSubmittingPayment ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    Recording...
                  </>
                ) : (
                  <>
                    <CreditCard className="w-4 h-4" />
                    Confirm Payment (₹{paymentAmount.toFixed(2)})
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

