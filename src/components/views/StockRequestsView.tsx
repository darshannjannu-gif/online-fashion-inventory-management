import React, { useState } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { StockRequest } from '../../types/inventory';
import { NewRequestModal } from '../modals/NewRequestModal';
import {
  canCreateStockRequest,
  canApproveRequest,
  canRejectRequest,
  canDispatchTransfer,
  canReceiveTransfer
} from '../../utils/permissions';
import {
  Plus,
  CheckCircle,
  XCircle,
  X,
  Truck,
  Calendar,
  AlertCircle,
  ShieldCheck,
  CheckCircle2,
  Loader2,
  PackageCheck
} from 'lucide-react';

export const StockRequestsView: React.FC = () => {
  const {
    requests,
    locations,
    detailedInventory,
    isLoading,
    approveStockRequest,
    rejectStockRequest,
    dispatchStockRequest,
    receiveTransfer,
    currentUser,
    showToast
  } = useInventory();

  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [isNewModalOpen, setIsNewModalOpen] = useState<boolean>(false);

  // Modal interaction states
  const [activeActionModal, setActiveActionModal] = useState<
    'approve' | 'reject' | 'dispatch' | 'receive' | null
  >(null);
  const [selectedRequest, setSelectedRequest] = useState<StockRequest | null>(null);
  const [actionOperator, setActionOperator] = useState<string>('Warehouse Manager');
  const [actionReason, setActionReason] = useState<string>('');
  const [carrierName, setCarrierName] = useState<string>('Velox Fashion Express Logistics');
  const [trackingNumber, setTrackingNumber] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [modalError, setModalError] = useState<string | null>(null);

  const filteredRequests = requests.filter((r) => {
    return statusFilter === 'all' || r.status.toLowerCase() === statusFilter.toLowerCase();
  });

  const openAction = (
    type: 'approve' | 'reject' | 'dispatch' | 'receive',
    req: StockRequest
  ) => {
    setSelectedRequest(req);
    setActiveActionModal(type);
    setModalError(null);
    setIsSubmitting(false);

    if (type === 'approve') {
      setActionOperator('Warehouse Manager');
      setActionReason('');
    } else if (type === 'reject') {
      setActionOperator('Warehouse Manager');
      setActionReason('Insufficient allocation for this territory at this time.');
    } else if (type === 'dispatch') {
      setActionOperator('Warehouse Manager');
      setCarrierName('Velox Fashion Express Logistics');
      setTrackingNumber(`VLX-${req.requestNumber.replace('REQ', 'TRF')}-${Math.floor(100 + Math.random() * 900)}`);
    } else if (type === 'receive') {
      setActionOperator('Store Manager');
    }
  };

  const closeActionModal = () => {
    setActiveActionModal(null);
    setSelectedRequest(null);
    setModalError(null);
    setIsSubmitting(false);
  };

  // Submit Handler for Action Modals
  const handleModalSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRequest) return;
    setModalError(null);
    setIsSubmitting(true);

    if (activeActionModal === 'approve') {
      const res = await approveStockRequest(selectedRequest.requestNumber, {
        approvedBy: actionOperator,
        role: actionOperator,
        notes: actionReason
      });
      setIsSubmitting(false);
      if (res.success) closeActionModal();
      else setModalError(res.message);
    } else if (activeActionModal === 'reject') {
      if (!actionReason.trim()) {
        setModalError('A rejection reason is strictly required.');
        setIsSubmitting(false);
        return;
      }
      const res = await rejectStockRequest(selectedRequest.requestNumber, {
        reason: actionReason.trim(),
        rejectedBy: actionOperator,
        role: actionOperator
      });
      setIsSubmitting(false);
      if (res.success) closeActionModal();
      else setModalError(res.message);
    } else if (activeActionModal === 'dispatch') {
      const res = await dispatchStockRequest(selectedRequest.requestNumber, {
        dispatchedBy: actionOperator,
        carrier: carrierName,
        trackingNumber: trackingNumber,
        role: actionOperator
      });
      setIsSubmitting(false);
      if (res.success) closeActionModal();
      else setModalError(res.message);
    } else if (activeActionModal === 'receive') {
      const transferId = selectedRequest.transferId || selectedRequest.requestNumber.replace('REQ', 'TRF');
      const res = await receiveTransfer(transferId, {
        receivedBy: actionOperator,
        role: actionOperator
      });
      setIsSubmitting(false);
      if (res.success) closeActionModal();
      else setModalError(res.message);
    }
  };

  return (
    <div className="space-y-5 animate-mac-fade text-left">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900 flex items-center gap-2">
            <span>Retail Store Stock Requests</span>
            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200 font-mono">
              {requests.length} Requests in Atlas
            </span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Storefront replenishment orders between Central Warehouse (WH01) and retail stores in Hubli, Dharwad, and Belagavi.
          </p>
        </div>

        {(() => {
          const createPerm = canCreateStockRequest(currentUser);
          return (
            <button
              onClick={() => {
                if (createPerm.allowed) {
                  setIsNewModalOpen(true);
                } else {
                  showToast(createPerm.reason || 'Permission denied.');
                }
              }}
              disabled={!createPerm.allowed}
              className={`px-4 py-2 text-xs font-semibold rounded-xl shadow-sm transition-colors flex items-center gap-1.5 self-start md:self-auto ${
                createPerm.allowed
                  ? 'bg-slate-900 hover:bg-black text-white cursor-pointer'
                  : 'bg-slate-100 text-slate-400 border border-slate-200 cursor-not-allowed opacity-60'
              }`}
              title={createPerm.allowed ? 'Create replenishment request' : createPerm.reason}
            >
              <Plus className="w-3.5 h-3.5" />
              <span>New Stock Request</span>
            </button>
          );
        })()}
      </div>

      {/* Filter Tabs */}
      <div className="flex items-center gap-2 p-1.5 bg-slate-100 rounded-2xl w-fit flex-wrap">
        {[
          { id: 'all', label: 'All Orders' },
          { id: 'pending', label: 'Pending' },
          { id: 'approved', label: 'Approved' },
          { id: 'reserved', label: 'Reserved' },
          { id: 'dispatched', label: 'Dispatched' },
          { id: 'received', label: 'Received' },
          { id: 'rejected', label: 'Rejected' }
        ].map((tab) => {
          const isSelected = statusFilter === tab.id;
          const count =
            tab.id === 'all'
              ? requests.length
              : requests.filter((r) => r.status.toLowerCase() === tab.id).length;
          return (
            <button
              key={tab.id}
              onClick={() => setStatusFilter(tab.id)}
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

      {/* Requests Table */}
      <div className="rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm overflow-hidden">
        {isLoading ? (
          <div className="p-12 space-y-4">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="animate-pulse flex gap-4">
                <div className="h-4 bg-slate-100 rounded w-1/4"></div>
                <div className="h-4 bg-slate-100 rounded flex-1"></div>
                <div className="h-4 bg-slate-100 rounded flex-1"></div>
              </div>
            ))}
          </div>
        ) : filteredRequests.length === 0 ? (
          <div className="p-12 text-center text-slate-400 text-xs">
            No replenishment requests match the selected status filter.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50/80 border-b border-slate-200 text-slate-500 font-semibold uppercase tracking-wider text-[10px]">
                <tr>
                  <th className="py-3 px-4">Request ID & Date</th>
                  <th className="py-3 px-3">Route (From → To)</th>
                  <th className="py-3 px-3">SKU & Available</th>
                  <th className="py-3 px-3 text-center">Requested Qty</th>
                  <th className="py-3 px-3 text-center">Priority</th>
                  <th className="py-3 px-3 text-center">Status</th>
                  <th className="py-3 px-4 text-right">Workflow Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredRequests.map((req) => {
                  const statusLower = req.status.toLowerCase();
                  const priorityColor =
                    req.priority.toLowerCase() === 'urgent'
                      ? 'bg-rose-100 text-rose-700'
                      : req.priority.toLowerCase() === 'high'
                      ? 'bg-amber-100 text-amber-700'
                      : req.priority.toLowerCase() === 'normal'
                      ? 'bg-blue-100 text-blue-700'
                      : 'bg-slate-100 text-slate-600';

                  const statusColor =
                    statusLower === 'pending'
                      ? 'bg-amber-100 text-amber-800'
                      : statusLower === 'approved'
                      ? 'bg-sky-100 text-sky-800'
                      : statusLower === 'reserved'
                      ? 'bg-indigo-100 text-indigo-800'
                      : statusLower === 'dispatched'
                      ? 'bg-emerald-100 text-emerald-800'
                      : statusLower === 'received'
                      ? 'bg-teal-100 text-teal-800'
                      : 'bg-rose-100 text-rose-800';

                  return (
                    <tr key={req.id} className="hover:bg-slate-50/50 transition-colors">
                      <td className="py-3 px-4">
                        <div className="font-mono font-bold text-slate-900">
                          {req.requestNumber}
                        </div>
                        <div className="text-[11px] text-slate-400 flex items-center gap-1 mt-0.5">
                          <Calendar className="w-3 h-3" />
                          <span>{req.requestDate}</span>
                        </div>
                        {req.reason && (
                          <div className="text-[10px] text-slate-500 italic mt-0.5 max-w-[180px] truncate" title={req.reason}>
                            "{req.reason}"
                          </div>
                        )}
                      </td>

                      <td className="py-3 px-3">
                        <div className="font-semibold text-slate-800 flex items-center gap-1">
                          <span>{req.toLocationName || req.toLocationId}</span>
                        </div>
                        <div className="text-[10px] text-slate-400">
                          From: {req.fromLocationName || req.fromLocationId} • By: {req.requestedBy}
                        </div>
                      </td>

                      <td className="py-3 px-3">
                        <div className="font-semibold text-slate-900 font-mono">{req.sku}</div>
                        <div className="text-[10px] text-slate-500">
                          Available at request: <strong>{req.availableAtRequest ?? 'N/A'}</strong>
                        </div>
                      </td>

                      <td className="py-3 px-3 text-center">
                        <span className="font-bold font-mono text-xs bg-slate-100 px-2.5 py-1 rounded-md text-slate-800">
                          {req.quantity}
                        </span>
                      </td>

                      <td className="py-3 px-3 text-center">
                        <span
                          className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${priorityColor}`}
                        >
                          {req.priority}
                        </span>
                      </td>

                      <td className="py-3 px-3 text-center">
                        <span
                          className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${statusColor}`}
                        >
                          {req.status}
                        </span>
                      </td>

                      <td className="py-3 px-4 text-right">
                        <div className="flex items-center justify-end gap-1.5">
                          {statusLower === 'pending' && (() => {
                            const approvePerm = canApproveRequest(currentUser, req.fromLocationId);
                            const rejectPerm = canRejectRequest(currentUser, req.fromLocationId);
                            return (
                              <>
                                <button
                                  onClick={() => {
                                    if (approvePerm.allowed) openAction('approve', req);
                                    else showToast(approvePerm.reason || 'Permission denied.');
                                  }}
                                  disabled={!approvePerm.allowed}
                                  className={`px-2.5 py-1 text-xs font-semibold rounded-lg transition-colors flex items-center gap-1 ${
                                    approvePerm.allowed
                                      ? 'bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 cursor-pointer'
                                      : 'bg-slate-50 text-slate-300 border border-slate-100 cursor-not-allowed opacity-45'
                                  }`}
                                  title={approvePerm.allowed ? 'Approve and reserve stock' : approvePerm.reason}
                                >
                                  <CheckCircle className={`w-3 h-3 ${approvePerm.allowed ? 'text-emerald-600' : 'text-slate-300'}`} />
                                  <span>Approve</span>
                                </button>
                                <button
                                  onClick={() => {
                                    if (rejectPerm.allowed) openAction('reject', req);
                                    else showToast(rejectPerm.reason || 'Permission denied.');
                                  }}
                                  disabled={!rejectPerm.allowed}
                                  className={`px-2.5 py-1 text-xs font-semibold rounded-lg transition-colors flex items-center gap-1 ${
                                    rejectPerm.allowed
                                      ? 'bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 cursor-pointer'
                                      : 'bg-slate-50 text-slate-300 border border-slate-100 cursor-not-allowed opacity-45'
                                  }`}
                                  title={rejectPerm.allowed ? 'Reject request' : rejectPerm.reason}
                                >
                                  <XCircle className={`w-3 h-3 ${rejectPerm.allowed ? 'text-rose-600' : 'text-slate-300'}`} />
                                  <span>Reject</span>
                                </button>
                              </>
                            );
                          })()}

                          {(statusLower === 'approved' || statusLower === 'reserved') && (() => {
                            const dispatchPerm = canDispatchTransfer(currentUser, req.fromLocationId);
                            return (
                              <button
                                onClick={() => {
                                  if (dispatchPerm.allowed) openAction('dispatch', req);
                                  else showToast(dispatchPerm.reason || 'Permission denied.');
                                }}
                                disabled={!dispatchPerm.allowed}
                                className={`px-2.5 py-1 text-xs font-semibold rounded-lg transition-colors flex items-center gap-1 ${
                                  dispatchPerm.allowed
                                    ? 'bg-slate-900 hover:bg-black text-white cursor-pointer shadow-sm'
                                    : 'bg-slate-100 text-slate-300 border border-slate-200 cursor-not-allowed opacity-45'
                                }`}
                                title={dispatchPerm.allowed ? 'Dispatch transfer manifest' : dispatchPerm.reason}
                              >
                                <Truck className={`w-3 h-3 ${dispatchPerm.allowed ? 'text-white' : 'text-slate-300'}`} />
                                <span>Dispatch</span>
                              </button>
                            );
                          })()}

                          {statusLower === 'dispatched' && (() => {
                            const receivePerm = canReceiveTransfer(currentUser, req.toLocationId);
                            return (
                              <button
                                onClick={() => {
                                  if (receivePerm.allowed) openAction('receive', req);
                                  else showToast(receivePerm.reason || 'Permission denied.');
                                }}
                                disabled={!receivePerm.allowed}
                                className={`px-2.5 py-1 text-xs font-semibold rounded-lg transition-colors flex items-center gap-1 ${
                                  receivePerm.allowed
                                    ? 'bg-sky-50 hover:bg-sky-100 text-sky-700 border border-sky-200 cursor-pointer'
                                    : 'bg-slate-50 text-slate-300 border border-slate-100 cursor-not-allowed opacity-45'
                                }`}
                                title={receivePerm.allowed ? 'Confirm receipt at store' : receivePerm.reason}
                              >
                                <PackageCheck className={`w-3 h-3 ${receivePerm.allowed ? 'text-sky-600' : 'text-slate-300'}`} />
                                <span>Receive</span>
                              </button>
                            );
                          })()}

                          {statusLower === 'received' && (
                            <span className="text-[11px] text-emerald-700 font-bold flex items-center gap-1 bg-emerald-50 px-2 py-0.5 rounded-lg border border-emerald-200">
                              <CheckCircle2 className="w-3 h-3" />
                              <span>Stocked</span>
                            </span>
                          )}

                          {statusLower === 'rejected' && (
                            <span
                              className="text-[11px] text-rose-700 font-semibold flex items-center gap-1 bg-rose-50 px-2 py-0.5 rounded-lg border border-rose-200 cursor-help"
                              title={req.rejectionReason ? `Reason: ${req.rejectionReason}` : 'Request was rejected'}
                            >
                              <AlertCircle className="w-3 h-3" />
                              <span>Rejected</span>
                            </span>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Action Dialog Modal */}
      {activeActionModal && selectedRequest && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-mac-fade">
          <div className="w-full max-w-md bg-white rounded-3xl shadow-mac-pop border border-slate-200/80 overflow-hidden text-left">
            {/* Modal Header */}
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70">
              <div>
                <h3 className="text-base font-semibold text-slate-900 flex items-center gap-2">
                  {activeActionModal === 'approve' && (
                    <>
                      <CheckCircle className="w-4 h-4 text-emerald-600" />
                      <span>Approve & Reserve Stock</span>
                    </>
                  )}
                  {activeActionModal === 'reject' && (
                    <>
                      <XCircle className="w-4 h-4 text-rose-600" />
                      <span>Reject Stock Request</span>
                    </>
                  )}
                  {activeActionModal === 'dispatch' && (
                    <>
                      <Truck className="w-4 h-4 text-slate-900" />
                      <span>Dispatch Transfer Cargo</span>
                    </>
                  )}
                  {activeActionModal === 'receive' && (
                    <>
                      <PackageCheck className="w-4 h-4 text-sky-600" />
                      <span>Confirm Stock Receipt</span>
                    </>
                  )}
                </h3>
                <p className="text-xs text-slate-500 font-mono">
                  Request: {selectedRequest.requestNumber} • SKU: {selectedRequest.sku}
                </p>
              </div>
              <button
                onClick={closeActionModal}
                className="p-1.5 rounded-full text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Error Banner */}
            {modalError && (
              <div className="mx-6 mt-4 p-3 bg-rose-50 border border-rose-200 rounded-xl flex items-center gap-2 text-rose-700 text-xs">
                <AlertCircle className="w-4 h-4 flex-shrink-0" />
                <span>{modalError}</span>
              </div>
            )}

            {/* Form */}
            <form onSubmit={handleModalSubmit} className="p-6 space-y-4">
              {/* Request Summary Card */}
              <div className="p-3.5 bg-slate-50 rounded-2xl border border-slate-100 text-xs space-y-2">
                <div className="flex justify-between items-center text-slate-600">
                  <span>Routing Direction:</span>
                  <span className="font-semibold text-slate-900 font-mono">
                    {selectedRequest.fromLocationName || selectedRequest.fromLocationId} → {selectedRequest.toLocationName || selectedRequest.toLocationId}
                  </span>
                </div>
                <div className="flex justify-between items-center text-slate-600">
                  <span>Transfer Units:</span>
                  <span className="font-bold font-mono text-slate-900 bg-white px-2 py-0.5 rounded border border-slate-200">
                    {selectedRequest.quantity} units
                  </span>
                </div>
                {selectedRequest.reason && (
                  <div className="text-[11px] text-slate-500 pt-1 border-t border-slate-200/60">
                    <strong>Request Reason:</strong> {selectedRequest.reason}
                  </div>
                )}
              </div>

              {/* Conditional Form Inputs */}
              {activeActionModal === 'approve' && (
                <div className="space-y-3">
                  <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-xl text-xs flex items-center justify-between">
                    <div>
                      <span className="text-slate-400 block text-[10px] uppercase font-semibold">Authenticated Operator</span>
                      <span className="font-semibold text-slate-800">{currentUser?.full_name || currentUser?.username}</span>
                    </div>
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-200/70 text-slate-700">
                      {currentUser?.role} • {currentUser?.facility_id}
                    </span>
                  </div>
                  <div className="p-2.5 bg-emerald-50/70 border border-emerald-100 rounded-xl text-[11px] text-emerald-800 flex items-center gap-2">
                    <ShieldCheck className="w-4 h-4 text-emerald-600 flex-shrink-0" />
                    <span>
                      Approving will atomically verify available stock at source warehouse, reserve {selectedRequest.quantity} units, and log an audit transaction.
                    </span>
                  </div>
                </div>
              )}

              {activeActionModal === 'reject' && (
                <div className="space-y-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      Rejection Reason <span className="text-rose-500">*</span>
                    </label>
                    <textarea
                      rows={2}
                      value={actionReason}
                      onChange={(e) => setActionReason(e.target.value)}
                      placeholder="Specify why this replenishment order cannot be fulfilled..."
                      className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none resize-none"
                      required
                    />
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
                </div>
              )}

              {activeActionModal === 'dispatch' && (
                <div className="space-y-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      Freight Carrier Service
                    </label>
                    <input
                      type="text"
                      value={carrierName}
                      onChange={(e) => setCarrierName(e.target.value)}
                      className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      Tracking / Airway Bill (AWB)
                    </label>
                    <input
                      type="text"
                      value={trackingNumber}
                      onChange={(e) => setTrackingNumber(e.target.value)}
                      className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 font-mono focus:outline-none"
                    />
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
                  <div className="p-2.5 bg-slate-100 rounded-xl text-[11px] text-slate-600 flex items-center gap-2">
                    <Truck className="w-4 h-4 text-slate-700 flex-shrink-0" />
                    <span>
                      Dispatch will deduct {selectedRequest.quantity} units from {selectedRequest.fromLocationName || selectedRequest.fromLocationId} on-hand inventory and generate an active Transfer manifest.
                    </span>
                  </div>
                </div>
              )}

              {activeActionModal === 'receive' && (
                <div className="space-y-3">
                  <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-xl text-xs flex items-center justify-between">
                    <div>
                      <span className="text-slate-400 block text-[10px] uppercase font-semibold">Authenticated Operator</span>
                      <span className="font-semibold text-slate-800">{currentUser?.full_name || currentUser?.username}</span>
                    </div>
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-200/70 text-slate-700">
                      {currentUser?.role} • {currentUser?.facility_id}
                    </span>
                  </div>
                  <div className="p-2.5 bg-sky-50 border border-sky-100 rounded-xl text-[11px] text-sky-800 flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4 text-sky-600 flex-shrink-0" />
                    <span>
                      Receiving will increment on-hand stock at {selectedRequest.toLocationName || selectedRequest.toLocationId} by {selectedRequest.quantity} units and close the active reservation.
                    </span>
                  </div>
                </div>
              )}

              {/* Actions Footer */}
              <div className="pt-3 border-t border-slate-100 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={closeActionModal}
                  disabled={isSubmitting}
                  className="px-4 py-2 text-xs font-medium text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded-xl transition-colors disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className={`px-5 py-2 text-xs font-semibold text-white rounded-xl transition-colors shadow-sm flex items-center gap-1.5 disabled:opacity-50 cursor-pointer ${
                    activeActionModal === 'reject'
                      ? 'bg-rose-600 hover:bg-rose-700'
                      : activeActionModal === 'approve'
                      ? 'bg-emerald-600 hover:bg-emerald-700'
                      : 'bg-slate-900 hover:bg-black'
                  }`}
                >
                  {isSubmitting ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      <span>Processing...</span>
                    </>
                  ) : activeActionModal === 'approve' ? (
                    <>
                      <CheckCircle className="w-3.5 h-3.5" />
                      <span>Confirm & Reserve</span>
                    </>
                  ) : activeActionModal === 'reject' ? (
                    <>
                      <XCircle className="w-3.5 h-3.5" />
                      <span>Reject Request</span>
                    </>
                  ) : activeActionModal === 'dispatch' ? (
                    <>
                      <Truck className="w-3.5 h-3.5" />
                      <span>Dispatch Transfer</span>
                    </>
                  ) : (
                    <>
                      <PackageCheck className="w-3.5 h-3.5" />
                      <span>Confirm Receipt</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* New Request Modal */}
      <NewRequestModal
        isOpen={isNewModalOpen}
        onClose={() => setIsNewModalOpen(false)}
      />
    </div>
  );
};
