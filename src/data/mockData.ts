import type { Location, ProductSKU, InventoryItem, StockRequest, StockTransfer, StockTransaction, AppRoleDefinition } from '../types/inventory';

export const INITIAL_LOCATIONS: Location[] = [
  {
    id: 'loc-1',
    name: 'Central Distribution Center (CDC Alpha)',
    code: 'WH-METRO-01',
    type: 'warehouse',
    city: 'Metropolis North',
    address: 'Bay 14, Logistics Boulevard, Port District',
    capacity: 45000,
    currentStock: 34120,
    manager: 'Marcus Vance',
    phone: '+1 (555) 234-8901',
    status: 'active'
  },
  {
    id: 'loc-2',
    name: 'Downtown Flagship Boutique',
    code: 'STR-DWTN-02',
    type: 'retail_store',
    city: 'Manhattan',
    address: '428 Fifth Avenue, Fashion Mile',
    capacity: 7500,
    currentStock: 4890,
    manager: 'Elena Rostova',
    phone: '+1 (555) 872-4412',
    status: 'active'
  },
  {
    id: 'loc-3',
    name: 'SoHo Concept Gallery',
    code: 'STR-SOHO-03',
    type: 'retail_store',
    city: 'SoHo',
    address: '94 Mercer Street',
    capacity: 4200,
    currentStock: 2950,
    manager: 'Julian Chen',
    phone: '+1 (555) 301-9988',
    status: 'active'
  },
  {
    id: 'loc-4',
    name: 'Westside Logistics & Outlet Hub',
    code: 'OUT-WEST-04',
    type: 'outlet',
    city: 'Paramus District',
    address: '1100 Meadow Park Commerce Way',
    capacity: 16000,
    currentStock: 11240,
    manager: 'Sarah Jenkins',
    phone: '+1 (555) 762-1109',
    status: 'active'
  },
  {
    id: 'loc-5',
    name: 'Marina Promenade Boutique',
    code: 'STR-MARN-05',
    type: 'retail_store',
    city: 'South Bay',
    address: '22 Harbor View Boardwalk',
    capacity: 5000,
    currentStock: 3180,
    manager: 'David Alverez',
    phone: '+1 (555) 904-5531',
    status: 'active'
  }
];

