import React from 'react';
import { SupplierReturnStatus } from '../../../types/inventory';
import { Edit, Clock, CheckCircle2, Truck, XCircle, Ban } from 'lucide-react';

interface ReturnStatusBadgeProps {
  status: SupplierReturnStatus;
}

export const ReturnStatusBadge: React.FC<ReturnStatusBadgeProps> = ({ status }) => {
  switch (status) {
    case 'Draft':
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-700 border border-slate-200">
          <Edit className="w-3 h-3 text-slate-500" />
          Draft
        </span>
      );
    case 'Pending Approval':
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-amber-50 text-amber-700 border border-amber-200">
          <Clock className="w-3 h-3 text-amber-500" />
          Pending Approval
        </span>
      );
    case 'Approved':
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-sky-50 text-sky-700 border border-sky-200">
          <CheckCircle2 className="w-3 h-3 text-sky-500" />
          Approved
        </span>
      );
    case 'Dispatched':
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
          <Truck className="w-3 h-3 text-emerald-600" />
          Dispatched
        </span>
      );
    case 'Rejected':
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-rose-50 text-rose-700 border border-rose-200">
          <XCircle className="w-3 h-3 text-rose-500" />
          Rejected
        </span>
      );
    case 'Cancelled':
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-zinc-100 text-zinc-600 border border-zinc-200">
          <Ban className="w-3 h-3 text-zinc-400" />
          Cancelled
        </span>
      );
    default:
      return (
        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-gray-100 text-gray-700">
          {status}
        </span>
      );
  }
};
