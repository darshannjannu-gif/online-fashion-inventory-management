import React from 'react';
import { InventoryProvider, useInventory } from './context/InventoryContext';
import { ErrorBoundary } from './components/common/ErrorBoundary';
import { LoginView } from './components/views/LoginView';
import { AuthLoadingScreen } from './components/views/AuthLoadingScreen';
import { MacWindowHeader } from './components/mac/MacWindowHeader';
import { Sidebar } from './components/mac/Sidebar';
import { DashboardView } from './components/views/DashboardView';
import { ProductsView } from './components/views/ProductsView';
import { InventoryView } from './components/views/InventoryView';
import { StockRequestsView } from './components/views/StockRequestsView';
import { TransfersView } from './components/views/TransfersView';
import { LocationsView } from './components/views/LocationsView';
import { TransactionHistoryView } from './components/views/TransactionHistoryView';
import { UsersView } from './components/views/UsersView';
import { SuppliersView } from './components/views/SuppliersView';
import { PurchaseOrdersView } from './components/views/PurchaseOrdersView';
import { GoodsReceiptsView } from './components/views/GoodsReceiptsView';
import { SupplierReturnsView } from './components/views/SupplierReturnsView';
import { SupplierInvoicesView } from './components/views/SupplierInvoicesView';
import { SupplierPaymentsView } from './components/views/SupplierPaymentsView';
import { SupplierFinancialSummaryView } from './components/views/SupplierFinancialSummaryView';
import { AuthModal } from './components/modals/AuthModal';
import { CheckCircle2 } from 'lucide-react';

const MainLayout: React.FC = () => {
  const { activePage, toast } = useInventory();

  const renderActiveView = () => {
    switch (activePage) {
      case 'dashboard':
        return <DashboardView />;
      case 'products':
        return <ProductsView />;
      case 'inventory':
        return <InventoryView />;
      case 'requests':
        return <StockRequestsView />;
      case 'transfers':
        return <TransfersView />;
      case 'suppliers':
        return <SuppliersView />;
      case 'purchase_orders':
        return <PurchaseOrdersView />;
      case 'goods_receipts':
        return <GoodsReceiptsView />;
      case 'supplier_returns':
        return <SupplierReturnsView />;
      case 'supplier_invoices':
        return <SupplierInvoicesView />;
      case 'supplier_payments':
        return <SupplierPaymentsView />;
      case 'financial_summary':
        return <SupplierFinancialSummaryView />;
      case 'locations':
        return <LocationsView />;
      case 'history':
        return <TransactionHistoryView />;
      case 'users':
        return <UsersView />;
      default:
        return <DashboardView />;
    }
  };

  return (
    <div className="min-h-screen bg-[#F5F5F7] flex flex-col font-sans">
      {/* macOS Global App Window Container with subtle shadow and border */}
      <div className="flex-1 flex flex-col w-full max-w-[1920px] mx-auto bg-white/90 backdrop-blur-xl border-x border-black/[0.06] shadow-mac-card">
        {/* macOS Top Window Titlebar Header */}
        <MacWindowHeader />

        {/* Sidebar + Main Content Body */}
        <div className="flex-1 flex overflow-hidden min-h-[calc(100vh-3.5rem)]">
          <Sidebar />

          {/* Main Scrollable View Area */}
          <main className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8 bg-[#FBFBFD]">
            <div className="max-w-7xl mx-auto">
              {renderActiveView()}
            </div>
          </main>
        </div>
      </div>

      {/* macOS Global Authentication & Session Modal */}
      <AuthModal />

      {/* macOS Floating Toast Notification Banner */}
      {toast && (
        <div className="fixed bottom-6 right-6 z-50 animate-mac-fade">
          <div className="px-4 py-3 rounded-2xl bg-slate-900/90 text-white backdrop-blur-md shadow-mac-pop border border-white/10 flex items-center gap-3 text-xs max-w-sm">
            <CheckCircle2 className="w-4 h-4 text-emerald-400 flex-shrink-0" />
            <p className="flex-1 text-slate-100 font-medium leading-relaxed">
              {toast}
            </p>
          </div>
        </div>
      )}
    </div>
  );
};

const AppContent: React.FC = () => {
  const { isAuthChecking, isAuthenticated, currentUser } = useInventory();

  // 1. Session verification in progress -> show macOS loading screen (never a blank page)
  if (isAuthChecking) {
    return <AuthLoadingScreen />;
  }

  // 2. Unauthenticated / No valid session -> show dedicated LoginView
  if (!isAuthenticated || !currentUser) {
    return <LoginView />;
  }

  // 3. Authenticated -> render MainLayout with MacWindowHeader, Sidebar and ActiveView
  return <MainLayout />;
};

export default function App() {
  return (
    <ErrorBoundary>
      <InventoryProvider>
        <AppContent />
      </InventoryProvider>
    </ErrorBoundary>
  );
}
