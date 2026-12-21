import React from 'react';
import { createPortal } from 'react-dom';
import { SupplierReturnTracking } from '../../../types/inventory';
import { formatCurrencyINR, formatDateTimeIN } from '../../../utils/formatters';
import { ReturnStatusBadge } from './ReturnStatusBadge';
import { History, X, Loader2, Receipt, Clock, Info, Plus, Send, Check, Truck, Ban } from 'lucide-react';

interface ReturnTrackingDrawerProps {
  isOpen: boolean;
  isLoading: boolean;
  trackingData: SupplierReturnTracking | null;
  onClose: () => void;
}

export const ReturnTrackingDrawer: React.FC<ReturnTrackingDrawerProps> = ({
  isOpen,
  isLoading,
  trackingData,
  onClose
}) => {
  if (!isOpen) return null;

  return createPortal(
    <div
      className="fixed inset-0 z-[9999] flex justify-end bg-black/40 backdrop-blur-sm animate-modal-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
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
            onClick={onClose}
            className="text-slate-400 hover:text-slate-600 p-1.5 rounded-lg hover:bg-slate-100 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Drawer Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {isLoading || !trackingData ? (
            <div className="p-12 text-center text-slate-400 flex flex-col items-center justify-center gap-3">
              <Loader2 className="w-8 h-8 animate-spin text-slate-600" />
              <p className="text-xs font-medium text-slate-500">Loading audit history...</p>
            </div>
          ) : (
            <>
              <div className="p-4 rounded-xl bg-slate-50 border border-black/[0.06] space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-500 font-medium">Lifecycle Status:</span>
                  <ReturnStatusBadge status={trackingData.status} />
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
                    {formatCurrencyINR(trackingData.financial_totals.total_amount)}
                  </span>
                </div>
              </div>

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
                      {formatCurrencyINR(trackingData.credit_amount ?? trackingData.financial_totals.total_amount)}
                    </span>
                  </div>
                </div>
              )}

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
                            {formatCurrencyINR(it.line_total)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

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
                                {formatDateTimeIN(event.timestamp)}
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
  );
};