export const INITIAL_PRODUCTS: ProductSKU[] = [
  {
    id: 'prod-1',
    sku: 'FSH-SLK-01',
    name: 'Mulberry Silk Relaxed Camp Shirt',
    category: 'Tailoring',
    season: 'Spring/Summer',
    gender: 'Unisex',
    colorName: 'Ecru Ivory',
    colorHex: '#F4EFE6',
    sizes: ['XS', 'S', 'M', 'L', 'XL'],
    costPrice: 62.00,
    retailPrice: 185.00,
    minSafetyStock: 40,
    barcode: '890412389101',
    supplier: 'Como Weavers S.r.l., Italy',
    status: 'active'
  },
  {
    id: 'prod-2',
    sku: 'FSH-CSH-02',
    name: 'Cashmere Heavyweight Turtleneck',
    category: 'Knitwear',
    season: 'Fall/Winter',
    gender: 'Women',
    colorName: 'Warm Oatmeal',
    colorHex: '#D7CBBA',
    sizes: ['S', 'M', 'L'],
    costPrice: 95.00,
    retailPrice: 280.00,
    minSafetyStock: 30,
    barcode: '890412389102',
    supplier: 'Altai Fiber Guild, Mongolia',
    status: 'active'
  },
  {
    id: 'prod-3',
    sku: 'FSH-BLZ-03',
    name: 'Structured Double-Breasted Wool Blazer',
    category: 'Outerwear',
    season: 'Fall/Winter',
    gender: 'Men',
    colorName: 'Midnight Obsidian',
    colorHex: '#181C26',
    sizes: ['38R', '40R', '42R', '44R'],
    costPrice: 118.00,
    retailPrice: 360.00,
    minSafetyStock: 25,
    barcode: '890412389103',
    supplier: 'Savile Textile Mills, UK',
    status: 'low_stock'
  },
  {
    id: 'prod-4',
    sku: 'FSH-DNM-04',
    name: '13.5oz Selvedge Tapered Denim',
    category: 'Trousers & Denim',
    season: 'Permanent Core',
    gender: 'Men',
    colorName: 'Deep Indigo',
    colorHex: '#1B263B',
    sizes: ['30/32', '32/32', '34/32', '36/32'],
    costPrice: 48.00,
    retailPrice: 165.00,
    minSafetyStock: 50,
    barcode: '890412389104',
    supplier: 'Kurabo Mills, Okayama Japan',
    status: 'active'
  },
  {
    id: 'prod-5',
    sku: 'FSH-TRC-05',
    name: 'Water-Resistant Cotton Gabardine Trench',
    category: 'Outerwear',
    season: 'Spring/Summer',
    gender: 'Women',
    colorName: 'Desert Honey',
    colorHex: '#CDB18B',
    sizes: ['XS', 'S', 'M', 'L'],
    costPrice: 145.00,
    retailPrice: 440.00,
    minSafetyStock: 20,
    barcode: '890412389105',
    supplier: 'Lancashire Weavers Ltd',
    status: 'low_stock'
  },
  {
    id: 'prod-6',
    sku: 'FSH-LNN-06',
    name: 'French Linen Pleated Wide Trousers',
    category: 'Trousers & Denim',
    season: 'Spring/Summer',
    gender: 'Unisex',
    colorName: 'Pebble Grey',
    colorHex: '#B4B8AB',
    sizes: ['28', '30', '32', '34', '36'],
    costPrice: 42.00,
    retailPrice: 140.00,
    minSafetyStock: 35,
    barcode: '890412389106',
    supplier: 'Normandy Flax Cooperative, France',
    status: 'active'
  },
  {
    id: 'prod-7',
    sku: 'FSH-BOT-07',
    name: 'Tuscan Waxed Leather Chelsea Boot',
    category: 'Footwear',
    season: 'Permanent Core',
    gender: 'Men',
    colorName: 'Burnished Walnut',
    colorHex: '#4A2C11',
    sizes: ['40', '41', '42', '43', '44', '45'],
    costPrice: 98.00,
    retailPrice: 310.00,
    minSafetyStock: 25,
    barcode: '890412389107',
    supplier: 'Artigiani Calzature, Florence',
    status: 'active'
  },
  {
    id: 'prod-8',
    sku: 'FSH-DRS-08',
    name: 'Bias-Cut Silk Charmeuse Slip Dress',
    category: 'Dresses',
    season: 'Spring/Summer',
    gender: 'Women',
    colorName: 'Deep Pine',
    colorHex: '#1E3D31',
    sizes: ['XS', 'S', 'M', 'L'],
    costPrice: 70.00,
    retailPrice: 240.00,
    minSafetyStock: 15,
    barcode: '890412389108',
    supplier: 'Lyon Silk Atelier, France',
    status: 'low_stock'
  },
  {
    id: 'prod-9',
    sku: 'FSH-BAG-09',
    name: 'Vegetable-Tanned Minimalist Tote Bag',
    category: 'Leather Goods',
    season: 'Permanent Core',
    gender: 'Unisex',
    colorName: 'Saddle Tan',
    colorHex: '#8B5A2B',
    sizes: ['One Size'],
    costPrice: 110.00,
    retailPrice: 325.00,
    minSafetyStock: 20,
    barcode: '890412389109',
    supplier: 'Valle Del Cuoio, Santa Croce',
    status: 'active'
  },
  {
    id: 'prod-10',
    sku: 'FSH-CRD-10',
    name: 'Merino Boucle Oversized Cardigan',
    category: 'Knitwear',
    season: 'Fall/Winter',
    gender: 'Women',
    colorName: 'Chalk White',
    colorHex: '#ECE7E1',
    sizes: ['S', 'M', 'L'],
    costPrice: 68.00,
    retailPrice: 215.00,
    minSafetyStock: 30,
    barcode: '890412389110',
    supplier: 'Biella Wool Spinners, Italy',
    status: 'active'
  },
  {
    id: 'prod-11',
    sku: 'FSH-JKT-11',
    name: 'Lambskin Suede Trucker Jacket',
    category: 'Outerwear',
    season: 'Fall/Winter',
    gender: 'Men',
    colorName: 'Tobacco Brown',
    colorHex: '#613E22',
    sizes: ['M', 'L', 'XL'],
    costPrice: 220.00,
    retailPrice: 650.00,
    minSafetyStock: 10,
    barcode: '890412389111',
    supplier: 'Andalusia Leatherworks, Spain',
    status: 'low_stock'
  },
  {
    id: 'prod-12',
    sku: 'FSH-TEE-12',
    name: 'Egyptian Supima Heavy Crewneck T-Shirt',
    category: 'Tailoring',
    season: 'Permanent Core',
    gender: 'Unisex',
    colorName: 'Slate Carbon',
    colorHex: '#2E3239',
    sizes: ['S', 'M', 'L', 'XL', 'XXL'],
    costPrice: 18.00,
    retailPrice: 65.00,
    minSafetyStock: 100,
    barcode: '890412389112',
    supplier: 'Delta Cotton Guild, Alexandria',
    status: 'active'
  }
];

