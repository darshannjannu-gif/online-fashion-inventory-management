import React from 'react';
import { Modal } from '../../modals/Modal';
import { Supplier, PurchaseOrder, GoodsReceipt } from '../../../types/inventory';
import { formatCurrencyINR, formatDateIN } from '../../../utils/formatters';
import { REASON_PRESETS } from './constants';
import { RotateCcw, AlertCircle, Loader2 } from 'lucide-react';

interface CreateReturnModalProps {
  isOpen: boolean;
  onClose: () => void;
  onNavigateSuppliers: () => void;
  suppliers: Supplier[];
  createSupplierId: string;
  createPOId: string;
  createGRID: string;
  availablePOs: PurchaseOrder[];
  availableGRs: GoodsReceipt[];
  selectedGR: GoodsReceipt | null;
  itemQuantities: { [sku: string]: number };
  setItemQuantities: React.Dispatch<React.SetStateAction<{ [sku: string]: number }>>;
  returnReason: string;
  setReturnReason: (val: string) => void;
  customReason: string;
  setCustomReason: (val: string) => void;
  returnNotes: string;
  setReturnNotes: (val: string) => void;
  isSubmittingCreate: boolean;
  createError: string | null;
  createCalculatedSummary: { totalQty: number; totalAmount: number; activeLines: number };
  onSelectSupplier: (supId: string) => void;
  onSelectPO: (poId: string) => void;
  onSelectGR: (grId: string) => void;
  onSubmit: () => void;
}

export const CreateReturnModal: React.FC<CreateReturnModalProps> = ({
  isOpen,
  onClose,
  onNavigateSuppliers,
  suppliers,
  createSupplierId,
  createPOId,
  createGRID,
  availablePOs,
  availableGRs,
  selectedGR,
  itemQuantities,
  setItemQuantities,
  returnReason,
  setReturnReason,
  customReason,
  setCustomReason,
  returnNotes,
  setReturnNotes,
  isSubmittingCreate,
  createError,
  createCalculatedSummary,
  onSelectSupplier,
  onSelectPO,
  onSelectGR,
  onSubmit
}) => {
  const activeSuppliers = suppliers.filter((s) => s.status === 'Active');

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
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
              onClick={onClose}
              className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-200/60 rounded-xl transition-colors cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={onSubmit}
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

        {activeSuppliers.length === 0 && (
          <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <AlertCircle className="w-4 h-4 text-amber-600 flex-shrink-0" />
              <span>No active suppliers registered. Please register an active supplier first.</span>
            </div>
            <button
              type="button"
              onClick={onNavigateSuppliers}
              className="px-2.5 py-1 bg-amber-600 hover:bg-amber-700 text-white font-semibold rounded-lg text-[11px] cursor-pointer"
            >
              Go to Suppliers Directory →
            </button>
          </div>
        )}

        {/* Step 1: Supplier & Order Selection */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              1. Select Active Supplier <span className="text-rose-500">*</span>
            </label>
            <select
              value={createSupplierId}
              onChange={(e) => onSelectSupplier(e.target.value)}
              className="w-full px-3 py-2 text-xs rounded-xl bg-slate-50 border border-black/[0.08] focus:outline-none focus:ring-2 focus:ring-slate-900/10 text-slate-800"
            >
              <option value="">— Select Supplier —</option>
              {activeSuppliers.map((sup) => (
                <option key={sup.supplier_id} value={sup.supplier_id}>
                  {sup.supplier_name} ({sup.supplier_id})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              2. Select Purchase Order <span className="text-rose-500">*</span>
            </label>
            <select
              value={createPOId}
              onChange={(e) => onSelectPO(e.target.value)}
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

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              3. Select Goods Receipt <span className="text-rose-500">*</span>
            </label>
            <select
              value={createGRID}
              onChange={(e) => onSelectGR(e.target.value)}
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
                  {formatDateIN(selectedGR.receipt_date)}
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
                          {formatCurrencyINR(item.unit_price || 0)}
                        </td>
                        <td className="py-2.5 px-3 text-right font-semibold text-slate-900 font-mono">
                          {formatCurrencyINR(lineTotal)}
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
                      {formatCurrencyINR(createCalculatedSummary.totalAmount)}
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
  );
};
