import React, { useState, useMemo } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { AddProductModal } from '../modals/AddProductModal';
import { AdjustStockModal } from '../modals/AdjustStockModal';
import {
  LayoutGrid,
  List,
  Barcode,
  RefreshCw,
  AlertTriangle,
  CheckCircle2,
  Tag,
  Plus,
  IndianRupee,
  Layers
} from 'lucide-react';

export const ProductsView: React.FC = () => {
  const { products, globalSearch, isLoading, showToast } = useInventory();

  const [selectedCategory, setSelectedCategory] = useState<string>('All');
  const [selectedStatus, setSelectedStatus] = useState<string>('All');
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('grid');
  const [isAddProductModalOpen, setIsAddProductModalOpen] = useState<boolean>(false);
  const [isAdjustModalOpen, setIsAdjustModalOpen] = useState<boolean>(false);
  const [adjustSku, setAdjustSku] = useState<string>('');

  // Extract real categories from products
  const categories = useMemo(() => {
    const set = new Set<string>();
    products.forEach((p) => {
      if (p.category) set.add(p.category);
    });
    return ['All', ...Array.from(set).sort()];
  }, [products]);

  const filteredProducts = useMemo(() => {
    return products.filter((prod) => {
      const matchesCategory = selectedCategory === 'All' || prod.category === selectedCategory;
      const stock = prod.totalStock || 0;
      const isLow = stock <= prod.minSafetyStock;

      const matchesStatus =
        selectedStatus === 'All' ||
        (selectedStatus === 'low_stock' && isLow) ||
        (selectedStatus === 'in_stock' && !isLow);

      const query = globalSearch.toLowerCase().trim();
      const matchesSearch =
        !query ||
        prod.name.toLowerCase().includes(query) ||
        prod.sku.toLowerCase().includes(query) ||
        (prod.brand && prod.brand.toLowerCase().includes(query)) ||
        (prod.colorName && prod.colorName.toLowerCase().includes(query)) ||
        (prod.variantId && prod.variantId.toLowerCase().includes(query));

      return matchesCategory && matchesStatus && matchesSearch;
    });
  }, [products, selectedCategory, selectedStatus, globalSearch]);

  return (
    <div className="space-y-5 animate-mac-fade text-left">
      {/* Header & Main Controls */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900 flex items-center gap-2">
            <span>Fashion Catalog & SKUs</span>
            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200">
              {products.length} Styles Loaded from Atlas
            </span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Real fashion variants from MongoDB Atlas (UrbanWeave, DenimCo, StreetCore, PrimeWear, etc.)
          </p>
        </div>

        <div className="flex items-center gap-2">
          {/* View Mode Toggle */}
          <div className="bg-slate-100 p-1 rounded-xl flex items-center">
            <button
              onClick={() => setViewMode('grid')}
              className={`p-1.5 rounded-lg transition-all ${
                viewMode === 'grid'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-400 hover:text-slate-700'
              }`}
              title="Grid View"
            >
              <LayoutGrid className="w-4 h-4" />
            </button>
            <button
              onClick={() => setViewMode('table')}
              className={`p-1.5 rounded-lg transition-all ${
                viewMode === 'table'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-400 hover:text-slate-700'
              }`}
              title="Table View"
            >
              <List className="w-4 h-4" />
            </button>
          </div>

          <button
            onClick={() => setIsAddProductModalOpen(true)}
            className="px-4 py-2 bg-slate-900 hover:bg-black text-white text-xs font-semibold rounded-xl shadow-sm transition-colors flex items-center gap-1.5"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Register SKU</span>
          </button>
        </div>
      </div>

      {/* Filter Toolbar */}
      <div className="p-3 rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm space-y-3">
        {/* Dynamic Category Pills */}
        <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
          {categories.map((cat) => {
            const count =
              cat === 'All'
                ? products.length
                : products.filter((p) => p.category === cat).length;
            const isSelected = selectedCategory === cat;
            return (
              <button
                key={cat}
                onClick={() => setSelectedCategory(cat)}
                className={`px-3 py-1.5 rounded-xl text-xs font-medium whitespace-nowrap transition-all ${
                  isSelected
                    ? 'bg-slate-900 text-white font-semibold shadow-sm'
                    : 'bg-slate-50 text-slate-600 hover:bg-slate-100'
                }`}
              >
                {cat} <span className="opacity-70 text-[10px]">({count})</span>
              </button>
            );
          })}
        </div>

        {/* Sub-filters (Status, Results Count) */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 pt-2 border-t border-slate-100 text-xs">
          <div className="flex items-center gap-3">
            <span className="text-slate-400 font-medium">Stock Status:</span>
            <select
              value={selectedStatus}
              onChange={(e) => setSelectedStatus(e.target.value)}
              className="px-2.5 py-1 bg-slate-50 border border-slate-200 rounded-lg text-slate-700 outline-none text-xs"
            >
              <option value="All">All Statuses ({products.length})</option>
              <option value="in_stock">Healthy Stock</option>
              <option value="low_stock">Low Stock Below Reorder Level</option>
            </select>
          </div>

          <div className="text-slate-500 text-xs">
            Showing <strong className="text-slate-900">{filteredProducts.length}</strong> of{' '}
            {products.length} products
          </div>
        </div>
      </div>

      {/* Loading State */}
      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <div key={i} className="p-5 rounded-2xl bg-white border border-slate-200 animate-pulse space-y-3">
              <div className="h-4 bg-slate-100 rounded w-1/4"></div>
              <div className="h-5 bg-slate-100 rounded w-3/4"></div>
              <div className="h-3 bg-slate-100 rounded w-1/2"></div>
            </div>
          ))}
        </div>
      ) : filteredProducts.length === 0 ? (
        /* Empty State */
        <div className="p-12 text-center rounded-2xl bg-white border border-slate-200 shadow-mac-sm">
          <Layers className="w-8 h-8 text-slate-400 mx-auto mb-2" />
          <h4 className="text-sm font-bold text-slate-800">No matching products found</h4>
          <p className="text-xs text-slate-500 mt-1">Try clearing your search query or choosing another category filter.</p>
        </div>
      ) : viewMode === 'grid' ? (
        /* Grid View */
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {filteredProducts.map((prod) => {
            const stock = prod.totalStock || 0;
            const isLow = stock <= prod.minSafetyStock;

            return (
              <div
                key={prod.sku}
                className="p-5 rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm hover:shadow-mac-card transition-all flex flex-col justify-between"
              >
                <div>
                  {/* Category & Status */}
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
                      {prod.category}
                    </span>
                    <span
                      className={`text-[10px] font-semibold px-2 py-0.5 rounded-full flex items-center gap-1 ${
                        isLow
                          ? 'bg-amber-100 text-amber-800'
                          : 'bg-emerald-100 text-emerald-800'
                      }`}
                    >
                      {isLow ? (
                        <>
                          <AlertTriangle className="w-3 h-3" />
                          <span>Low Stock ({stock})</span>
                        </>
                      ) : (
                        <>
                          <CheckCircle2 className="w-3 h-3" />
                          <span>In Stock ({stock})</span>
                        </>
                      )}
                    </span>
                  </div>

                  {/* Title & SKU */}
                  <div className="mt-3">
                    <h3 className="text-sm font-bold text-slate-900 line-clamp-1">
                      {prod.name}
                    </h3>
                    <div className="flex items-center gap-2 mt-1 text-[11px] text-slate-500 font-mono">
                      <Barcode className="w-3.5 h-3.5 text-slate-400" />
                      <span>{prod.sku}</span>
                      <span>•</span>
                      <span className="text-slate-400">{prod.variantId}</span>
                    </div>
                  </div>

                  {/* Brand & Variant details */}
                  <div className="mt-3 flex items-center gap-2 text-xs text-slate-600">
                    <span className="font-semibold text-slate-800">{prod.brand}</span>
                    <span className="text-slate-300">|</span>
                    <span>Color: <strong>{prod.colorName}</strong></span>
                    <span className="text-slate-300">|</span>
                    <span>Size: <strong className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-800">{prod.sizes[0]}</strong></span>
                  </div>

                  {/* Stock & Reorder Level */}
                  <div className="mt-4 p-3 rounded-xl bg-slate-50 border border-slate-100 grid grid-cols-3 gap-2 text-center">
                    <div>
                      <span className="text-[10px] text-slate-400 block font-medium">Price</span>
                      <span className="text-xs font-bold text-slate-900">₹{prod.retailPrice}</span>
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-400 block font-medium">Reorder Level</span>
                      <span className="text-xs font-bold text-slate-600">{prod.minSafetyStock}</span>
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-400 block font-medium">On-Hand</span>
                      <span className={`text-xs font-bold ${isLow ? 'text-amber-700' : 'text-emerald-700'}`}>
                        {stock} units
                      </span>
                    </div>
                  </div>
                </div>

                {/* Footer action */}
                <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                  <span className="text-[11px] font-mono text-slate-400">
                    Style: {prod.styleCode || 'P001'}
                  </span>
                  <button
                    onClick={() => showToast(`Stock adjustments will be implemented in the next phase.`)}
                    className="px-2.5 py-1 bg-white hover:bg-slate-100 text-slate-700 font-semibold rounded-lg border border-slate-200 shadow-xs transition-colors text-[11px]"
                  >
                    Adjust
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        /* Table View */
        <div className="rounded-2xl bg-white border border-slate-200/80 shadow-mac-sm overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50/80 border-b border-slate-200 text-slate-500 font-semibold uppercase tracking-wider text-[10px]">
                <tr>
                  <th className="py-3 px-4">Garment & SKU</th>
                  <th className="py-3 px-3">Brand</th>
                  <th className="py-3 px-3">Category</th>
                  <th className="py-3 px-3">Color & Size</th>
                  <th className="py-3 px-3 text-right">MSRP (INR)</th>
                  <th className="py-3 px-3 text-center">Reorder Level</th>
                  <th className="py-3 px-3 text-center">Total Stock</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredProducts.map((prod) => {
                  const stock = prod.totalStock || 0;
                  const isLow = stock <= prod.minSafetyStock;
                  return (
                    <tr key={prod.sku} className="hover:bg-slate-50/60 transition-colors">
                      <td className="py-3 px-4">
                        <div className="font-semibold text-slate-900">{prod.name}</div>
                        <div className="text-[10px] font-mono text-slate-400">{prod.sku} • {prod.variantId}</div>
                      </td>
                      <td className="py-3 px-3 font-medium text-slate-700">{prod.brand}</td>
                      <td className="py-3 px-3 text-slate-600">{prod.category}</td>
                      <td className="py-3 px-3">
                        <span className="font-medium text-slate-700">{prod.colorName}</span>
                        <span className="ml-1.5 px-1.5 py-0.5 text-[10px] rounded bg-slate-100 text-slate-800 font-mono font-bold">
                          {prod.sizes[0]}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-right font-bold text-slate-900 font-mono">₹{prod.retailPrice}</td>
                      <td className="py-3 px-3 text-center text-slate-500 font-mono">{prod.minSafetyStock}</td>
                      <td className="py-3 px-3 text-center">
                        <span
                          className={`font-bold font-mono px-2 py-0.5 rounded-full text-[11px] ${
                            isLow
                              ? 'bg-rose-100 text-rose-700'
                              : 'bg-emerald-100 text-emerald-800'
                          }`}
                        >
                          {stock} units
                        </span>
                      </td>
                      <td className="py-3 px-4 text-right">
                        <button
                          onClick={() => {
                            setAdjustSku(prod.sku);
                            setIsAdjustModalOpen(true);
                          }}
                          className="px-2.5 py-1 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-xs font-semibold transition-colors flex items-center gap-1 ml-auto cursor-pointer"
                        >
                          <RefreshCw className="w-3 h-3 text-slate-500" />
                          <span>Adjust</span>
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Register SKU Modal */}
      <AddProductModal
        isOpen={isAddProductModalOpen}
        onClose={() => setIsAddProductModalOpen(false)}
      />

      {/* Adjust Stock Modal */}
      <AdjustStockModal
        isOpen={isAdjustModalOpen}
        onClose={() => setIsAdjustModalOpen(false)}
        defaultSku={adjustSku}
      />
    </div>
  );
};
