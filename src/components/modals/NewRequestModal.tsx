import React, { useState, useMemo } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { X, GitPullRequest, Send, AlertCircle, Loader2 } from 'lucide-react';

interface NewRequestModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const NewRequestModal: React.FC<NewRequestModalProps> = ({ isOpen, onClose }) => {
  const { products, locations, detailedInventory, createStockRequest } = useInventory();

  const retailStores = useMemo(
    () => locations.filter((l) => l.type?.toLowerCase() !== 'warehouse'),
    [locations]
  );
  const warehouses = useMemo(
    () => locations.filter((l) => l.type?.toLowerCase() === 'warehouse'),
    [locations]
  );

  const [sourceWarehouseId, setSourceWarehouseId] = useState<string>(warehouses[0]?.id || 'WH01');
  const [destinationStoreId, setDestinationStoreId] = useState<string>(retailStores[0]?.id || 'ST01');
  const [selectedSku, setSelectedSku] = useState<string>(products[0]?.sku || '');
  const [quantity, setQuantity] = useState<number>(5);
  const [priority, setPriority] = useState<'Low' | 'Normal' | 'High' | 'Urgent'>('Normal');
  const [reason, setReason] = useState<string>('Boutique replenishment for high-velocity SKUs');
  const [requestedBy, setRequestedBy] = useState<string>('Store Manager');
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Sync initial state on modal open
  React.useEffect(() => {
    if (isOpen) {
      if (warehouses.length > 0 && !sourceWarehouseId) setSourceWarehouseId(warehouses[0].id);
      if (retailStores.length > 0 && !destinationStoreId) setDestinationStoreId(retailStores[0].id);
      if (products.length > 0 && !selectedSku) setSelectedSku(products[0].sku);
      setErrorMsg(null);
      setIsSubmitting(false);
    }
  }, [isOpen, warehouses, retailStores, products, sourceWarehouseId, destinationStoreId, selectedSku]);

  // Lookup available stock at source warehouse
  const sourceAllocation = useMemo(() => {
    return detailedInventory.find(
      (item) => item.sku === selectedSku && item.locationId === sourceWarehouseId
    );
  }, [detailedInventory, selectedSku, sourceWarehouseId]);

  const availableStockAtSource = sourceAllocation
    ? (sourceAllocation.availableQuantity ?? (sourceAllocation.quantity - sourceAllocation.reserved))
    : 0;

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    if (!selectedSku) {
      setErrorMsg('Please select a valid SKU.');
      return;
    }
    if (!sourceWarehouseId || !destinationStoreId) {
      setErrorMsg('Source warehouse and destination store are required.');
      return;
    }
    if (sourceWarehouseId === destinationStoreId) {
      setErrorMsg('Source warehouse and destination store cannot be identical.');
      return;
    }
    if (quantity <= 0) {
      setErrorMsg('Requested quantity must be a positive integer greater than zero.');
      return;
    }
    if (!reason.trim()) {
      setErrorMsg('Audit reason / business justification is strictly required.');
      return;
    }

    setIsSubmitting(true);
    const result = await createStockRequest({
      sku: selectedSku,
      fromLocationId: sourceWarehouseId,
      toLocationId: destinationStoreId,
      quantity,
      priority,
      reason: reason.trim(),
      requestedBy,
      role: 'Store Manager'
    });
    setIsSubmitting(false);

    if (result.success) {
      onClose();
    } else {
      setErrorMsg(result.message);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-mac-fade">
      <div className="w-full max-w-lg bg-white rounded-3xl shadow-mac-pop border border-slate-200/80 overflow-hidden text-left">
        {/* Title Bar */}
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70">
          <div>
            <h3 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <GitPullRequest className="w-4 h-4 text-indigo-600" />
              <span>Create Store Stock Request</span>
            </h3>
            <p className="text-xs text-slate-500">
              Store Manager submits formal replenishment order to Central Warehouse.
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-full text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {errorMsg && (
          <div className="mx-6 mt-4 p-3 bg-rose-50 border border-rose-200 rounded-xl flex items-center gap-2 text-rose-700 text-xs">
            <AlertCircle className="w-4 h-4 flex-shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Source Warehouse
              </label>
              <select
                value={sourceWarehouseId}
                onChange={(e) => setSourceWarehouseId(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-slate-900/10 font-medium"
              >
                {warehouses.map((loc) => (
                  <option key={loc.id} value={loc.id}>
                    {loc.name} ({loc.city})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Destination Store
              </label>
              <select
                value={destinationStoreId}
                onChange={(e) => setDestinationStoreId(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-slate-900/10 font-medium"
              >
                {retailStores.map((loc) => (
                  <option key={loc.id} value={loc.id}>
                    {loc.name} ({loc.city})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="block text-xs font-semibold text-slate-700">
                Garment / SKU
              </label>
              <span className="text-[11px] text-slate-500 font-mono">
                Available at warehouse: <strong className="text-slate-900 font-bold">{availableStockAtSource}</strong> units
              </span>
            </div>
            <select
              value={selectedSku}
              onChange={(e) => setSelectedSku(e.target.value)}
              className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-slate-900/10 font-mono"
            >
              {products.map((p) => (
                <option key={p.sku} value={p.sku}>
                  [{p.sku}] {p.name} ({p.sizes?.[0] || 'Std'})
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Requested Quantity Units
              </label>
              <input
                type="number"
                min="1"
                value={quantity}
                onChange={(e) => setQuantity(Math.max(1, parseInt(e.target.value) || 1))}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none focus:ring-2 focus:ring-slate-900/10 font-mono font-bold"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Operator Role
              </label>
              <select
                value={requestedBy}
                onChange={(e) => setRequestedBy(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-slate-50 focus:outline-none font-medium text-slate-700"
              >
                <option value="Store Manager">Store Manager (Authorized)</option>
                <option value="Admin">System Administrator</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Priority Urgency
            </label>
            <div className="grid grid-cols-4 gap-2">
              {(['Low', 'Normal', 'High', 'Urgent'] as const).map((p) => (
                <button
                  type="button"
                  key={p}
                  onClick={() => setPriority(p)}
                  className={`py-1.5 text-xs font-semibold rounded-xl border uppercase tracking-wider transition-all ${
                    priority === p
                      ? p === 'Urgent'
                        ? 'bg-rose-50 text-rose-700 border-rose-300 font-bold'
                        : p === 'High'
                        ? 'bg-amber-50 text-amber-700 border-amber-300 font-bold'
                        : 'bg-slate-900 text-white border-slate-900'
                      : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                  }`}
                >
                  {p}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Request Reason / Audit Justification <span className="text-rose-500">*</span>
            </label>
            <textarea
              rows={2}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="State the commercial or replenishment justification..."
              className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none focus:ring-2 focus:ring-slate-900/10 resize-none text-slate-800"
              required
            />
          </div>

          <div className="pt-3 border-t border-slate-100 flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-4 py-2 text-xs font-medium text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded-xl transition-colors disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="px-5 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-black rounded-xl transition-colors shadow-sm flex items-center gap-1.5 disabled:opacity-50"
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  <span>Submitting...</span>
                </>
              ) : (
                <>
                  <Send className="w-3.5 h-3.5" />
                  <span>Submit Request</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
