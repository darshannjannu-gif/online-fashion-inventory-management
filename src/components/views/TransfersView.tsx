import React, { useState } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { StockTransfer } from '../../types/inventory';
import { NewTransferModal } from '../modals/NewTransferModal';
import { canReceiveTransfer } from '../../utils/permissions';
import {
  Plus,
  CheckCircle2,
  ShieldCheck,
  PackageCheck,
  X,
  AlertCircle,
  Loader2,
  Calendar
} from 'lucide-react';

export const TransfersView: React.FC = () => {
  const {
    transfers,
    locations,
    isLoading,
    receiveTransfer,
    currentUser,
    showToast
  } = useInventory();

  const [filterStatus, setFilterStatus] = useState<string>('all');
  const [isNewTransferModalOpen, setIsNewTransferModalOpen] = useState<boolean>(false);

  // Receipt Modal State
  const [receivingTransfer, setReceivingTransfer] = useState<StockTransfer | null>(null);
  const [receiptOperator, setReceiptOperator] = useState<string>('Store Manager');
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [receiptError, setReceiptError] = useState<string | null>(null);

  const getLocation = (id: string) => {
    return locations.find((l) => l.id === id);
  };

  const filteredTransfers = transfers.filter((t) => {
    return filterStatus === 'all' || t.status.toLowerCase() === filterStatus.toLowerCase();
  });

  const handleOpenReceipt = (transfer: StockTransfer) => {
    setReceivingTransfer(transfer);
    setReceiptOperator('Store Manager');
    setReceiptError(null);
    setIsSubmitting(false);
  };

  const handleConfirmReceipt = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!receivingTransfer) return;

    setIsSubmitting(true);
    setReceiptError(null);

    const result = await receiveTransfer(receivingTransfer.transferNumber, {
      receivedBy: receiptOperator,
      role: receiptOperator
    });

    setIsSubmitting(false);
    if (result.success) {
      setReceivingTransfer(null);
    } else {
      setReceiptError(result.message);
    }
  };

  return (
    <div className="space-y-5 animate-mac-fade text-left">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900 flex items-center gap-2">
            <span>Logistics & Inter-Facility Transfers</span>
            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200 font-mono">
              {transfers.length} Transfers in Atlas
            </span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Inter-facility freight between Central Warehouse (WH01) and Stores in Hubli, Dharwad, and Belagavi.
          </p>
        </div>

        <button
          onClick={() => setIsNewTransferModalOpen(true)}
          className="px-4 py-2 bg-slate-900 hover:bg-black text-white text-xs font-semibold rounded-xl shadow-sm transition-colors flex items-center gap-1.5 self-start md:self-auto cursor-pointer"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>New Transfer Manifest</span>
        </button>
      </div>

      {/* Filter Tabs */}
      <div className="flex items-center gap-2 p-1.5 bg-slate-100 rounded-2xl w-fit">
        {[
          { id: 'all', label: 'All Transfers' },
          { id: 'dispatched', label: 'Dispatched (In Transit)' },
          { id: 'received', label: 'Received' }
        ].map((tab) => {
          const isSelected = filterStatus === tab.id;
          const count =
            tab.id === 'all'
              ? transfers.length
              : transfers.filter((t) => t.status.toLowerCase() === tab.id).length;
          return (
            <button
              key={tab.id}
              onClick={() => setFilterStatus(tab.id)}
              className={`px-3 py-1.5 text-xs rounded-xl font-medium transition-all ${
                isSelected
                  ? 'bg-white text-slate-900 shadow-sm font-semibold'
                  : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              {tab.label} <span className="text-[10px] opacity-70">({count})</span>
            </button>
          );
        })}
      </div>

      {/* Transfer Cards List */}
      <div className="space-y-4">
        {isLoading ? (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
              <div key={i} className="p-5 rounded-2xl bg-white border border-slate-200 animate-pulse space-y-3">
                <div className="h-4 bg-slate-100 rounded w-1/4"></div>
                <div className="h-6 bg-slate-100 rounded w-3/4"></div>
              </div>
            ))}
          </div>
        ) : filteredTransfers.length === 0 ? (
          <div className="p-12 text-center bg-white rounded-2xl border border-slate-200 text-slate-400 text-xs">
            No transfer manifests found in this category.
          </div>
        ) : (
          filteredTransfers.map((item) => {
            const origin = getLocation(item.originLocationId);
            const destination = getLocation(item.destinationLocationId);
            const isReceived = item.status.toLowerCase() === 'received';

            return (
              <div
                key={item.id}
                className="p-5 rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm hover:shadow-mac-card transition-all"
              >
                {/* Top Info Header */}
                <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-4 border-b border-slate-100 gap-2">
                  <div className="flex items-center gap-3">
                    <span className="font-mono font-bold text-xs bg-slate-100 px-2.5 py-1 rounded-lg text-slate-900">
                      {item.transferNumber}
                    </span>
                    <span className="text-xs text-slate-500 font-mono">
                      Linked Request: <strong className="text-slate-800">{item.id.replace('TRF', 'REQ')}</strong>
                    </span>
                    {item.trackingNumber && (
                      <span className="text-[11px] text-slate-400 font-mono hidden md:inline">
                        AWB: {item.trackingNumber}
                      </span>
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    <span
                      className={`text-[10px] font-bold uppercase px-2.5 py-0.5 rounded-full ${
                        isReceived ? 'bg-emerald-100 text-emerald-800' : 'bg-sky-100 text-sky-800'
                      }`}
                    >
                      {item.status}
                    </span>
                  </div>
                </div>

                {/* Origin to Destination Route & Product Details */}
                <div className="py-4 grid grid-cols-1 md:grid-cols-3 gap-4 items-center">
                  {/* Origin */}
                  <div className="p-3 rounded-xl bg-slate-50/80 border border-slate-100">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                      Origin Facility
                    </div>
                    <div className="font-bold text-xs text-slate-900 mt-1">
                      {origin ? origin.name : item.originLocationId}
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {origin ? origin.city : ''}
                    </div>
                    <div className="text-[10px] text-slate-400 mt-1 flex items-center gap-1">
                      <Calendar className="w-3 h-3" />
                      <span>Dispatched: {item.departureDate}</span>
                    </div>
                  </div>

                  {/* Transfer Item Banner */}
                  <div className="p-3 rounded-xl bg-slate-900 text-white text-center flex flex-col justify-center">
                    <div className="text-[10px] uppercase font-bold tracking-wider text-slate-400">
                      Manifest Cargo
                    </div>
                    <div className="font-bold text-sm text-white mt-1">
                      {item.quantity} Units
                    </div>
                    <div className="text-xs text-slate-300 font-mono mt-0.5">
                      SKU: {item.sku}
                    </div>
                  </div>

                  {/* Destination */}
                  <div className="p-3 rounded-xl bg-slate-50/80 border border-slate-100">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                      Destination Facility
                    </div>
                    <div className="font-bold text-xs text-slate-900 mt-1">
                      {destination ? destination.name : item.destinationLocationId}
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {destination ? destination.city : ''}
                    </div>
                    <div className="text-[10px] text-slate-400 mt-1 flex items-center gap-1">
                      <Calendar className="w-3 h-3" />
                      <span>Received: {item.receiveDate || 'In Transit'}</span>
                    </div>
                  </div>
                </div>

                {/* Actions Footer */}
                <div className="mt-3 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                  <div className="flex items-center gap-1.5 text-slate-500 text-[11px]">
                    <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
                    <span>Carrier: {item.carrier || 'Velox Fashion Express'}</span>
                  </div>

                  <div>
                    {isReceived ? (
                      <span className="text-emerald-700 font-bold flex items-center gap-1 bg-emerald-50 px-2.5 py-1 rounded-lg border border-emerald-200">
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>Stock Received & Shelved</span>
                      </span>
                    ) : (() => {
                      const receivePerm = canReceiveTransfer(currentUser, item.destinationLocationId);
                      return (
                        <button
                          onClick={() => {
                            if (receivePerm.allowed) {
                              handleOpenReceipt(item);
                            } else {
                              showToast(receivePerm.reason || 'Permission denied.');
                            }
                          }}
                          disabled={!receivePerm.allowed}
                          className={`px-3 py-1.5 font-semibold rounded-lg text-xs transition-colors flex items-center gap-1.5 shadow-sm ${
                            receivePerm.allowed
                              ? 'bg-slate-900 hover:bg-black text-white cursor-pointer'
                              : 'bg-slate-100 text-slate-300 border border-slate-200 cursor-not-allowed opacity-50'
                          }`}
                          title={receivePerm.allowed ? 'Confirm receipt at destination store' : receivePerm.reason}
                        >
                          <PackageCheck className={`w-3.5 h-3.5 ${receivePerm.allowed ? 'text-emerald-400' : 'text-slate-300'}`} />
                          <span>Confirm Receipt</span>
                        </button>
                      );
                    })()}
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Confirm Receipt Modal */}
      {receivingTransfer && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-mac-fade">
          <div className="w-full max-w-md bg-white rounded-3xl shadow-mac-pop border border-slate-200/80 overflow-hidden text-left">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70">
              <div>
                <h3 className="text-base font-semibold text-slate-900 flex items-center gap-2">
                  <PackageCheck className="w-4 h-4 text-emerald-600" />
                  <span>Confirm Inbound Stock Receipt</span>
                </h3>
                <p className="text-xs text-slate-500 font-mono">
                  Manifest: {receivingTransfer.transferNumber}
                </p>
              </div>
              <button
                onClick={() => setReceivingTransfer(null)}
                className="p-1.5 rounded-full text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {receiptError && (
              <div className="mx-6 mt-4 p-3 bg-rose-50 border border-rose-200 rounded-xl flex items-center gap-2 text-rose-700 text-xs">
                <AlertCircle className="w-4 h-4 flex-shrink-0" />
                <span>{receiptError}</span>
              </div>
            )}

            <form onSubmit={handleConfirmReceipt} className="p-6 space-y-4">
              <div className="p-3.5 bg-slate-50 rounded-2xl border border-slate-100 text-xs space-y-2">
                <div className="flex justify-between items-center text-slate-600">
                  <span>Manifest Cargo:</span>
                  <span className="font-bold text-slate-900 font-mono bg-white px-2 py-0.5 rounded border border-slate-200">
                    {receivingTransfer.quantity} units • {receivingTransfer.sku}
                  </span>
                </div>
                <div className="flex justify-between items-center text-slate-600">
                  <span>Destination Store:</span>
                  <span className="font-semibold text-slate-900">
                    {getLocation(receivingTransfer.destinationLocationId)?.name || receivingTransfer.destinationLocationId}
                  </span>
                </div>
              </div>

              <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-xl text-xs flex items-center justify-between">
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Authenticated Operator</span>
                  <span className="font-semibold text-slate-800">{currentUser?.full_name || currentUser?.username}</span>
                </div>
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-200/70 text-slate-700">
                  {currentUser?.role} • {currentUser?.facility_id}
                </span>
              </div>

              <div className="p-3 bg-emerald-50/70 border border-emerald-100 rounded-xl text-[11px] text-emerald-800 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
                <span>
                  Confirming will increment destination store inventory by {receivingTransfer.quantity} units, release the Central Warehouse reservation, and log a "Transfer In" audit ledger entry.
                </span>
              </div>

              <div className="pt-3 border-t border-slate-100 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setReceivingTransfer(null)}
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
                      <span>Receiving...</span>
                    </>
                  ) : (
                    <>
                      <PackageCheck className="w-3.5 h-3.5 text-emerald-400" />
                      <span>Confirm & Shelve Stock</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* New Transfer Manifest Modal */}
      <NewTransferModal
        isOpen={isNewTransferModalOpen}
        onClose={() => setIsNewTransferModalOpen(false)}
      />
    </div>
  );
};
