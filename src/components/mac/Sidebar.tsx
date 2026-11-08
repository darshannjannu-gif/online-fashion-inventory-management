import React from 'react';
import { useInventory } from '../../context/InventoryContext';
import type { NavigationPage } from '../../context/InventoryContext';
import {
  LayoutDashboard,
  Shirt,
  Boxes,
  GitPullRequest,
  ArrowLeftRight,
  ShoppingBag,
  PackageCheck,
  RotateCcw,
  FileText,
  CreditCard,
  BarChart3,
  MapPin,
  History,
  Users2,
  Terminal,
  ExternalLink
} from 'lucide-react';

interface NavItem {
  id: NavigationPage;
  label: string;
  icon: React.ElementType;
  badge?: number | string;
  badgeColor?: string;
}

export const Sidebar: React.FC = () => {
  const {
    activePage,
    setActivePage,
    isSidebarCollapsed,
    metrics,
    showToast
  } = useInventory();

  const primaryNav: NavItem[] = [
    {
      id: 'dashboard',
      label: 'Dashboard',
      icon: LayoutDashboard
    },
    {
      id: 'products',
      label: 'Products Catalog',
      icon: Shirt,
      badge: metrics.totalSKUs
    },
    {
      id: 'inventory',
      label: 'Inventory Matrix',
      icon: Boxes,
      badge: metrics.lowStockSKUs > 0 ? `${metrics.lowStockSKUs} alert` : undefined,
      badgeColor: 'bg-amber-100 text-amber-800'
    },
    {
      id: 'requests',
      label: 'Stock Requests',
      icon: GitPullRequest,
      badge: metrics.pendingRequests > 0 ? metrics.pendingRequests : undefined,
      badgeColor: 'bg-rose-100 text-rose-700'
    },
    {
      id: 'transfers',
      label: 'Transfers & Transit',
      icon: ArrowLeftRight,
      badge: metrics.activeTransfers > 0 ? metrics.activeTransfers : undefined,
      badgeColor: 'bg-sky-100 text-sky-700'
    },
    {
      id: 'purchase_orders',
      label: 'Purchase Orders',
      icon: ShoppingBag
    },
    {
      id: 'goods_receipts',
      label: 'Goods Receipts',
      icon: PackageCheck
    },
    {
      id: 'supplier_returns',
      label: 'Supplier Returns',
      icon: RotateCcw
    },
    {
      id: 'supplier_invoices',
      label: 'Supplier Invoices',
      icon: FileText
    },
    {
      id: 'supplier_payments',
      label: 'Supplier Payments',
      icon: CreditCard
    },
    {
      id: 'financial_summary',
      label: 'Financial Summary',
      icon: BarChart3
    }
  ];

  const secondaryNav: NavItem[] = [
    {
      id: 'locations',
      label: 'Warehouses & Stores',
      icon: MapPin
    },
    {
      id: 'history',
      label: 'Transaction History',
      icon: History
    },
    {
      id: 'users',
      label: 'Team 9 & Roles',
      icon: Users2
    }
  ];

  return (
    <aside
      className={`relative select-none border-r border-black/[0.07] bg-[#F7F7F9]/90 backdrop-blur-xl flex flex-col justify-between transition-all duration-300 ease-in-out ${
        isSidebarCollapsed ? 'w-16' : 'w-64'
      }`}
    >
      {/* Top Navigation Sections */}
      <div className="p-3 space-y-6">
        {/* Main Section */}
        <div>
          {!isSidebarCollapsed && (
            <p className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-2">
              Management
            </p>
          )}
          <nav className="space-y-1">
            {primaryNav.map((item) => {
              const Icon = item.icon;
              const isActive = activePage === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActivePage(item.id)}
                  title={isSidebarCollapsed ? item.label : undefined}
                  className={`w-full flex items-center gap-3 px-3 py-2 rounded-xl text-xs font-medium transition-all ${
                    isActive
                      ? 'bg-white text-slate-900 shadow-sm border border-slate-200/60 font-semibold'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-black/[0.03]'
                  }`}
                >
                  <Icon
                    className={`w-4 h-4 flex-shrink-0 transition-colors ${
                      isActive ? 'text-slate-900' : 'text-slate-400'
                    }`}
                  />
                  {!isSidebarCollapsed && (
                    <div className="flex-1 flex items-center justify-between text-left">
                      <span>{item.label}</span>
                      {item.badge !== undefined && (
                        <span
                          className={`text-[10px] font-semibold px-1.5 py-0.5 rounded-full ${
                            item.badgeColor || 'bg-slate-200/70 text-slate-700'
                          }`}
                        >
                          {item.badge}
                        </span>
                      )}
                    </div>
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        {/* Logistics & Audit Section */}
        <div>
          {!isSidebarCollapsed && (
            <p className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-2">
              Logistics & System
            </p>
          )}
          <nav className="space-y-1">
            {secondaryNav.map((item) => {
              const Icon = item.icon;
              const isActive = activePage === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActivePage(item.id)}
                  title={isSidebarCollapsed ? item.label : undefined}
                  className={`w-full flex items-center gap-3 px-3 py-2 rounded-xl text-xs font-medium transition-all ${
                    isActive
                      ? 'bg-white text-slate-900 shadow-sm border border-slate-200/60 font-semibold'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-black/[0.03]'
                  }`}
                >
                  <Icon
                    className={`w-4 h-4 flex-shrink-0 transition-colors ${
                      isActive ? 'text-slate-900' : 'text-slate-400'
                    }`}
                  />
                  {!isSidebarCollapsed && (
                    <div className="flex-1 flex items-center justify-between text-left">
                      <span>{item.label}</span>
                      {item.badge !== undefined && (
                        <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-slate-200/70 text-slate-700">
                          {item.badge}
                        </span>
                      )}
                    </div>
                  )}
                </button>
              );
            })}
          </nav>
        </div>
      </div>

      {/* Bottom info panel (Flask Integration Note & Team Info) */}
      <div className="p-3 border-t border-black/[0.07] space-y-2">
        {!isSidebarCollapsed ? (
          <div className="p-3 rounded-2xl bg-white/70 border border-slate-200/70 shadow-sm text-left">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-800">
              <Terminal className="w-3.5 h-3.5 text-indigo-600" />
              <span>Flask API Roadmap</span>
            </div>
            <p className="text-[11px] text-slate-500 mt-1 leading-relaxed">
              Frontend mock store active. Python Flask backend + SQLAlchemy blueprints mapped for integration.
            </p>
            <button
              onClick={() => {
                setActivePage('users');
                showToast('Viewing Team 9 project architecture & Flask integration specs.');
              }}
              className="mt-2 text-[11px] font-semibold text-indigo-600 hover:text-indigo-800 flex items-center gap-1 transition-colors"
            >
              <span>View Specs & Team</span>
              <ExternalLink className="w-3 h-3" />
            </button>
          </div>
        ) : (
          <button
            onClick={() => setActivePage('users')}
            title="Team 9 Mini Project Details"
            className="w-full flex justify-center py-2 text-indigo-600 hover:bg-white rounded-xl transition-colors"
          >
            <Terminal className="w-4 h-4" />
          </button>
        )}

        {/* macOS Status Footer */}
        {!isSidebarCollapsed && (
          <div className="px-2 pt-1 flex items-center justify-between text-[11px] text-slate-400">
            <span>Team 9 Mini Project</span>
            <span className="flex items-center gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>
              Live Mock v1.0
            </span>
          </div>
        )}
      </div>
    </aside>
  );
};
