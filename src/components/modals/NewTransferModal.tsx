import React, { useState, useMemo } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { X, ArrowLeftRight, Truck, AlertCircle, Loader2, CheckCircle2 } from 'lucide-react';

interface NewTransferModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const NewTransferModal: React.FC<NewTransferModalProps> = ({ isOpen, onClose }) => {
  const { requests, dispatchStockRequest, setActivePage } = useInventory();

  // Find requests that are approved or reserved and waiting for dispatch
  const pendingDispatchRequests = useMemo(() => {
    return requests.filter(
      (r) => r.status.toLowerCase() === 'approved' || r.status.toLowerCase() === 'reserved'
    );
  }, [requests]);

  const [selectedRequestId, setSelectedRequestId] = useState<string>(
    pendingDispatchRequests[0]?.requestNumber || ''
  );
  const [carrier, setCarrier] = useState<string>('Velox Fashion Express Logistics');
  const [trackingNumber, setTrackingNumber] = useState<string>('');
  const [operator, setOperator] = useState<string>('Warehouse Manager');
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  React.useEffect(() => {
    if (isOpen) {
      if (pendingDispatchRequests.length > 0 && !selectedRequestId) {
        setSelectedRequestId(pendingDispatchRequests[0].requestNumber);
      }
      setTrackingNumber(`VLX-TRF-${Math.floor(1000 + Math.random() * 9000)}-IN`);
      setErrorMsg(null);
      setIsSubmitting(false);
    }
  }, [isOpen, pendingDispatchRequests, selectedRequestId]);

  if (!isOpen) return null;

  const currentRequest = pendingDispatchRequests.find(
    (r) => r.requestNumber === selectedRequestId
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRequestId) {
      setErrorMsg('Please select an approved stock request to dispatch.');
      return;
    }

    setIsSubmitting(true);
    setErrorMsg(null);

    const result = await dispatchStockRequest(selectedRequestId, {
      dispatchedBy: operator,
      carrier,
      trackingNumber,
      role: operator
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
      <div className="w-full max-w-md bg-white rounded-3xl shadow-mac-pop border border-slate-200/80 overflow-hidden text-left">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70">
          <div>
            <h3 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <ArrowLeftRight className="w-4 h-4 text-indigo-600" />
              <span>Initiate Stock Transfer Manifest</span>
            </h3>
            <p className="text-xs text-slate-500">
              Dispatch an approved store replenishment request from Central Warehouse.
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

        {pendingDispatchRequests.length === 0 ? (
          <div className="p-6 text-center space-y-4">
            <div className="w-12 h-12 rounded-2xl bg-slate-100 text-slate-500 flex items-center justify-center mx-auto">
              <Truck className="w-6 h-6" />
            </div>
            <div>
              <h4 className="text-sm font-semibold text-slate-900">No Approved Orders Pending Dispatch</h4>
              <p className="text-xs text-slate-500 mt-1">
                Inter-facility transfers are generated when a Warehouse Manager approves a Store Stock Request.
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                onClose();
                setActivePage('requests');
              }}
              className="px-4 py-2 bg-slate-900 text-white rounded-xl text-xs font-semibold hover:bg-black transition-colors"
            >
              Go to Stock Requests
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="p-6 space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Approved Replenishment Order
              </label>
              <select
                value={selectedRequestId}
                onChange={(e) => setSelectedRequestId(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-slate-900/10 font-mono"
              >
                {pendingDispatchRequests.map((r) => (
                  <option key={r.requestNumber} value={r.requestNumber}>
                    [{r.requestNumber}] {r.sku} • {r.quantity} units to {r.toLocationName || r.toLocationId}
                  </option>
                ))}
              </select>
            </div>

            {currentRequest && (
              <div className="p-3 bg-slate-50 rounded-2xl border border-slate-100 text-xs space-y-1.5">
                <div className="flex justify-between text-slate-600">
                  <span>Destination Store:</span>
                  <span className="font-semibold text-slate-900">
                    {currentRequest.toLocationName || currentRequest.toLocationId}
                  </span>
                </div>
                <div className="flex justify-between text-slate-600">
                  <span>Reserved Cargo:</span>
                  <span className="font-bold font-mono text-slate-900">
                    {currentRequest.quantity} units ({currentRequest.sku})
                  </span>
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Freight Carrier Service
              </label>
              <input
                type="text"
                value={carrier}
                onChange={(e) => setCarrier(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Airway Bill / Tracking Number
              </label>
              <input
                type="text"
                value={trackingNumber}
                onChange={(e) => setTrackingNumber(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 font-mono focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Warehouse Manager Role
              </label>
              <select
                value={operator}
                onChange={(e) => setOperator(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-slate-50 focus:outline-none font-medium"
              >
                <option value="Warehouse Manager">Warehouse Manager (Authorized)</option>
                <option value="Admin">Administrator</option>
              </select>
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
                className="px-5 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-black rounded-xl transition-colors shadow-sm flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
              >
                {isSubmitting ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>Dispatching...</span>
                  </>
                ) : (
                  <>
                    <Truck className="w-3.5 h-3.5" />
                    <span>Dispatch Freight</span>
                  </>
                )}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};