export const INITIAL_INVENTORY: InventoryItem[] = [
  // Mulberry Silk Shirt (prod-1)
  { id: 'inv-1-1', productId: 'prod-1', locationId: 'loc-1', quantity: 280, reserved: 35, rackSection: 'RACK-A02', lastAudited: '2026-10-24' },
  { id: 'inv-1-2', productId: 'prod-1', locationId: 'loc-2', quantity: 38, reserved: 5, rackSection: 'FLOR-S01', lastAudited: '2026-10-26' },
  { id: 'inv-1-3', productId: 'prod-1', locationId: 'loc-3', quantity: 24, reserved: 2, rackSection: 'FLOR-S04', lastAudited: '2026-10-27' },
  { id: 'inv-1-4', productId: 'prod-1', locationId: 'loc-4', quantity: 65, reserved: 0, rackSection: 'RACK-W12', lastAudited: '2026-10-20' },
  { id: 'inv-1-5', productId: 'prod-1', locationId: 'loc-5', quantity: 18, reserved: 1, rackSection: 'FLOR-M02', lastAudited: '2026-10-25' },

  // Cashmere Turtleneck (prod-2)
  { id: 'inv-2-1', productId: 'prod-2', locationId: 'loc-1', quantity: 195, reserved: 20, rackSection: 'RACK-B04', lastAudited: '2026-10-22' },
  { id: 'inv-2-2', productId: 'prod-2', locationId: 'loc-2', quantity: 22, reserved: 4, rackSection: 'FLOR-K01', lastAudited: '2026-10-26' },
  { id: 'inv-2-3', productId: 'prod-2', locationId: 'loc-3', quantity: 14, reserved: 0, rackSection: 'FLOR-K03', lastAudited: '2026-10-27' },
  { id: 'inv-2-4', productId: 'prod-2', locationId: 'loc-4', quantity: 45, reserved: 0, rackSection: 'RACK-W08', lastAudited: '2026-10-18' },
  { id: 'inv-2-5', productId: 'prod-2', locationId: 'loc-5', quantity: 9, reserved: 2, rackSection: 'FLOR-M05', lastAudited: '2026-10-25' },

  // Wool Blazer (prod-3) - Low stock in retail
  { id: 'inv-3-1', productId: 'prod-3', locationId: 'loc-1', quantity: 12, reserved: 6, rackSection: 'RACK-C01', lastAudited: '2026-10-25' },
  { id: 'inv-3-2', productId: 'prod-3', locationId: 'loc-2', quantity: 4, reserved: 1, rackSection: 'FLOR-T02', lastAudited: '2026-10-26' },
  { id: 'inv-3-3', productId: 'prod-3', locationId: 'loc-3', quantity: 2, reserved: 0, rackSection: 'FLOR-T01', lastAudited: '2026-10-27' },
  { id: 'inv-3-4', productId: 'prod-3', locationId: 'loc-4', quantity: 5, reserved: 0, rackSection: 'RACK-W02', lastAudited: '2026-10-21' },
  { id: 'inv-3-5', productId: 'prod-3', locationId: 'loc-5', quantity: 1, reserved: 0, rackSection: 'FLOR-M01', lastAudited: '2026-10-25' },

  // Selvedge Denim (prod-4)
  { id: 'inv-4-1', productId: 'prod-4', locationId: 'loc-1', quantity: 420, reserved: 40, rackSection: 'RACK-D05', lastAudited: '2026-10-23' },
  { id: 'inv-4-2', productId: 'prod-4', locationId: 'loc-2', quantity: 64, reserved: 8, rackSection: 'FLOR-D01', lastAudited: '2026-10-26' },
  { id: 'inv-4-3', productId: 'prod-4', locationId: 'loc-3', quantity: 42, reserved: 3, rackSection: 'FLOR-D02', lastAudited: '2026-10-27' },
  { id: 'inv-4-4', productId: 'prod-4', locationId: 'loc-4', quantity: 110, reserved: 0, rackSection: 'RACK-W05', lastAudited: '2026-10-20' },
  { id: 'inv-4-5', productId: 'prod-4', locationId: 'loc-5', quantity: 35, reserved: 2, rackSection: 'FLOR-M04', lastAudited: '2026-10-25' },

  // Gabardine Trench (prod-5)
  { id: 'inv-5-1', productId: 'prod-5', locationId: 'loc-1', quantity: 14, reserved: 4, rackSection: 'RACK-C08', lastAudited: '2026-10-26' },
  { id: 'inv-5-2', productId: 'prod-5', locationId: 'loc-2', quantity: 3, reserved: 0, rackSection: 'FLOR-T05', lastAudited: '2026-10-27' },
  { id: 'inv-5-3', productId: 'prod-5', locationId: 'loc-3', quantity: 2, reserved: 0, rackSection: 'FLOR-T04', lastAudited: '2026-10-27' },
  { id: 'inv-5-4', productId: 'prod-5', locationId: 'loc-4', quantity: 0, reserved: 0, rackSection: 'RACK-W01', lastAudited: '2026-10-19' },
  { id: 'inv-5-5', productId: 'prod-5', locationId: 'loc-5', quantity: 1, reserved: 0, rackSection: 'FLOR-M03', lastAudited: '2026-10-25' },

  // French Linen (prod-6)
  { id: 'inv-6-1', productId: 'prod-6', locationId: 'loc-1', quantity: 310, reserved: 15, rackSection: 'RACK-D02', lastAudited: '2026-10-22' },
  { id: 'inv-6-2', productId: 'prod-6', locationId: 'loc-2', quantity: 45, reserved: 2, rackSection: 'FLOR-L01', lastAudited: '2026-10-26' },
  { id: 'inv-6-3', productId: 'prod-6', locationId: 'loc-3', quantity: 32, reserved: 4, rackSection: 'FLOR-L02', lastAudited: '2026-10-27' },
  { id: 'inv-6-4', productId: 'prod-6', locationId: 'loc-4', quantity: 72, reserved: 0, rackSection: 'RACK-W06', lastAudited: '2026-10-21' },
  { id: 'inv-6-5', productId: 'prod-6', locationId: 'loc-5', quantity: 28, reserved: 0, rackSection: 'FLOR-M06', lastAudited: '2026-10-25' },

  // Chelsea Boot (prod-7)
  { id: 'inv-7-1', productId: 'prod-7', locationId: 'loc-1', quantity: 145, reserved: 12, rackSection: 'RACK-SH01', lastAudited: '2026-10-23' },
  { id: 'inv-7-2', productId: 'prod-7', locationId: 'loc-2', quantity: 18, reserved: 1, rackSection: 'FLOR-SH01', lastAudited: '2026-10-26' },
  { id: 'inv-7-3', productId: 'prod-7', locationId: 'loc-3', quantity: 12, reserved: 0, rackSection: 'FLOR-SH02', lastAudited: '2026-10-27' },
  { id: 'inv-7-4', productId: 'prod-7', locationId: 'loc-4', quantity: 29, reserved: 0, rackSection: 'RACK-W10', lastAudited: '2026-10-20' },
  { id: 'inv-7-5', productId: 'prod-7', locationId: 'loc-5', quantity: 8, reserved: 0, rackSection: 'FLOR-M08', lastAudited: '2026-10-25' },

  // Slip Dress (prod-8)
  { id: 'inv-8-1', productId: 'prod-8', locationId: 'loc-1', quantity: 8, reserved: 2, rackSection: 'RACK-DR01', lastAudited: '2026-10-25' },
  { id: 'inv-8-2', productId: 'prod-8', locationId: 'loc-2', quantity: 3, reserved: 1, rackSection: 'FLOR-DR01', lastAudited: '2026-10-26' },
  { id: 'inv-8-3', productId: 'prod-8', locationId: 'loc-3', quantity: 2, reserved: 0, rackSection: 'FLOR-DR02', lastAudited: '2026-10-27' },
  { id: 'inv-8-4', productId: 'prod-8', locationId: 'loc-4', quantity: 1, reserved: 0, rackSection: 'RACK-W03', lastAudited: '2026-10-22' },
  { id: 'inv-8-5', productId: 'prod-8', locationId: 'loc-5', quantity: 0, reserved: 0, rackSection: 'FLOR-M09', lastAudited: '2026-10-25' },

  // Leather Tote (prod-9)
  { id: 'inv-9-1', productId: 'prod-9', locationId: 'loc-1', quantity: 88, reserved: 6, rackSection: 'RACK-AC01', lastAudited: '2026-10-24' },
  { id: 'inv-9-2', productId: 'prod-9', locationId: 'loc-2', quantity: 16, reserved: 3, rackSection: 'FLOR-AC01', lastAudited: '2026-10-26' },
  { id: 'inv-9-3', productId: 'prod-9', locationId: 'loc-3', quantity: 11, reserved: 0, rackSection: 'FLOR-AC02', lastAudited: '2026-10-27' },
  { id: 'inv-9-4', productId: 'prod-9', locationId: 'loc-4', quantity: 20, reserved: 0, rackSection: 'RACK-W11', lastAudited: '2026-10-21' },
  { id: 'inv-9-5', productId: 'prod-9', locationId: 'loc-5', quantity: 9, reserved: 1, rackSection: 'FLOR-M10', lastAudited: '2026-10-25' },

  // Boucle Cardigan (prod-10)
  { id: 'inv-10-1', productId: 'prod-10', locationId: 'loc-1', quantity: 210, reserved: 18, rackSection: 'RACK-B07', lastAudited: '2026-10-24' },
  { id: 'inv-10-2', productId: 'prod-10', locationId: 'loc-2', quantity: 26, reserved: 2, rackSection: 'FLOR-K05', lastAudited: '2026-10-26' },
  { id: 'inv-10-3', productId: 'prod-10', locationId: 'loc-3', quantity: 19, reserved: 0, rackSection: 'FLOR-K06', lastAudited: '2026-10-27' },
  { id: 'inv-10-4', productId: 'prod-10', locationId: 'loc-4', quantity: 48, reserved: 0, rackSection: 'RACK-W09', lastAudited: '2026-10-20' },
  { id: 'inv-10-5', productId: 'prod-10', locationId: 'loc-5', quantity: 14, reserved: 0, rackSection: 'FLOR-M11', lastAudited: '2026-10-25' },

  // Lambskin Trucker Jacket (prod-11)
  { id: 'inv-11-1', productId: 'prod-11', locationId: 'loc-1', quantity: 5, reserved: 2, rackSection: 'RACK-C12', lastAudited: '2026-10-26' },
  { id: 'inv-11-2', productId: 'prod-11', locationId: 'loc-2', quantity: 2, reserved: 1, rackSection: 'FLOR-T08', lastAudited: '2026-10-26' },
  { id: 'inv-11-3', productId: 'prod-11', locationId: 'loc-3', quantity: 1, reserved: 0, rackSection: 'FLOR-T09', lastAudited: '2026-10-27' },
  { id: 'inv-11-4', productId: 'prod-11', locationId: 'loc-4', quantity: 1, reserved: 0, rackSection: 'RACK-W04', lastAudited: '2026-10-22' },
  { id: 'inv-11-5', productId: 'prod-11', locationId: 'loc-5', quantity: 0, reserved: 0, rackSection: 'FLOR-M12', lastAudited: '2026-10-25' },

  // Supima Heavy Crewneck (prod-12)
  { id: 'inv-12-1', productId: 'prod-12', locationId: 'loc-1', quantity: 820, reserved: 50, rackSection: 'RACK-A09', lastAudited: '2026-10-25' },
  { id: 'inv-12-2', productId: 'prod-12', locationId: 'loc-2', quantity: 95, reserved: 10, rackSection: 'FLOR-S09', lastAudited: '2026-10-26' },
  { id: 'inv-12-3', productId: 'prod-12', locationId: 'loc-3', quantity: 70, reserved: 5, rackSection: 'FLOR-S10', lastAudited: '2026-10-27' },
  { id: 'inv-12-4', productId: 'prod-12', locationId: 'loc-4', quantity: 180, reserved: 0, rackSection: 'RACK-W15', lastAudited: '2026-10-21' },
  { id: 'inv-12-5', productId: 'prod-12', locationId: 'loc-5', quantity: 58, reserved: 2, rackSection: 'FLOR-M14', lastAudited: '2026-10-25' }
];

