import React from 'react';
import { Modal } from '../../modals/Modal';
import { SupplierReturn } from '../../../types/inventory';
import { formatCurrencyINR } from '../../../utils/formatters';
import { Send, CheckCircle2, XCircle, Ban, Truck, AlertTriangle, Loader2 } from 'lucide-react';

interface ReturnActionModalsProps {
  actionReturn: SupplierReturn | null;
  actionError: string | null;
  isActionLoading: boolean;
  isSubmitModalOpen: boolean;
  isApproveModalOpen: boolean;
  isRejectModalOpen: boolean;
  isCancelModalOpen: boolean;
  isDispatchModalOpen: boolean;
  rejectionReason: string;
  setRejectionReason: (val: string) => void;
  cancellationReason: string;
  setCancellationReason: (val: string) => void;
  onCloseSubmit: () => void;
  onCloseApprove: () => void;
  onCloseReject: () => void;
  onCloseCancel: () => void;
  onCloseDispatch: () => void;
  onConfirmSubmit: () => void;
  onConfirmApprove: () => void;
  onConfirmReject: () => void;
  onConfirmCancel: () => void;
  onConfirmDispatch: () => void;
}

export const ReturnActionModals: React.FC<ReturnActionModalsProps> = ({
  actionReturn,
  actionError,
  isActionLoading,
  isSubmitModalOpen,
  isApproveModalOpen,
  isRejectModalOpen,
  isCancelModalOpen,
  isDispatchModalOpen,
  rejectionReason,
  setRejectionReason,
  cancellationReason,
  setCancellationReason,
  onCloseSubmit,
  onCloseApprove,
  onCloseReject,
  onCloseCancel,
  onCloseDispatch,
  onConfirmSubmit,
  onConfirmApprove,
  onConfirmReject,
  onConfirmCancel,
  onConfirmDispatch
}) => {
  if (!actionReturn) return null;

  const returnSubtitle = (
    <span>
      Return ID: <strong className="font-mono text-slate-700">{actionReturn.return_id}</strong>
    </span>
  );

  return (
    <>
      {/* SUBMIT FOR APPROVAL CONFIRMATION MODAL */}
      <Modal
        isOpen={isSubmitModalOpen}
        onClose={onCloseSubmit}
        maxWidth="max-w-md"
        icon={
          <div className="p-2 rounded-xl bg-indigo-50 text-indigo-600 inline-flex">
            <Send className="w-5 h-5" />
          </div>
        }
        title="Submit Return for Approval"
        subtitle={returnSubtitle}
        footer={
          <div className="flex items-center justify-end gap-2 w-full">
            <button
              type="button"
              onClick={onCloseSubmit}
              className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 rounded-xl cursor-pointer"
            >
              Back
            </button>
            <button
              type="button"
              onClick={onConfirmSubmit}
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
                {formatCurrencyINR(actionReturn.total_amount)}
              </span>
            </div>
          </div>
        </div>
      </Modal>

      {/* APPROVE RETURN MODAL */}
      <Modal
        isOpen={isApproveModalOpen}
        onClose={onCloseApprove}
        maxWidth="max-w-md"
        icon={
          <div className="p-2 rounded-xl bg-emerald-50 text-emerald-600 inline-flex">
            <CheckCircle2 className="w-5 h-5" />
          </div>
        }
        title="Approve Supplier Return"
        subtitle={returnSubtitle}
        footer={
          <div className="flex items-center justify-end gap-2 w-full">
            <button
              type="button"
              onClick={onCloseApprove}
              className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 rounded-xl cursor-pointer"
            >
              Back
            </button>
            <button
              type="button"
              onClick={onConfirmApprove}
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
                {formatCurrencyINR(actionReturn.total_amount)}
              </span>
            </div>
          </div>
        </div>
      </Modal>

      {/* REJECT RETURN MODAL */}
      <Modal
        isOpen={isRejectModalOpen}
        onClose={onCloseReject}
        maxWidth="max-w-md"
        icon={
          <div className="p-2 rounded-xl bg-rose-50 text-rose-600 inline-flex">
            <XCircle className="w-5 h-5" />
          </div>
        }
        title="Reject Supplier Return"
        subtitle={returnSubtitle}
        footer={
          <div className="flex items-center justify-end gap-2 w-full">
            <button
              type="button"
              onClick={onCloseReject}
              className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 rounded-xl cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={onConfirmReject}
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

      {/* CANCEL RETURN MODAL */}
      <Modal
        isOpen={isCancelModalOpen}
        onClose={onCloseCancel}
        maxWidth="max-w-md"
        icon={
          <div className="p-2 rounded-xl bg-zinc-100 text-zinc-600 inline-flex">
            <Ban className="w-5 h-5" />
          </div>
        }
        title="Cancel Draft Return"
        subtitle={returnSubtitle}
        footer={
          <div className="flex items-center justify-end gap-2 w-full">
            <button
              type="button"
              onClick={onCloseCancel}
              className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 rounded-xl cursor-pointer"
            >
              Back
            </button>
            <button
              type="button"
              onClick={onConfirmCancel}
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

      {/* DISPATCH CONFIRMATION MODAL (EXPLICIT WARNING) */}
      <Modal
        isOpen={isDispatchModalOpen}
        onClose={onCloseDispatch}
        maxWidth="max-w-lg"
        icon={
          <div className="p-2 rounded-xl bg-emerald-50 text-emerald-600 inline-flex">
            <Truck className="w-5 h-5" />
          </div>
        }
        title="Dispatch Supplier Return"
        subtitle={returnSubtitle}
        footer={
          <div className="flex items-center justify-end gap-2 w-full">
            <button
              type="button"
              onClick={onCloseDispatch}
              className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 rounded-xl cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={onConfirmDispatch}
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
    </>
  );
};
