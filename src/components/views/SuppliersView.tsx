import React, { useState, useEffect, useMemo, useCallback } from 'react';
import {
  Building2,
  Plus,
  Search,
  Eye,
  Edit,
  CheckCircle2,
  XCircle,
  AlertCircle,
  RefreshCw,
  Phone,
  Mail,
  MapPin,
  FileText,
  ShieldAlert,
  Power
} from 'lucide-react';
import { useInventory } from '../../context/InventoryContext';
import { api } from '../../services/api';
import { Supplier, CreateSupplierPayload, UpdateSupplierPayload } from '../../types/inventory';
import { canViewSuppliers, canManageSuppliers } from '../../utils/permissions';
import { Modal } from '../modals/Modal';

export const SuppliersView: React.FC = () => {
  const { currentUser, showToast } = useInventory();

  // Permissions
  const viewPermission = canViewSuppliers(currentUser);
  const managePermission = canManageSuppliers(currentUser);

  // Data states
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('all');

  // Modal states
  const [isRegisterModalOpen, setIsRegisterModalOpen] = useState<boolean>(false);
  const [isEditModalOpen, setIsEditModalOpen] = useState<boolean>(false);
  const [isDetailModalOpen, setIsDetailModalOpen] = useState<boolean>(false);
  const [selectedSupplier, setSelectedSupplier] = useState<Supplier | null>(null);

  // Form states - Registration
  const [formData, setFormData] = useState<CreateSupplierPayload>({
    supplier_name: '',
    contact_person: '',
    email: '',
    phone: '',
    address: '',
    city: '',
    state: '',
    pincode: '',
    gst_number: '',
    status: 'Active'
  });
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);

  // Form states - Edit
  const [editFormData, setEditFormData] = useState<UpdateSupplierPayload>({
    supplier_name: '',
    contact_person: '',
    email: '',
    phone: '',
    address: '',
    city: '',
    state: '',
    pincode: '',
    gst_number: ''
  });
  const [editFormError, setEditFormError] = useState<string | null>(null);
  const [isSubmittingEdit, setIsSubmittingEdit] = useState<boolean>(false);

  // Fetch suppliers list
  const loadSuppliers = useCallback(async () => {
    if (!viewPermission.allowed) {
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    try {
      const res = await api.getSuppliers({
        status: statusFilter !== 'all' ? statusFilter : undefined,
        search: searchQuery.trim() || undefined
      });
      if (res.success) {
        setSuppliers(res.suppliers || []);
      }
    } catch (err: any) {
      showToast(err.message || 'Failed to load suppliers');
    } finally {
      setIsLoading(false);
    }
  }, [viewPermission.allowed, statusFilter, searchQuery, showToast]);

  useEffect(() => {
    loadSuppliers();
  }, [loadSuppliers]);

  // KPI Calculations
  const metrics = useMemo(() => {
    const total = suppliers.length;
    const active = suppliers.filter((s) => s.status === 'Active').length;
    const inactive = suppliers.filter((s) => s.status === 'Inactive').length;
    const withGst = suppliers.filter((s) => Boolean(s.gst_number)).length;
    return { total, active, inactive, withGst };
  }, [suppliers]);

  // Filtered suppliers
  const filteredSuppliers = useMemo(() => {
    return suppliers.filter((s) => {
      const matchesStatus = statusFilter === 'all' || s.status === statusFilter;
      const q = searchQuery.toLowerCase().trim();
      const matchesSearch =
        !q ||
        s.supplier_name.toLowerCase().includes(q) ||
        s.supplier_id.toLowerCase().includes(q) ||
        s.contact_person.toLowerCase().includes(q) ||
        s.city.toLowerCase().includes(q) ||
        (s.gst_number && s.gst_number.toLowerCase().includes(q));
      return matchesStatus && matchesSearch;
    });
  }, [suppliers, statusFilter, searchQuery]);

  // Reset registration form
  const resetRegisterForm = () => {
    setFormData({
      supplier_name: '',
      contact_person: '',
      email: '',
      phone: '',
      address: '',
      city: '',
      state: '',
      pincode: '',
      gst_number: '',
      status: 'Active'
    });
    setFormError(null);
  };

  // Open Edit Modal
  const handleOpenEdit = (supplier: Supplier) => {
    setSelectedSupplier(supplier);
    setEditFormData({
      supplier_name: supplier.supplier_name,
      contact_person: supplier.contact_person,
      email: supplier.email,
      phone: supplier.phone,
      address: supplier.address,
      city: supplier.city,
      state: supplier.state,
      pincode: supplier.pincode,
      gst_number: supplier.gst_number || ''
    });
    setEditFormError(null);
    setIsEditModalOpen(true);
  };

  // Open Details Modal
  const handleOpenDetails = (supplier: Supplier) => {
    setSelectedSupplier(supplier);
    setIsDetailModalOpen(true);
  };

  // Handle Register Supplier
  const handleRegisterSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);

    // Basic frontend validation
    if (!formData.supplier_name.trim()) {
      setFormError('Supplier Name is required.');
      return;
    }
    if (!formData.contact_person.trim()) {
      setFormError('Contact Person is required.');
      return;
    }
    if (!formData.email.trim()) {
      setFormError('Email address is required.');
      return;
    }
    if (!formData.phone.trim()) {
      setFormError('Phone number is required.');
      return;
    }
    if (!formData.address.trim() || !formData.city.trim() || !formData.state.trim() || !formData.pincode.trim()) {
      setFormError('Complete address (Address, City, State, PIN Code) is required.');
      return;
    }

    setIsSubmitting(true);
    try {
      const payload: CreateSupplierPayload = {
        supplier_name: formData.supplier_name.trim(),
        contact_person: formData.contact_person.trim(),
        email: formData.email.trim(),
        phone: formData.phone.trim(),
        address: formData.address.trim(),
        city: formData.city.trim(),
        state: formData.state.trim(),
        pincode: formData.pincode.trim(),
        gst_number: formData.gst_number?.trim() || undefined,
        status: formData.status || 'Active'
      };

      const res = await api.createSupplier(payload);
      if (res.success) {
        showToast(`Supplier '${res.supplier.supplier_name}' registered successfully (${res.supplier.supplier_id}).`);
        setIsRegisterModalOpen(false);
        resetRegisterForm();
        loadSuppliers();
      }
    } catch (err: any) {
      setFormError(err.message || 'Failed to register supplier');
    } finally {
      setIsSubmitting(false);
    }
  };

  // Handle Edit Supplier
  const handleEditSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedSupplier) return;
    setEditFormError(null);

    setIsSubmittingEdit(true);
    try {
      const payload: UpdateSupplierPayload = {
        supplier_name: editFormData.supplier_name?.trim(),
        contact_person: editFormData.contact_person?.trim(),
        email: editFormData.email?.trim(),
        phone: editFormData.phone?.trim(),
        address: editFormData.address?.trim(),
        city: editFormData.city?.trim(),
        state: editFormData.state?.trim(),
        pincode: editFormData.pincode?.trim(),
        gst_number: editFormData.gst_number?.trim() || null
      };

      const res = await api.updateSupplier(selectedSupplier.supplier_id, payload);
      if (res.success) {
        showToast(`Supplier '${res.supplier.supplier_id}' updated successfully.`);
        setIsEditModalOpen(false);
        loadSuppliers();
      }
    } catch (err: any) {
      setEditFormError(err.message || 'Failed to update supplier');
    } finally {
      setIsSubmittingEdit(false);
    }
  };

  // Toggle Supplier Status (Active / Inactive)
  const handleToggleStatus = async (supplier: Supplier) => {
    const nextStatus = supplier.status === 'Active' ? 'Inactive' : 'Active';
    try {
      const res = await api.updateSupplierStatus(supplier.supplier_id, nextStatus);
      if (res.success) {
        showToast(`Supplier '${supplier.supplier_name}' is now ${nextStatus}.`);
        loadSuppliers();
        if (selectedSupplier?.supplier_id === supplier.supplier_id) {
          setSelectedSupplier(res.supplier);
        }
      }
    } catch (err: any) {
      showToast(err.message || `Failed to change status for ${supplier.supplier_id}`);
    }
  };

  // If unauthorized
  if (!viewPermission.allowed) {
    return (
      <div className="flex flex-col items-center justify-center p-12 bg-white rounded-2xl border border-black/[0.08] shadow-sm max-w-xl mx-auto my-12 text-center">
        <ShieldAlert className="w-16 h-16 text-rose-500 mb-4" />
        <h2 className="text-xl font-bold text-slate-900 mb-2">Access Restricted</h2>
        <p className="text-sm text-slate-600 mb-6">{viewPermission.reason}</p>
        <div className="p-3 bg-amber-50 rounded-xl border border-amber-200 text-xs text-amber-800 text-left">
          <strong>Security Policy:</strong> Supplier Registry is restricted to Platform Administrators and authorized Warehouse Managers.
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* View Header with macOS styling */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-black/[0.06]">
        <div>
          <div className="flex items-center gap-2">
            <span className="p-2 rounded-xl bg-purple-50 border border-purple-100/80 text-purple-600">
              <Building2 className="w-5 h-5" />
            </span>
            <div>
              <h1 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
                Suppliers Directory
                <span className="text-[11px] font-normal px-2 py-0.5 rounded-full bg-purple-50 text-purple-700 border border-purple-200">
                  E5.1 Master
                </span>
              </h1>
              <p className="text-xs text-slate-500">
                Register, manage and track active textile mills, manufacturers and approved vendors.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => loadSuppliers()}
            disabled={isLoading}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium text-slate-600 bg-white border border-slate-200/80 hover:bg-slate-50 shadow-sm transition-all disabled:opacity-50 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          {managePermission.allowed && (
            <button
              onClick={() => {
                resetRegisterForm();
                setIsRegisterModalOpen(true);
              }}
              className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 shadow-sm transition-all cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              Register Supplier
            </button>
          )}
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        {/* Total Suppliers */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">Total Suppliers</span>
            <Building2 className="w-4 h-4 text-purple-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-slate-900">{metrics.total}</span>
            <span className="text-xs text-slate-500">registered</span>
          </div>
        </div>

        {/* Active Suppliers */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">Active Vendors</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-emerald-700">{metrics.active}</span>
            <span className="text-xs text-slate-500">eligible for POs</span>
          </div>
        </div>

        {/* Inactive Suppliers */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">Inactive / On Hold</span>
            <XCircle className="w-4 h-4 text-amber-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-amber-700">{metrics.inactive}</span>
            <span className="text-xs text-slate-500">orders blocked</span>
          </div>
        </div>

        {/* GST Verified */}
        <div className="p-4 rounded-2xl bg-white border border-black/[0.06] shadow-sm">
          <div className="flex items-center justify-between text-slate-500 mb-2">
            <span className="text-xs font-medium uppercase tracking-wider">GST Registered</span>
            <FileText className="w-4 h-4 text-sky-500" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-sky-700">{metrics.withGst}</span>
            <span className="text-xs text-slate-500">tax compliant</span>
          </div>
        </div>
      </div>

      {/* No Active Supplier Warning Banner */}
      {metrics.total > 0 && metrics.active === 0 && (
        <div className="p-3.5 bg-amber-50 border border-amber-200/80 rounded-2xl flex items-center justify-between text-amber-900 text-xs">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-amber-600 flex-shrink-0" />
            <span>
              <strong>Warning:</strong> No suppliers are currently active. Purchase orders cannot be submitted or approved until at least one supplier is activated.
            </span>
          </div>
        </div>
      )}

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-3 p-3 bg-white rounded-2xl border border-black/[0.06] shadow-xs">
        <div className="relative w-full sm:w-80">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by ID, name, contact, GST, city..."
            className="w-full pl-9 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-slate-900 transition-all"
          />
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs font-medium text-slate-700 focus:outline-none focus:ring-1 focus:ring-slate-900 transition-all cursor-pointer"
          >
            <option value="all">All Statuses ({suppliers.length})</option>
            <option value="Active">Active ({metrics.active})</option>
            <option value="Inactive">Inactive ({metrics.inactive})</option>
          </select>
        </div>
      </div>

      {/* Suppliers Table */}
      <div className="bg-white rounded-2xl border border-black/[0.06] shadow-sm overflow-hidden">
        {isLoading ? (
          <div className="py-20 flex flex-col items-center justify-center text-slate-400 gap-3">
            <RefreshCw className="w-6 h-6 animate-spin text-purple-600" />
            <p className="text-xs font-medium">Loading supplier records...</p>
          </div>
        ) : filteredSuppliers.length === 0 ? (
          <div className="py-16 px-4 text-center">
            <Building2 className="w-12 h-12 text-slate-300 mx-auto mb-3" />
            <h3 className="text-sm font-bold text-slate-800 mb-1">
              {suppliers.length === 0 ? 'No Registered Suppliers Found' : 'No Matching Suppliers Found'}
            </h3>
            <p className="text-xs text-slate-500 max-w-md mx-auto mb-4">
              {suppliers.length === 0
                ? 'The production database currently has zero supplier records. Register approved fabric mills or vendors to begin issuing Purchase Orders and receiving inward stock.'
                : 'No supplier accounts matched the active search and status criteria.'}
            </p>
            {managePermission.allowed && suppliers.length === 0 && (
              <button
                onClick={() => {
                  resetRegisterForm();
                  setIsRegisterModalOpen(true);
                }}
                className="inline-flex items-center gap-1.5 px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold rounded-xl shadow-sm transition-all cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                Register First Supplier
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50/80 border-b border-slate-200/60 text-slate-500 font-semibold uppercase tracking-wider text-[10px]">
                <tr>
                  <th className="py-3 px-4">Supplier</th>
                  <th className="py-3 px-4">Contact</th>
                  <th className="py-3 px-4">Location</th>
                  <th className="py-3 px-4">GST Number</th>
                  <th className="py-3 px-4 text-center">Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredSuppliers.map((supplier) => (
                  <tr key={supplier.supplier_id} className="hover:bg-slate-50/50 transition">
                    <td className="py-3.5 px-4">
                      <div className="font-semibold text-slate-900">{supplier.supplier_name}</div>
                      <div className="text-[10px] text-slate-400 font-mono">{supplier.supplier_id}</div>
                    </td>
                    <td className="py-3.5 px-4">
                      <div className="font-medium text-slate-800">{supplier.contact_person}</div>
                      <div className="text-[10px] text-slate-500 flex items-center gap-1 mt-0.5">
                        <Mail className="w-3 h-3 text-slate-400" />
                        <span>{supplier.email}</span>
                      </div>
                      <div className="text-[10px] text-slate-500 flex items-center gap-1 mt-0.5">
                        <Phone className="w-3 h-3 text-slate-400" />
                        <span>{supplier.phone}</span>
                      </div>
                    </td>
                    <td className="py-3.5 px-4">
                      <div className="font-medium text-slate-700">{supplier.city}, {supplier.state}</div>
                      <div className="text-[10px] text-slate-400 font-mono">PIN: {supplier.pincode}</div>
                    </td>
                    <td className="py-3.5 px-4">
                      {supplier.gst_number ? (
                        <span className="font-mono font-medium text-[11px] text-slate-700 bg-slate-100 px-2 py-0.5 rounded">
                          {supplier.gst_number}
                        </span>
                      ) : (
                        <span className="text-[10px] text-slate-400 italic">Not Provided</span>
                      )}
                    </td>
                    <td className="py-3.5 px-4 text-center">
                      <span
                        className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-semibold border ${
                          supplier.status === 'Active'
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                            : 'bg-zinc-100 text-zinc-600 border-zinc-200'
                        }`}
                      >
                        {supplier.status === 'Active' ? (
                          <CheckCircle2 className="w-3 h-3 text-emerald-500" />
                        ) : (
                          <XCircle className="w-3 h-3 text-zinc-400" />
                        )}
                        {supplier.status}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-right space-x-1 whitespace-nowrap">
                      {/* View Details */}
                      <button
                        onClick={() => handleOpenDetails(supplier)}
                        className="px-2 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-[11px] font-medium transition cursor-pointer"
                        title="View Full Supplier Details"
                      >
                        <Eye className="w-3 h-3 inline mr-1 text-slate-400" />
                        Details
                      </button>

                      {/* Edit Supplier */}
                      {managePermission.allowed && (
                        <button
                          onClick={() => handleOpenEdit(supplier)}
                          className="px-2 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-[11px] font-medium transition cursor-pointer"
                          title="Edit Supplier Profile"
                        >
                          <Edit className="w-3 h-3 inline mr-1 text-slate-400" />
                          Edit
                        </button>
                      )}

                      {/* Status Toggle */}
                      {managePermission.allowed && (
                        <button
                          onClick={() => handleToggleStatus(supplier)}
                          className={`px-2 py-1 rounded-lg text-[11px] font-medium transition cursor-pointer border ${
                            supplier.status === 'Active'
                              ? 'bg-amber-50 hover:bg-amber-100 text-amber-700 border-amber-200'
                              : 'bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border-emerald-200'
                          }`}
                          title={supplier.status === 'Active' ? 'Deactivate Supplier' : 'Activate Supplier'}
                        >
                          <Power className="w-3 h-3 inline mr-1" />
                          {supplier.status === 'Active' ? 'Deactivate' : 'Activate'}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* MODAL 1: REGISTER NEW SUPPLIER */}
      <Modal
        isOpen={isRegisterModalOpen}
        onClose={() => setIsRegisterModalOpen(false)}
        maxWidth="max-w-2xl"
        icon={<Building2 className="w-5 h-5 text-purple-600" />}
        title="Register New Supplier"
        formProps={{ onSubmit: handleRegisterSubmit }}
        footer={
          <div className="flex justify-end gap-2 w-full">
            <button
              type="button"
              onClick={() => setIsRegisterModalOpen(false)}
              className="px-3 py-1.5 border border-slate-200 rounded-xl text-xs text-slate-600 hover:bg-slate-50 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="px-4 py-1.5 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-semibold disabled:opacity-50 transition cursor-pointer"
            >
              {isSubmitting ? 'Registering...' : 'Register Supplier'}
            </button>
          </div>
        }
      >
        <div className="space-y-4">
          {formError && (
            <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-rose-700 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <span>{formError}</span>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Supplier / Mill Name <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                value={formData.supplier_name}
                onChange={(e) => setFormData({ ...formData, supplier_name: e.target.value })}
                placeholder="e.g. Bombay Dyeing & Mfg Co"
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Contact Person <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                value={formData.contact_person}
                onChange={(e) => setFormData({ ...formData, contact_person: e.target.value })}
                placeholder="e.g. Rajesh Khurana"
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Email Address <span className="text-rose-500">*</span>
              </label>
              <input
                type="email"
                required
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                placeholder="vendor@textiles.com"
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Phone Number <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                value={formData.phone}
                onChange={(e) => setFormData({ ...formData, phone: e.target.value })}
                placeholder="+91 98200 12345"
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Factory / Mill Address <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              required
              value={formData.address}
              onChange={(e) => setFormData({ ...formData, address: e.target.value })}
              placeholder="Plot 45, MIDC Industrial Area"
              className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                City <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                value={formData.city}
                onChange={(e) => setFormData({ ...formData, city: e.target.value })}
                placeholder="Mumbai"
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                State <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                value={formData.state}
                onChange={(e) => setFormData({ ...formData, state: e.target.value })}
                placeholder="Maharashtra"
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                PIN Code <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                value={formData.pincode}
                onChange={(e) => setFormData({ ...formData, pincode: e.target.value })}
                placeholder="400013"
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                GST Number <span className="text-slate-400 font-normal">(Optional)</span>
              </label>
              <input
                type="text"
                value={formData.gst_number || ''}
                onChange={(e) => setFormData({ ...formData, gst_number: e.target.value.toUpperCase() })}
                placeholder="27AAATC1234F1Z1"
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs font-mono focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Initial Account Status
              </label>
              <select
                value={formData.status}
                onChange={(e) => setFormData({ ...formData, status: e.target.value as 'Active' | 'Inactive' })}
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs font-medium text-slate-700 focus:outline-none focus:ring-1 focus:ring-slate-900"
              >
                <option value="Active">Active (Eligible for POs immediately)</option>
                <option value="Inactive">Inactive (Onboarding / Verification Hold)</option>
              </select>
            </div>
          </div>
        </div>
      </Modal>

      {/* MODAL 2: EDIT SUPPLIER */}
      <Modal
        isOpen={isEditModalOpen}
        onClose={() => setIsEditModalOpen(false)}
        maxWidth="max-w-2xl"
        icon={<Edit className="w-5 h-5 text-slate-900" />}
        title={`Edit Supplier ${selectedSupplier?.supplier_id || ''}`}
        formProps={{ onSubmit: handleEditSubmit }}
        footer={
          <div className="flex justify-end gap-2 w-full">
            <button
              type="button"
              onClick={() => setIsEditModalOpen(false)}
              className="px-3 py-1.5 border border-slate-200 rounded-xl text-xs text-slate-600 hover:bg-slate-50 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmittingEdit}
              className="px-4 py-1.5 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-semibold disabled:opacity-50 transition cursor-pointer"
            >
              {isSubmittingEdit ? 'Saving...' : 'Save Changes'}
            </button>
          </div>
        }
      >
        <div className="space-y-4">
          {editFormError && (
            <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-rose-700 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <span>{editFormError}</span>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Supplier Name <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                value={editFormData.supplier_name || ''}
                onChange={(e) => setEditFormData({ ...editFormData, supplier_name: e.target.value })}
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Contact Person <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                value={editFormData.contact_person || ''}
                onChange={(e) => setEditFormData({ ...editFormData, contact_person: e.target.value })}
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Email Address <span className="text-rose-500">*</span>
              </label>
              <input
                type="email"
                required
                value={editFormData.email || ''}
                onChange={(e) => setEditFormData({ ...editFormData, email: e.target.value })}
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Phone Number <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                value={editFormData.phone || ''}
                onChange={(e) => setEditFormData({ ...editFormData, phone: e.target.value })}
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Address <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              required
              value={editFormData.address || ''}
              onChange={(e) => setEditFormData({ ...editFormData, address: e.target.value })}
              className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                City <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                value={editFormData.city || ''}
                onChange={(e) => setEditFormData({ ...editFormData, city: e.target.value })}
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                State <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                value={editFormData.state || ''}
                onChange={(e) => setEditFormData({ ...editFormData, state: e.target.value })}
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                PIN Code <span className="text-rose-500">*</span>
              </label>
              <input
                type="text"
                required
                value={editFormData.pincode || ''}
                onChange={(e) => setEditFormData({ ...editFormData, pincode: e.target.value })}
                className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              GST Number
            </label>
            <input
              type="text"
              value={editFormData.gst_number || ''}
              onChange={(e) => setEditFormData({ ...editFormData, gst_number: e.target.value.toUpperCase() })}
              placeholder="27AAATC1234F1Z1"
              className="w-full px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs font-mono focus:outline-none focus:ring-1 focus:ring-slate-900"
            />
          </div>
        </div>
      </Modal>

      {/* MODAL 3: SUPPLIER DETAILS VIEW */}
      {selectedSupplier && (
        <Modal
          isOpen={isDetailModalOpen}
          onClose={() => setIsDetailModalOpen(false)}
          maxWidth="max-w-xl"
          icon={<Building2 className="w-5 h-5 text-purple-600" />}
          title={`Supplier Profile: ${selectedSupplier.supplier_name}`}
          footer={
            <div className="flex justify-between items-center w-full">
              <span className="text-[11px] text-slate-400 font-mono">
                ID: {selectedSupplier.supplier_id}
              </span>
              <button
                type="button"
                onClick={() => setIsDetailModalOpen(false)}
                className="px-3.5 py-1.5 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-medium cursor-pointer"
              >
                Close
              </button>
            </div>
          }
        >
          <div className="space-y-4">
            <div className="flex items-center justify-between p-3 bg-slate-50 rounded-xl border border-slate-200/60">
              <div>
                <span className="text-[10px] text-slate-400 uppercase font-semibold tracking-wider">Account Status</span>
                <div className="flex items-center gap-1.5 mt-0.5">
                  <span
                    className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                      selectedSupplier.status === 'Active'
                        ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                        : 'bg-zinc-100 text-zinc-600 border border-zinc-200'
                    }`}
                  >
                    {selectedSupplier.status}
                  </span>
                </div>
              </div>

              {managePermission.allowed && (
                <button
                  onClick={() => handleToggleStatus(selectedSupplier)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-medium border transition cursor-pointer ${
                    selectedSupplier.status === 'Active'
                      ? 'bg-amber-50 hover:bg-amber-100 text-amber-700 border-amber-200'
                      : 'bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border-emerald-200'
                  }`}
                >
                  <Power className="w-3.5 h-3.5 inline mr-1" />
                  {selectedSupplier.status === 'Active' ? 'Set Inactive' : 'Set Active'}
                </button>
              )}
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="p-3 bg-slate-50/70 rounded-xl border border-slate-200/50">
                <span className="text-slate-400 font-medium block mb-1">Contact Representative</span>
                <span className="font-semibold text-slate-900 block">{selectedSupplier.contact_person}</span>
                <span className="text-slate-600 block mt-0.5">{selectedSupplier.phone}</span>
                <span className="text-slate-600 block">{selectedSupplier.email}</span>
              </div>

              <div className="p-3 bg-slate-50/70 rounded-xl border border-slate-200/50">
                <span className="text-slate-400 font-medium block mb-1">Location Details</span>
                <span className="text-slate-700 block">{selectedSupplier.address}</span>
                <span className="font-semibold text-slate-900 block mt-0.5">
                  {selectedSupplier.city}, {selectedSupplier.state} - {selectedSupplier.pincode}
                </span>
              </div>
            </div>

            <div className="p-3 bg-slate-50/70 rounded-xl border border-slate-200/50 text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-slate-400">GST Registration:</span>
                <span className="font-mono font-medium text-slate-800">
                  {selectedSupplier.gst_number || 'Unregistered / Exempt'}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Onboarded By:</span>
                <span className="text-slate-700 font-medium">{selectedSupplier.created_by}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Registration Date:</span>
                <span className="text-slate-700">{selectedSupplier.created_at}</span>
              </div>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
};