export const INITIAL_REQUESTS: StockRequest[] = [
  {
    id: 'req-101',
    requestNumber: 'REQ-2026-0891',
    fromLocationId: 'loc-2',
    toLocationId: 'loc-1',
    productId: 'prod-3',
    productName: 'Structured Double-Breasted Wool Blazer',
    sku: 'FSH-BLZ-03',
    size: '40R',
    quantity: 15,
    status: 'pending',
    requestDate: '2026-10-27',
    requestedBy: 'Elena Rostova (Store Mgr)',
    priority: 'urgent',
    notes: 'Low stock ahead of autumn capsule launch event.'
  },
  {
    id: 'req-102',
    requestNumber: 'REQ-2026-0892',
    fromLocationId: 'loc-3',
    toLocationId: 'loc-1',
    productId: 'prod-8',
    productName: 'Bias-Cut Silk Charmeuse Slip Dress',
    sku: 'FSH-DRS-08',
    size: 'M',
    quantity: 12,
    status: 'approved',
    requestDate: '2026-10-26',
    requestedBy: 'Julian Chen (Lead Stylist)',
    priority: 'normal',
    notes: 'SoHo weekend display allocation.'
  },
  {
    id: 'req-103',
    requestNumber: 'REQ-2026-0893',
    fromLocationId: 'loc-5',
    toLocationId: 'loc-1',
    productId: 'prod-5',
    productName: 'Water-Resistant Cotton Gabardine Trench',
    sku: 'FSH-TRC-05',
    size: 'S',
    quantity: 8,
    status: 'pending',
    requestDate: '2026-10-28',
    requestedBy: 'David Alverez',
    priority: 'urgent',
    notes: 'VIP customer reserved orders pending.'
  },
  {
    id: 'req-104',
    requestNumber: 'REQ-2026-0888',
    fromLocationId: 'loc-4',
    toLocationId: 'loc-1',
    productId: 'prod-4',
    productName: '13.5oz Selvedge Tapered Denim',
    sku: 'FSH-DNM-04',
    size: '32/32',
    quantity: 40,
    status: 'dispatched',
    requestDate: '2026-10-25',
    requestedBy: 'Sarah Jenkins',
    priority: 'normal',
    notes: 'Replenishing core denim sizes.'
  },
  {
    id: 'req-105',
    requestNumber: 'REQ-2026-0885',
    fromLocationId: 'loc-3',
    toLocationId: 'loc-1',
    productId: 'prod-11',
    productName: 'Lambskin Suede Trucker Jacket',
    sku: 'FSH-JKT-11',
    size: 'L',
    quantity: 6,
    status: 'rejected',
    requestDate: '2026-10-23',
    requestedBy: 'Julian Chen',
    priority: 'low',
    notes: 'Warehouse safety reserve threshold reached; rejected by CDC Alpha.'
  }
];

