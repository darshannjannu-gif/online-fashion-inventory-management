import React from 'react';
import { Modal } from '../../modals/Modal';
import { SupplierReturn } from '../../../types/inventory';
import { formatCurrencyINR } from '../../../utils/formatters';
import { Edit, AlertCircle, Loader2 } from 'lucide-react';

interface EditReturnModalProps {
  isOpen: boolean;
  editingReturn: SupplierReturn | null;
  editItemQuantities: { [sku: string]: number };
  setEditItemQuantities: React.Dispatch<React.SetStateAction<{ [sku: string]: number }>>;
  editReason: string;
  setEditReason: (val: string) => void;
  editNotes: string;
  setEditNotes: (val: string) => void;
  isSubmittingEdit: boolean;
  editError: string | null;
  onClose: () => void;
  onSubmit: () => void;
}

export const EditReturnModal: React.FC<EditReturnModalProps> = ({
  isOpen,
  editingReturn,
  editItemQuantities,
  setEditItemQuantities,
  editReason,
  setEditReason,
  editNotes,
  setEditNotes,
  isSubmittingEdit,
  editError,
  onClose,
  onSubmit
}) => {
  if (!editingReturn) return null;

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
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
            onClick={onClose}
            className="px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-200/60 rounded-xl transition-colors cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onSubmit}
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
                      {formatCurrencyINR(item.unit_price)}
                    </td>
                    <td className="py-2.5 px-3 text-right font-semibold text-slate-900 font-mono">
                      {formatCurrencyINR(lineTot)}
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
  );
};
