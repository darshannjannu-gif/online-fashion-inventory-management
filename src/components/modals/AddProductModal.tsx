import React, { useState } from 'react';
import { useInventory } from '../../context/InventoryContext';
import type { ProductSKU } from '../../types/inventory';
import { X, Sparkles, Plus } from 'lucide-react';

interface AddProductModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const AddProductModal: React.FC<AddProductModalProps> = ({ isOpen, onClose }) => {
  const { addProduct } = useInventory();

  const [formData, setFormData] = useState({
    sku: `FSH-NW-${Math.floor(100 + Math.random() * 900)}`,
    name: '',
    category: 'Tailoring' as ProductSKU['category'],
    season: 'Fall/Winter' as ProductSKU['season'],
    gender: 'Unisex' as ProductSKU['gender'],
    colorName: 'Midnight Navy',
    colorHex: '#1B263B',
    costPrice: 45.0,
    retailPrice: 140.0,
    minSafetyStock: 25,
    barcode: `8904${Math.floor(10000000 + Math.random() * 90000000)}`,
    supplier: 'Milano Textile Consortium'
  });

  const availableSizes = ['XS', 'S', 'M', 'L', 'XL', 'XXL', '30/32', '32/32', '34/32', 'One Size'];
  const [selectedSizes, setSelectedSizes] = useState<string[]>(['S', 'M', 'L']);

  if (!isOpen) return null;

  const toggleSize = (size: string) => {
    setSelectedSizes((prev) =>
      prev.includes(size) ? prev.filter((s) => s !== size) : [...prev, size]
    );
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formData.name.trim()) return;

    addProduct({
      sku: formData.sku.toUpperCase(),
      name: formData.name,
      category: formData.category,
      season: formData.season,
      gender: formData.gender,
      colorName: formData.colorName,
      colorHex: formData.colorHex,
      sizes: selectedSizes.length > 0 ? selectedSizes : ['Standard'],
      costPrice: Number(formData.costPrice),
      retailPrice: Number(formData.retailPrice),
      minSafetyStock: Number(formData.minSafetyStock),
      barcode: formData.barcode,
      supplier: formData.supplier
    });

    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-mac-fade">
      <div className="w-full max-w-xl bg-white rounded-3xl shadow-mac-pop border border-slate-200/80 overflow-hidden text-left">
        {/* Modal Header */}
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70">
          <div>
            <h3 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-indigo-600" />
              <span>Register New Fashion SKU</span>
            </h3>
            <p className="text-xs text-slate-500">
              Add garment or accessory to catalog and allocate initial warehouse stock.
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-full text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="p-6 space-y-4 max-h-[75vh] overflow-y-auto">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                SKU Identifier *
              </label>
              <input
                type="text"
                required
                value={formData.sku}
                onChange={(e) => setFormData({ ...formData, sku: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 font-mono bg-slate-50/50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-slate-900/10"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Product Name *
              </label>
              <input
                type="text"
                required
                placeholder="e.g. Fine Cashmere V-Neck Sweater"
                value={formData.name}
                onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Category
              </label>
              <select
                value={formData.category}
                onChange={(e) =>
                  setFormData({ ...formData, category: e.target.value as ProductSKU['category'] })
                }
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white focus:outline-none"
              >
                <option value="Tailoring">Tailoring</option>
                <option value="Knitwear">Knitwear</option>
                <option value="Outerwear">Outerwear</option>
                <option value="Trousers & Denim">Trousers & Denim</option>
                <option value="Dresses">Dresses</option>
                <option value="Footwear">Footwear</option>
                <option value="Leather Goods">Leather Goods</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Season
              </label>
              <select
                value={formData.season}
                onChange={(e) =>
                  setFormData({ ...formData, season: e.target.value as ProductSKU['season'] })
                }
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white focus:outline-none"
              >
                <option value="Fall/Winter">Fall/Winter</option>
                <option value="Spring/Summer">Spring/Summer</option>
                <option value="Permanent Core">Permanent Core</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Gender
              </label>
              <select
                value={formData.gender}
                onChange={(e) =>
                  setFormData({ ...formData, gender: e.target.value as ProductSKU['gender'] })
                }
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white focus:outline-none"
              >
                <option value="Unisex">Unisex</option>
                <option value="Men">Men</option>
                <option value="Women">Women</option>
              </select>
            </div>
          </div>

          {/* Color & Swatch */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Color Name
              </label>
              <input
                type="text"
                placeholder="e.g. Forest Emerald"
                value={formData.colorName}
                onChange={(e) => setFormData({ ...formData, colorName: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Color Swatch Preview
              </label>
              <div className="flex items-center gap-3">
                <input
                  type="color"
                  value={formData.colorHex}
                  onChange={(e) => setFormData({ ...formData, colorHex: e.target.value })}
                  className="w-9 h-9 p-0.5 rounded-lg border border-slate-200 cursor-pointer"
                />
                <span className="font-mono text-xs text-slate-600 uppercase">
                  {formData.colorHex}
                </span>
              </div>
            </div>
          </div>

          {/* Sizes Pill Selector */}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">
              Available Size Variations
            </label>
            <div className="flex flex-wrap gap-1.5">
              {availableSizes.map((sz) => {
                const isSelected = selectedSizes.includes(sz);
                return (
                  <button
                    type="button"
                    key={sz}
                    onClick={() => toggleSize(sz)}
                    className={`px-3 py-1 text-xs rounded-xl border transition-all ${
                      isSelected
                        ? 'bg-slate-900 text-white border-slate-900 font-medium shadow-sm'
                        : 'bg-slate-50 text-slate-600 border-slate-200 hover:border-slate-300'
                    }`}
                  >
                    {sz} {isSelected && '✓'}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Pricing & Min Stock */}
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Wholesale Cost ($)
              </label>
              <input
                type="number"
                step="0.01"
                min="0"
                value={formData.costPrice}
                onChange={(e) => setFormData({ ...formData, costPrice: parseFloat(e.target.value) || 0 })}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Retail MSRP ($)
              </label>
              <input
                type="number"
                step="0.01"
                min="0"
                value={formData.retailPrice}
                onChange={(e) => setFormData({ ...formData, retailPrice: parseFloat(e.target.value) || 0 })}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Safety Stock Alert
              </label>
              <input
                type="number"
                min="1"
                value={formData.minSafetyStock}
                onChange={(e) => setFormData({ ...formData, minSafetyStock: parseInt(e.target.value) || 10 })}
                className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none"
              />
            </div>
          </div>

          {/* Supplier */}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Fabric / Garment Supplier
            </label>
            <input
              type="text"
              placeholder="e.g. Como Silk Mills S.r.l."
              value={formData.supplier}
              onChange={(e) => setFormData({ ...formData, supplier: e.target.value })}
              className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none"
            />
          </div>

          {/* Footer Actions */}
          <div className="pt-4 border-t border-slate-100 flex items-center justify-end gap-2.5">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-xs font-medium text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded-xl transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-5 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-black rounded-xl transition-colors shadow-sm flex items-center gap-1.5"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Create Product & Stock</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