export const INITIAL_TRANSFERS: StockTransfer[] = [
  {
    id: 'trf-201',
    transferNumber: 'TRF-MET-NY-7701',
    originLocationId: 'loc-1',
    destinationLocationId: 'loc-2',
    productId: 'prod-4',
    productName: '13.5oz Selvedge Tapered Denim',
    sku: 'FSH-DNM-04',
    quantity: 35,
    status: 'in_transit',
    carrier: 'Velox Fashion Express Logistics',
    trackingNumber: 'VLX-992-4810-US',
    departureDate: '2026-10-27 08:30',
    estimatedArrival: '2026-10-29 14:00',
    initiatedBy: 'Marcus Vance'
  },
  {
    id: 'trf-202',
    transferNumber: 'TRF-MET-SOHO-7702',
    originLocationId: 'loc-1',
    destinationLocationId: 'loc-3',
    productId: 'prod-1',
    productName: 'Mulberry Silk Relaxed Camp Shirt',
    sku: 'FSH-SLK-01',
    quantity: 25,
    status: 'dispatched',
    carrier: 'NYC Courier Prime',
    trackingNumber: 'NYCP-4109-88',
    departureDate: '2026-10-28 09:15',
    estimatedArrival: '2026-10-28 17:00',
    initiatedBy: 'Marcus Vance'
  },
  {
    id: 'trf-203',
    transferNumber: 'TRF-OUT-MET-7698',
    originLocationId: 'loc-4',
    destinationLocationId: 'loc-1',
    productId: 'prod-12',
    productName: 'Egyptian Supima Heavy Crewneck T-Shirt',
    sku: 'FSH-TEE-12',
    quantity: 60,
    status: 'received',
    carrier: 'Midland Freight Rail',
    trackingNumber: 'MFR-8812-901',
    departureDate: '2026-10-23 11:00',
    estimatedArrival: '2026-10-25 10:00',
    initiatedBy: 'Sarah Jenkins'
  },
  {
    id: 'trf-204',
    transferNumber: 'TRF-DWTN-MARN-7704',
    originLocationId: 'loc-2',
    destinationLocationId: 'loc-5',
    productId: 'prod-7',
    productName: 'Tuscan Waxed Leather Chelsea Boot',
    sku: 'FSH-BOT-07',
    quantity: 6,
    status: 'draft',
    carrier: 'Direct Van Logistics',
    trackingNumber: 'PENDING',
    departureDate: '2026-10-29 09:00',
    estimatedArrival: '2026-10-29 13:00',
    initiatedBy: 'Elena Rostova'
  }
];

