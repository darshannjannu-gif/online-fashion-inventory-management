import React from 'react';
import { useInventory } from '../../context/InventoryContext';
import {
  Search,
  Building2,
  Bell,
  Command,
  PanelLeftClose,
  PanelLeftOpen,
  Database,
  RefreshCw,
  Lock
} from 'lucide-react';

export const MacWindowHeader: React.FC = () => {
  const {
    selectedLocationId,
    setSelectedLocationId,
    locations,
    globalSearch,
    setGlobalSearch,
    metrics,
    isSidebarCollapsed,
    setIsSidebarCollapsed,
    isBackendConnected,
    isLoading,
    refreshData,
    showToast,
    currentUser,
    isAuthenticated,
    setIsAuthModalOpen
  } = useInventory();

  return (
    <header className="sticky top-0 z-30 h-14 border-b border-black/[0.07] bg-white/80 backdrop-blur-md px-4 flex items-center justify-between select-none">
      {/* Left: macOS window controls & collapse button */}
      <div className="flex items-center gap-4">
        {/* macOS Traffic Lights */}
        <div className="flex items-center gap-2 group cursor-pointer" title="macOS Window Controls">
          <span className="w-3 h-3 rounded-full bg-[#FF5F56] border border-[#E0443E]/50 transition-transform group-hover:scale-105" />
          <span className="w-3 h-3 rounded-full bg-[#FFBD2E] border border-[#DEA123]/50 transition-transform group-hover:scale-105" />
          <span className="w-3 h-3 rounded-full bg-[#27C93F] border border-[#1AAB29]/50 transition-transform group-hover:scale-105" />
        </div>

        {/* Sidebar Collapse Toggle */}
        <button
          onClick={() => setIsSidebarCollapsed((prev) => !prev)}
          className="p-1.5 text-slate-500 hover:text-slate-800 hover:bg-black/5 rounded-lg transition-colors"
          title={isSidebarCollapsed ? 'Expand Sidebar' : 'Collapse Sidebar'}
        >
          {isSidebarCollapsed ? (
            <PanelLeftOpen className="w-4 h-4" />
          ) : (
            <PanelLeftClose className="w-4 h-4" />
          )}
        </button>

        {/* App Title & College Badge */}
        <div className="hidden sm:flex items-center gap-2">
          <span className="font-semibold text-sm tracking-tight text-slate-900">
            AtelierIMS
          </span>
          <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200/80">
            College Project • Team 9
          </span>
        </div>
      </div>

      {/* Middle: Universal Search Bar & Facility Switcher */}
      <div className="flex items-center gap-3 max-w-xl w-full mx-4">
        {/* Location Selector */}
        <div className="relative hidden md:block min-w-[210px]">
          <div className="flex items-center gap-2 px-2.5 py-1.5 bg-slate-100/90 hover:bg-slate-200/70 border border-slate-200/70 rounded-xl text-xs font-medium text-slate-700 transition-colors cursor-pointer">
            <Building2 className="w-3.5 h-3.5 text-slate-500 flex-shrink-0" />
            <select
              value={selectedLocationId}
              onChange={(e) => setSelectedLocationId(e.target.value)}
              className="bg-transparent text-xs text-slate-800 outline-none w-full cursor-pointer font-medium"
            >
              <option value="all">All Facilities (Global View)</option>
              {locations.map((loc) => (
                <option key={loc.id} value={loc.id}>
                  [{loc.code}] {loc.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Search Input */}
        <div className="relative flex-1">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={globalSearch}
            onChange={(e) => setGlobalSearch(e.target.value)}
            placeholder="Search SKUs, styles, sizes, colors..."
            className="w-full bg-slate-100/80 focus:bg-white text-xs pl-8 pr-12 py-1.5 rounded-xl border border-transparent focus:border-slate-300 focus:outline-none transition-all placeholder:text-slate-400 text-slate-800 shadow-inner"
          />
          <div className="absolute right-2.5 top-1/2 -translate-y-1/2 hidden lg:flex items-center gap-0.5 text-[10px] text-slate-400 font-mono bg-white/70 px-1.5 py-0.5 rounded border border-slate-200">
            <Command className="w-2.5 h-2.5" />
            <span>K</span>
          </div>
        </div>
      </div>

      {/* Right: Quick Indicators & User Profile */}
      <div className="flex items-center gap-2.5">
        {/* Live Backend Connection Indicator */}
        <div
          title={isBackendConnected ? 'Connected to Flask & MongoDB Atlas' : 'Backend Disconnected'}
          className={`hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border ${
            isBackendConnected
              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
              : 'bg-rose-50 text-rose-700 border-rose-200'
          }`}
        >
          <span
            className={`w-1.5 h-1.5 rounded-full ${
              isBackendConnected ? 'bg-emerald-500 animate-pulse' : 'bg-rose-500'
            }`}
          />
          <span>{isBackendConnected ? 'Atlas Live' : 'Offline'}</span>
        </div>

        {/* Quick Refresh Button */}
        <button
          onClick={() => {
            refreshData();
            showToast('Refreshed data from MongoDB Atlas');
          }}
          className={`p-1.5 text-slate-500 hover:text-slate-800 hover:bg-black/5 rounded-lg transition-colors ${
            isLoading ? 'animate-spin text-indigo-600' : ''
          }`}
          title="Refresh database data"
        >
          <RefreshCw className="w-3.5 h-3.5" />
        </button>

        {/* Low Stock Indicator */}
        {metrics.lowStockSKUs > 0 && (
          <button
            onClick={() => showToast(`${metrics.lowStockSKUs} SKUs require replenishment attention.`)}
            className="hidden lg:flex items-center gap-1.5 px-2 py-1 bg-amber-50 hover:bg-amber-100/80 border border-amber-200/80 text-amber-800 rounded-lg text-xs font-medium transition-colors"
          >
            <span className="w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse" />
            <span>{metrics.lowStockSKUs} Low Stock</span>
          </button>
        )}

        {/* Dynamic User Pill / Authentication Button */}
        <button
          onClick={() => setIsAuthModalOpen(true)}
          className="flex items-center gap-2 pl-2 border-l border-slate-200/80 hover:opacity-85 transition-opacity text-left group"
          title={isAuthenticated ? `Logged in as ${currentUser?.full_name} (${currentUser?.role})` : 'Click to Sign In / Manage Session'}
        >
          {isAuthenticated && currentUser ? (
            <div className="w-7 h-7 rounded-full bg-gradient-to-tr from-indigo-600 to-indigo-800 text-white text-[11px] font-bold flex items-center justify-center shadow-sm">
              {currentUser.full_name
                ? currentUser.full_name.split(' ').map((n) => n[0]).join('').slice(0, 2).toUpperCase()
                : currentUser.username.slice(0, 2).toUpperCase()}
            </div>
          ) : (
            <div className="w-7 h-7 rounded-full bg-slate-200 text-slate-600 text-[11px] font-medium flex items-center justify-center shadow-inner group-hover:bg-slate-300 transition-colors">
              <Lock className="w-3.5 h-3.5" />
            </div>
          )}
          <div className="hidden xl:block text-left text-xs leading-none">
            <p className="font-semibold text-slate-800 group-hover:text-indigo-600 transition-colors flex items-center gap-1">
              {isAuthenticated && currentUser ? currentUser.full_name || currentUser.username : 'Guest (Sign In)'}
            </p>
            <p className="text-[10px] text-slate-400 mt-0.5">
              {isAuthenticated && currentUser
                ? `${currentUser.role} • ${currentUser.facility_id === 'all' ? 'All' : currentUser.facility_id}`
                : 'Read-Only Mode'}
            </p>
          </div>
        </button>
      </div>
    </header>
  );
};
