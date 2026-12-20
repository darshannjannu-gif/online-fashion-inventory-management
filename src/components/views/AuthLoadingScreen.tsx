import React from 'react';
import { Boxes, Loader2 } from 'lucide-react';

export const AuthLoadingScreen: React.FC = () => {
  return (
    <div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center p-4 font-sans text-center">
      <div className="w-full max-w-sm bg-white rounded-2xl shadow-sm border border-slate-200/80 p-8 space-y-5 animate-mac-fade">
        <div className="w-12 h-12 rounded-xl bg-slate-100 text-slate-900 flex items-center justify-center mx-auto">
          <Boxes className="w-6 h-6 text-slate-900" />
        </div>

        <div>
          <h2 className="text-lg font-bold text-slate-900 tracking-tight">
            Didoxx Inventory
          </h2>
          <div className="w-8 h-1 bg-indigo-600 rounded-full mx-auto mt-2" />
        </div>

        <div className="flex items-center justify-center gap-2 text-xs text-slate-500 pt-2 font-medium">
          <Loader2 className="w-4 h-4 animate-spin text-slate-900" />
          <span>Verifying session...</span>
        </div>
      </div>
    </div>
  );
};