export const INITIAL_TRANSACTIONS: StockTransaction[] = [
  {
    id: 'tx-001',
    timestamp: '2026-10-28 11:20 AM',
    type: 'Inbound',
    sku: 'FSH-TEE-12',
    productName: 'Egyptian Supima Heavy Crewneck T-Shirt',
    quantity: 150,
    locationId: 'loc-1',
    locationName: 'Central Distribution Center (CDC Alpha)',
    reference: 'PO-2026-4401',
    performedBy: 'Marcus Vance',
    reason: 'Scheduled Factory Container Receipt'
  },
  {
    id: 'tx-002',
    timestamp: '2026-10-28 09:45 AM',
    type: 'Transfer',
    sku: 'FSH-SLK-01',
    productName: 'Mulberry Silk Relaxed Camp Shirt',
    quantity: 25,
    locationId: 'loc-1',
    locationName: 'Central Distribution Center (CDC Alpha)',
    reference: 'TRF-MET-SOHO-7702',
    performedBy: 'Marcus Vance',
    reason: 'Store Replenishment Dispatch to SoHo'
  },
  {
    id: 'tx-003',
    timestamp: '2026-10-27 04:30 PM',
    type: 'Outbound',
    sku: 'FSH-DNM-04',
    productName: '13.5oz Selvedge Tapered Denim',
    quantity: 8,
    locationId: 'loc-2',
    locationName: 'Downtown Flagship Boutique',
    reference: 'POS-REC-90182',
    performedBy: 'Elena Rostova',
    reason: 'In-Store Retail Sales & Click-and-Collect'
  },
  {
    id: 'tx-004',
    timestamp: '2026-10-27 01:15 PM',
    type: 'Adjustment',
    sku: 'FSH-DRS-08',
    productName: 'Bias-Cut Silk Charmeuse Slip Dress',
    quantity: -1,
    locationId: 'loc-2',
    locationName: 'Downtown Flagship Boutique',
    reference: 'ADJ-DMG-044',
    performedBy: 'Elena Rostova',
    reason: 'Fitting Room Damage Write-off'
  },
  {
    id: 'tx-005',
    timestamp: '2026-10-26 05:00 PM',
    type: 'Inbound',
    sku: 'FSH-CSH-02',
    productName: 'Cashmere Heavyweight Turtleneck',
    quantity: 80,
    locationId: 'loc-1',
    locationName: 'Central Distribution Center (CDC Alpha)',
    reference: 'PO-2026-4390',
    performedBy: 'Marcus Vance',
    reason: 'Autumn Restock Shipment from Altai Fiber Guild'
  },
  {
    id: 'tx-006',
    timestamp: '2026-10-25 02:40 PM',
    type: 'Adjustment',
    sku: 'FSH-BLZ-03',
    productName: 'Structured Double-Breasted Wool Blazer',
    quantity: 2,
    locationId: 'loc-3',
    locationName: 'SoHo Concept Gallery',
    reference: 'ADJ-RET-109',
    performedBy: 'Julian Chen',
    reason: 'VIP Client Return (Pristine Condition Restocked)'
  }
];

