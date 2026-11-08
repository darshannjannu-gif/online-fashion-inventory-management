import React, { useState, useMemo } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { X, RefreshCw, AlertTriangle, ShieldCheck, CheckCircle2 } from 'lucide-react';

interface AdjustStockModalProps {
  isOpen: boolean;
  onClose: () => void;
  defaultProductId?: string;
  defaultSku?: string;
  defaultLocationId?: string;
}

export const AdjustStockModal: React.FC<AdjustStockModalProps> = ({
  isOpen,
  onClose,
  defaultProductId,
  defaultSku,
  defaultLocationId
}) => {
  const { products, locations, detailedInventory, adjustStock } = useInventory();

  // Find initial SKU
  const initialSku = useMemo(() => {
    if (defaultSku) return defaultSku;
    if (defaultProductId) {
      const p = products.find((prod) => prod.id === defaultProductId || prod.sku === defaultProductId);
      if (p) return p.sku;
    }
    return products[0]?.sku || '';
  }, [defaultSku, defaultProductId, products]);

  const [selectedSku, setSelectedSku] = useState<string>(initialSku);
  const [locationId, setLocationId] = useState<string>(defaultLocationId || locations[0]?.id || 'WH01');
  const [adjustmentType, setAdjustmentType] = useState<'add' | 'remove'>('add');
  const [quantity, setQuantity] = useState<number>(5);
  const [reasonPreset, setReasonPreset] = useState<string>('Cycle Count Audit Variance');
  const [customReason, setCustomReason] = useState<string>('');
  const [performedBy, setPerformedBy] = useState<string>('Store Manager');
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [serverError, setServerError] = useState<string | null>(null);

  // Sync state if modal reopens with new props
  React.useEffect(() => {
    if (isOpen) {
      if (defaultSku) setSelectedSku(defaultSku);
      else if (defaultProductId) {
        const p = products.find((prod) => prod.id === defaultProductId || prod.sku === defaultProductId);
        if (p) setSelectedSku(p.sku);
      }
      if (defaultLocationId) setLocationId(defaultLocationId);
      setServerError(null);
      setIsSubmitting(false);
    }
  }, [isOpen, defaultSku, defaultProductId, defaultLocationId, products]);

  // Current selected item allocation
  const currentAllocation = useMemo(() => {
    return detailedInventory.find(
      (item) => item.sku === selectedSku && item.locationId === locationId
    );
  }, [detailedInventory, selectedSku, locationId]);

  const currentProduct = useMemo(() => {
    return products.find((p) => p.sku === selectedSku);
  }, [products, selectedSku]);

  const qoh = currentAllocation ? (currentAllocation.quantityOnHand ?? currentAllocation.quantity) : 0;
  const reserved = currentAllocation ? (currentAllocation.reservedQuantity ?? currentAllocation.reserved) : 0;
  const available = qoh - reserved;
  const reorder = currentAllocation?.reorderLevel ?? 12;

  const delta = adjustmentType === 'add' ? quantity : -quantity;
  const newQoh = qoh + delta;
  const newAvailable = newQoh - reserved;

  const effectiveReason = reasonPreset === 'Custom Reason...' ? customReason.trim() : reasonPreset;

  // Real-time validations
  const isNegativeStock = newQoh < 0;
  const isBelowReserved = newQoh < reserved;
  const isZeroDelta = quantity <= 0 || delta === 0;
  const isMissingReason = !effectiveReason;
  const hasValidationError = isNegativeStock || isBelowReserved || isZeroDelta || isMissingReason;

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setServerError(null);

    if (hasValidationError) return;

    setIsSubmitting(true);
    const result = await adjustStock(selectedSku, locationId, delta, effectiveReason, performedBy);
    setIsSubmitting(false);

    if (result.success) {
      onClose();
    } else {
      setServerError(result.message);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-mac-fade">
      <div className="w-full max-w-lg bg-white rounded-3xl shadow-mac-pop border border-slate-200/80 overflow-hidden text-left">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70">
          <div>
            <h3 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <RefreshCw className="w-4 h-4 text-slate-900" />
              <span>Controlled Stock Adjustment (E1)</span>
            </h3>
            <p className="text-xs text-slate-500">
              Atomic MongoDB adjustment with audit logging and reserved quantity protection.
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-full text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Server Error Alert */}
        {serverError && (
          <div className="mx-6 mt-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
            <div>
              <strong className="font-semibold">Backend Validation Rejected:</strong>
              <div className="mt-0.5">{serverError}</div>
            </div>
          </div>
        )}

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {/* SKU Selector */}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Fashion Style / SKU
              </label>
              <select
                value={selectedSku}
                onChange={(e) => setSelectedSku(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white focus:outline-none font-mono"
              >
                {products.map((p) => (
                  <option key={p.sku} value={p.sku}>
                    [{p.sku}] {p.name}
                  </option>
                ))}
              </select>
            </div>

            {/* Facility Selector */}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Facility / Location
              </label>
              <select
                value={locationId}
                onChange={(e) => setLocationId(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white focus:outline-none"
              >
                {locations.map((loc) => (
                  <option key={loc.id} value={loc.id}>
                    [{loc.code || loc.id}] {loc.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Current Stock Metrics Banner */}
          <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/80 grid grid-cols-4 gap-2 text-center text-xs">
            <div>
              <div className="text-[10px] text-slate-400 font-semibold uppercase">On-Hand</div>
              <div className="text-sm font-bold font-mono text-slate-900 mt-0.5">{qoh}</div>
            </div>
            <div>
              <div className="text-[10px] text-slate-400 font-semibold uppercase">Reserved</div>
              <div className="text-sm font-bold font-mono text-amber-700 mt-0.5">{reserved}</div>
            </div>
            <div>
              <div className="text-[10px] text-slate-400 font-semibold uppercase">Available</div>
              <div className="text-sm font-bold font-mono text-emerald-700 mt-0.5">{available}</div>
            </div>
            <div>
              <div className="text-[10px] text-slate-400 font-semibold uppercase">Reorder</div>
              <div className="text-sm font-bold font-mono text-slate-500 mt-0.5">{reorder}</div>
            </div>
          </div>

          {/* Adjustment Direction Toggle */}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Adjustment Operation
            </label>
            <div className="grid grid-cols-2 gap-2 bg-slate-100 p-1 rounded-xl">
              <button
                type="button"
                onClick={() => setAdjustmentType('add')}
                className={`py-2 text-xs font-semibold rounded-lg transition-all cursor-pointer ${
                  adjustmentType === 'add'
                    ? 'bg-white text-emerald-700 shadow-sm'
                    : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                + Inbound Restock / Surplus
              </button>
              <button
                type="button"
                onClick={() => setAdjustmentType('remove')}
                className={`py-2 text-xs font-semibold rounded-lg transition-all cursor-pointer ${
                  adjustmentType === 'remove'
                    ? 'bg-white text-rose-700 shadow-sm'
                    : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                - Outbound Write-Off / Loss
              </button>
            </div>
          </div>

          {/* Quantity & Result Preview */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Quantity Units
              </label>
              <input
                type="number"
                min="1"
                value={quantity}
                onChange={(e) => setQuantity(Math.max(1, parseInt(e.target.value) || 1))}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none font-mono"
              />
            </div>

            <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80 flex flex-col justify-center">
              <span className="text-[10px] text-slate-500 uppercase font-semibold">
                Updated Availability
              </span>
              <div className="flex items-center gap-2 mt-0.5">
                <span className="text-xs text-slate-400 line-through font-mono">
                  {available} avail
                </span>
                <span className={`text-xs font-bold font-mono ${newAvailable < 0 ? 'text-rose-600' : 'text-slate-900'}`}>
                  → {newAvailable} avail
                </span>
              </div>
            </div>
          </div>

          {/* Validation Warning Alert */}
          {isBelowReserved && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
              <div>
                <strong>Violation: Available stock cannot be negative.</strong>
                <p className="mt-0.5 text-[11px]">
                  This facility holds <strong>{reserved} reserved units</strong>. Deducting {quantity} units would leave only {newQoh} on hand, violating active reservations.
                </p>
              </div>
            </div>
          )}

          {isNegativeStock && !isBelowReserved && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
              <div>
                <strong>Violation: Stock on hand cannot be negative.</strong>
              </div>
            </div>
          )}

          {/* Audit Reason (Strictly Required) */}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1 flex items-center justify-between">
              <span>Audit Reason (Strictly Required)</span>
              <span className="text-[10px] text-slate-400 font-normal">Logged into chronologic audit ledger</span>
            </label>
            <select
              value={reasonPreset}
              onChange={(e) => setReasonPreset(e.target.value)}
              className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white focus:outline-none"
            >
              <option value="Cycle Count Audit Variance">Cycle Count Audit Variance</option>
              <option value="Fitting Room Damage / Defect Write-off">Fitting Room Damage / Defect Write-off</option>
              <option value="VIP Client Return & Restock">VIP Client Return & Restock</option>
              <option value="Unrecorded Supplier Shipment Receipt">Unrecorded Supplier Shipment Receipt</option>
              <option value="Visual Merchandising Sample Display">Visual Merchandising Sample Display</option>
              <option value="Damaged in Inter-Store Transit">Damaged in Inter-Store Transit</option>
              <option value="Custom Reason...">Custom Reason...</option>
            </select>
          </div>

          {reasonPreset === 'Custom Reason...' && (
            <div>
              <input
                type="text"
                value={customReason}
                onChange={(e) => setCustomReason(e.target.value)}
                placeholder="Enter specific audit reason..."
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none"
                autoFocus
              />
            </div>
          )}

          {/* Performed By Role */}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Authorized Operator / Role
            </label>
            <select
              value={performedBy}
              onChange={(e) => setPerformedBy(e.target.value)}
              className="w-full px-3 py-1.5 text-xs rounded-xl border border-slate-200 bg-white focus:outline-none"
            >
              <option value="Store Manager">Store Manager</option>
              <option value="Warehouse Manager">Warehouse Manager</option>
              <option value="Admin">Admin</option>
              <option value="Inventory Auditor">Inventory Auditor</option>
            </select>
          </div>

          {/* Modal Action Buttons */}
          <div className="pt-3 border-t border-slate-100 flex items-center justify-end gap-2">
            <button
              type="button"
              disabled={isSubmitting}
              onClick={onClose}
              className="px-4 py-2 text-xs font-medium text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded-xl transition-colors cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={hasValidationError || isSubmitting}
              className={`px-5 py-2 text-xs font-semibold rounded-xl transition-all shadow-sm flex items-center gap-1.5 ${
                hasValidationError || isSubmitting
                  ? 'bg-slate-200 text-slate-400 cursor-not-allowed'
                  : 'bg-slate-900 hover:bg-black text-white cursor-pointer'
              }`}
            >
              {isSubmitting ? (
                <>
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                  <span>Recording in Atlas...</span>
                </>
              ) : (
                <>
                  <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
                  <span>Apply Atomic Adjustment</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

