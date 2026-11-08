import React from 'react';
import { useInventory } from '../../context/InventoryContext';
import {
  MapPin,
  Package,
  ArrowRight,
  Database,
  Building2,
  Store,
  Warehouse
} from 'lucide-react';

export const LocationsView: React.FC = () => {
  const {
    locations,
    setSelectedLocationId,
    setActivePage,
    isLoading,
    showToast
  } = useInventory();

  const maxCapacityMap: Record<string, number> = {
    WH01: 30000,
    ST01: 6500,
    ST02: 6000,
    ST03: 6500
  };

  return (
    <div className="space-y-5 animate-mac-fade text-left">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900 flex items-center gap-2">
            <span>Warehouses & Retail Stores</span>
            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200">
              {locations.length} Facilities in Atlas
            </span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Network nodes in Karnataka region: Central Distribution (Bengaluru) and Retail Boutiques (Hubli, Dharwad, Belagavi).
          </p>
        </div>

        <div className="text-xs text-slate-500 font-medium">
          Total On-Hand Network Stock: <strong className="text-slate-800">{locations.reduce((acc, l) => acc + l.currentStock, 0).toLocaleString()} Units</strong>
        </div>
      </div>

      {/* Facilities Cards Grid */}
      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-5">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="p-5 rounded-2xl bg-white border border-slate-200 animate-pulse space-y-3">
              <div className="h-4 bg-slate-100 rounded w-1/3"></div>
              <div className="h-6 bg-slate-100 rounded w-2/3"></div>
            </div>
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-2 gap-5">
          {locations.map((loc) => {
            const isWarehouse = loc.type.toLowerCase() === 'warehouse';
            const cap = maxCapacityMap[loc.id] || 10000;
            const utilization = Math.min(Math.round((loc.currentStock / cap) * 100), 100);

            const Icon = isWarehouse ? Warehouse : Store;

            return (
              <div
                key={loc.id}
                className="p-5 rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm hover:shadow-mac-card transition-all flex flex-col justify-between"
              >
                <div>
                  {/* Header: Facility type badge & status */}
                  <div className="flex items-center justify-between">
                    <span
                      className={`text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full ${
                        isWarehouse
                          ? 'bg-purple-100 text-purple-800'
                          : 'bg-indigo-100 text-indigo-800'
                      }`}
                    >
                      {loc.type}
                    </span>
                    <span className="flex items-center gap-1 text-[11px] font-semibold text-emerald-600 bg-emerald-50 px-2 py-0.5 rounded-full">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                      <span>Active Node</span>
                    </span>
                  </div>

                  {/* Facility Name & Code */}
                  <div className="mt-3 flex items-start gap-3">
                    <div className="w-10 h-10 rounded-xl bg-slate-100 flex items-center justify-center text-slate-700 flex-shrink-0">
                      <Icon className="w-5 h-5" />
                    </div>
                    <div>
                      <h3 className="text-base font-bold text-slate-900 leading-snug">
                        {loc.name}
                      </h3>
                      <div className="flex items-center gap-2 mt-0.5 text-xs text-slate-500 font-mono">
                        <span className="font-bold text-slate-800">[{loc.code}]</span>
                        <span>•</span>
                        <span className="text-slate-500 flex items-center gap-1">
                          <MapPin className="w-3 h-3 text-slate-400" />
                          {loc.city}, Karnataka
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Stock Metrics */}
                  <div className="mt-4 p-3.5 rounded-xl bg-slate-50 border border-slate-100">
                    <div className="flex items-center justify-between text-xs mb-1.5">
                      <span className="font-semibold text-slate-700">Storage Utilization</span>
                      <span className="font-mono font-bold text-slate-900">{utilization}%</span>
                    </div>
                    <div className="h-2 w-full bg-slate-200 rounded-full overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all duration-500 ${
                          utilization > 85
                            ? 'bg-rose-500'
                            : utilization > 60
                            ? 'bg-amber-500'
                            : 'bg-emerald-500'
                        }`}
                        style={{ width: `${utilization}%` }}
                      />
                    </div>
                    <div className="mt-2 flex items-center justify-between text-[11px] text-slate-500">
                      <span>On-Hand: <strong className="text-slate-800">{loc.currentStock.toLocaleString()}</strong> units</span>
                      <span>Target Cap: {cap.toLocaleString()}</span>
                    </div>
                  </div>

                  {/* Active SKUs summary */}
                  <div className="mt-3 flex items-center justify-between text-xs text-slate-500 px-1">
                    <span className="flex items-center gap-1.5">
                      <Package className="w-3.5 h-3.5 text-slate-400" />
                      <span>Active Fashion SKUs in Facility</span>
                    </span>
                    <span className="font-bold text-slate-800 font-mono">
                      {loc.activeSKUs || 327} / 335 SKUs
                    </span>
                  </div>
                </div>

                {/* Action Button: Filter Dashboard to this facility */}
                <div className="mt-5 pt-3 border-t border-slate-100">
                  <button
                    onClick={() => {
                      setSelectedLocationId(loc.id);
                      setActivePage('dashboard');
                      showToast(`Dashboard scoped to [${loc.code}] ${loc.name}`);
                    }}
                    className="w-full py-2 bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-semibold rounded-xl transition-colors flex items-center justify-center gap-1.5"
                  >
                    <span>Scope Dashboard to this Facility</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