export const APPLICATION_ROLES: AppRoleDefinition[] = [
  {
    title: 'Admin',
    badge: 'System Administrator',
    scope: 'Enterprise (All Warehouses & Stores)',
    responsibilities: [
      'Oversees global fashion catalog and SKU lifecycle governance',
      'Configures enterprise locations (warehouses, boutiques, outlet hubs)',
      'Governs role-based access control and user authorization',
      'Monitors system-wide audit compliance and exports transaction ledgers'
    ],
    permissions: [
      'Register, update, and archive fashion SKUs',
      'Configure wholesale costs, MSRP, and safety stock thresholds',
      'Add and manage warehouse & retail store profiles',
      'View & export system-wide transaction history and audit reports',
      'Configure backend REST endpoints and system parameters'
    ]
  },
  {
    title: 'Warehouse Manager',
    badge: 'Central Supply & Logistics',
    scope: 'Central Distribution Center (CDC Alpha) & Hubs',
    responsibilities: [
      'Oversees bulk inbound shipments from fabric and garment manufacturers',
      'Reviews and authorizes replenishment requests from retail boutique stores',
      'Dispatches inter-facility stock transfers and tracks freight manifests',
      'Conducts warehouse cycle count adjustments and reconciles physical stock'
    ],
    permissions: [
      'Review, approve, and reject store replenishment requests',
      'Dispatch approved orders and generate freight transfer manifests',
      'Initiate inter-facility stock transfers with carrier tracking codes',
      'Log factory receipts (inbound) and cycle count audit adjustments',
      'Update transfer statuses (Dispatched, In Transit)'
    ]
  },
  {
    title: 'Store Manager',
    badge: 'Retail Boutique Operations',
    scope: 'Assigned Retail Boutique / Storefront',
    responsibilities: [
      'Manages on-hand stock and sales display availability at the retail store',
      'Submits replenishment requests to Central Distribution when stock is low',
      'Inspects and confirms receipt of arriving inter-store transfers',
      'Reports damaged garments, fitting room write-offs, or client returns'
    ],
    permissions: [
      'Create and submit stock replenishment requests to Central Warehouse',
      'Confirm receipt of inbound transfers (automatically updates local floor stock)',
      'Log local inventory adjustments for damaged items or customer returns',
      'Monitor local store inventory levels and low-stock safety radar',
      'View boutique-specific transaction history'
    ]
  },
  {
    title: 'Store Staff',
    badge: 'Floor & Inventory Associate',
    scope: 'Retail Floor & Stockroom',
    responsibilities: [
      'Assists retail shoppers with size, fit, and color availability checks',
      'Scans barcodes and verifies garment shelf locations (rack/floor)',
      'Monitors floor display replenishment needs and drafts reorder items',
      'Verifies outbound units during point-of-sale customer fulfillments'
    ],
    permissions: [
      'Search product catalog, view garment details, and scan barcodes',
      'Check real-time on-hand stock across size variants for the assigned store',
      'Draft stock replenishment items for Store Manager review',
      'View store stock movements and recent delivery statuses'
    ]
  }
];
