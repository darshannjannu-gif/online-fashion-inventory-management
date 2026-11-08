import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { api } from '../../services/api';
import { AuthUser } from '../../types/inventory';
import { canManageUsers } from '../../utils/permissions';
import { APPLICATION_ROLES } from '../../data/mockData';
import {
  Shield,
  UserPlus,
  Users,
  Search,
  Filter,
  CheckCircle2,
  XCircle,
  AlertCircle,
  KeyRound,
  Building2,
  Lock,
  RefreshCw,
  UserCheck,
  Check,
  X,
  Layers,
  HelpCircle,
  ShieldAlert,
  Loader2
} from 'lucide-react';

export const UsersView: React.FC = () => {
  const { currentUser, showToast, locations } = useInventory();

  const [activeTab, setActiveTab] = useState<'accounts' | 'matrix'>('accounts');
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [isLoadingUsers, setIsLoadingUsers] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [roleFilter, setRoleFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');

  // Create User Modal state
  const [isCreateModalOpen, setIsCreateModalOpen] = useState<boolean>(false);
  const [createUsername, setCreateUsername] = useState<string>('');
  const [createPassword, setCreatePassword] = useState<string>('');
  const [createFullName, setCreateFullName] = useState<string>('');
  const [createEmail, setCreateEmail] = useState<string>('');
  const [createRole, setCreateRole] = useState<string>('Store Staff');
  const [createFacility, setCreateFacility] = useState<string>('ST01');
  const [isCreating, setIsCreating] = useState<boolean>(false);
  const [createError, setCreateError] = useState<string | null>(null);

  // Reset Password Modal state
  const [isResetModalOpen, setIsResetModalOpen] = useState<boolean>(false);
  const [resetTargetUser, setResetTargetUser] = useState<AuthUser | null>(null);
  const [newPasswordInput, setNewPasswordInput] = useState<string>('');
  const [autoGenPass, setAutoGenPass] = useState<boolean>(true);
  const [tempPassAlert, setTempPassAlert] = useState<string | null>(null);
  const [isResetting, setIsResetting] = useState<boolean>(false);
  const [resetError, setResetError] = useState<string | null>(null);

  const isAdmin = currentUser?.role === 'Admin';

  const loadUsers = useCallback(async () => {
    if (!isAdmin) {
      setIsLoadingUsers(false);
      return;
    }
    setIsLoadingUsers(true);
    try {
      const res = await api.getUsers();
      if (res && Array.isArray(res.users)) {
        setUsers(res.users);
      }
    } catch (err: any) {
      console.error('Failed to load users:', err);
    } finally {
      setIsLoadingUsers(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  // Filtered users list
  const filteredUsers = useMemo(() => {
    return users.filter((u) => {
      const q = searchQuery.toLowerCase().trim();
      const matchesSearch =
        !q ||
        u.username.toLowerCase().includes(q) ||
        (u.full_name && u.full_name.toLowerCase().includes(q)) ||
        (u.email && u.email.toLowerCase().includes(q));

      const matchesRole = roleFilter === 'all' || u.role === roleFilter;
      const matchesStatus = statusFilter === 'all' || u.status === statusFilter;

      return matchesSearch && matchesRole && matchesStatus;
    });
  }, [users, searchQuery, roleFilter, statusFilter]);

  // Handle user creation
  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!createUsername.trim() || !createPassword || !createRole) {
      setCreateError('Username, password, and role are required.');
      return;
    }
    if (createPassword.length < 8) {
      setCreateError('Password must be at least 8 characters long.');
      return;
    }
    setCreateError(null);
    setIsCreating(true);

    try {
      const res = await api.createUser({
        username: createUsername.trim().toLowerCase(),
        password: createPassword,
        role: createRole,
        facility_id: createFacility,
        full_name: createFullName.trim() || undefined,
        email: createEmail.trim() || undefined
      });

      showToast(res.message || 'User created successfully.');
      setIsCreateModalOpen(false);
      setCreateUsername('');
      setCreatePassword('');
      setCreateFullName('');
      setCreateEmail('');
      setCreateRole('Store Staff');
      setCreateFacility('ST01');
      await loadUsers();
    } catch (err: any) {
      setCreateError(err.message || 'Failed to create user account.');
    } finally {
      setIsCreating(false);
    }
  };

  // Handle user status toggle
  const handleStatusChange = async (userId: string, newStatus: 'Active' | 'Inactive' | 'Suspended') => {
    try {
      const res = await api.updateUserStatus(userId, newStatus);
      showToast(res.message);
      setUsers((prev) =>
        prev.map((u) => (u.user_id === userId ? { ...u, status: newStatus } : u))
      );
    } catch (err: any) {
      showToast(`Status update failed: ${err.message}`);
    }
  };

  // Handle password reset
  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resetTargetUser) return;

    if (!autoGenPass && (!newPasswordInput || newPasswordInput.length < 8)) {
      setResetError('New password must be at least 8 characters long.');
      return;
    }

    setResetError(null);
    setIsResetting(true);

    try {
      const res = await api.resetUserPassword(
        resetTargetUser.user_id,
        autoGenPass ? undefined : newPasswordInput
      );

      if (res.temporary_password) {
        setTempPassAlert(res.temporary_password);
        showToast('Temporary password generated.');
      } else {
        showToast(res.message);
        setIsResetModalOpen(false);
      }
      setNewPasswordInput('');
    } catch (err: any) {
      setResetError(err.message || 'Failed to reset password.');
    } finally {
      setIsResetting(false);
    }
  };

  // Role permissions matrix data
  const workflowMatrix = [
    { action: 'Register & Archive Fashion SKUs', admin: true, warehouseMgr: false, storeMgr: false, storeStaff: false },
    { action: 'Set Cost, MSRP & Safety Thresholds', admin: true, warehouseMgr: false, storeMgr: false, storeStaff: false },
    { action: 'Review Store Replenishment Requests', admin: true, warehouseMgr: true, storeMgr: false, storeStaff: false },
    { action: 'Approve & Dispatch Replenishment Orders', admin: true, warehouseMgr: true, storeMgr: false, storeStaff: false },
    { action: 'Submit Store Replenishment Requests', admin: true, warehouseMgr: false, storeMgr: true, storeStaff: false },
    { action: 'Initiate Inter-Facility Stock Transfers', admin: true, warehouseMgr: true, storeMgr: true, storeStaff: false },
    { action: 'Confirm Inbound Transfer Receipt', admin: true, warehouseMgr: true, storeMgr: true, storeStaff: false },
    { action: 'Log Local Fitting Damage / Client Return', admin: true, warehouseMgr: false, storeMgr: true, storeStaff: false },
    { action: 'Log Bulk Factory Receipt & Warehouse Audit', admin: true, warehouseMgr: true, storeMgr: false, storeStaff: false },
    { action: 'Barcode Lookup & Real-Time Stock Search', admin: true, warehouseMgr: true, storeMgr: true, storeStaff: true },
    { action: 'Run Stock Consistency Engine Audit', admin: true, warehouseMgr: true, storeMgr: true, storeStaff: false },
    { action: 'Reconcile Consistency Drift & Stale Reservations', admin: true, warehouseMgr: true, storeMgr: false, storeStaff: false },
    { action: 'Manage User Accounts & Reset Passwords', admin: true, warehouseMgr: false, storeMgr: false, storeStaff: false }
  ];

  return (
    <div className="space-y-6 animate-mac-fade text-left">
      {/* View Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900 flex items-center gap-2">
            <span>Identity & Access Management</span>
            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200">
              E4 Stage 3 • Live RBAC
            </span>
            {isAdmin && (
              <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 flex items-center gap-1">
                <Shield className="w-3 h-3 text-emerald-600" />
                <span>Admin Portal</span>
              </span>
            )}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Cryptographically enforced role permissions, facility scope boundaries, and centralized credential administration.
          </p>
        </div>

        {/* Tab & Action Bar */}
        <div className="flex items-center gap-2.5">
          <div className="flex items-center p-1 bg-slate-100 rounded-xl">
            <button
              onClick={() => setActiveTab('accounts')}
              className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-all ${
                activeTab === 'accounts' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              User Accounts
            </button>
            <button
              onClick={() => setActiveTab('matrix')}
              className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-all ${
                activeTab === 'matrix' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              Role Matrix
            </button>
          </div>

          {isAdmin && (
            <button
              onClick={() => {
                setCreateError(null);
                setIsCreateModalOpen(true);
              }}
              className="px-3.5 py-1.5 bg-slate-900 hover:bg-black text-white text-xs font-semibold rounded-xl shadow-sm transition-colors flex items-center gap-1.5 cursor-pointer"
            >
              <UserPlus className="w-3.5 h-3.5" />
              <span>Add New User</span>
            </button>
          )}
        </div>
      </div>

      {activeTab === 'accounts' ? (
        isAdmin ? (
          /* Live Admin Users Directory */
          <div className="space-y-4">
            {/* KPI Cards */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
              <div className="p-4 rounded-2xl bg-white border border-slate-200/80 shadow-xs">
                <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                  <span>Registered Users</span>
                  <Users className="w-4 h-4 text-slate-400" />
                </div>
                <div className="text-2xl font-bold font-mono text-slate-900 mt-2">{users.length}</div>
              </div>

              <div className="p-4 rounded-2xl bg-white border border-slate-200/80 shadow-xs">
                <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                  <span>Active Accounts</span>
                  <CheckCircle2 className="w-4 h-4 text-emerald-500" />
                </div>
                <div className="text-2xl font-bold font-mono text-emerald-700 mt-2">
                  {users.filter((u) => u.status === 'Active').length}
                </div>
              </div>

              <div className="p-4 rounded-2xl bg-white border border-slate-200/80 shadow-xs">
                <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                  <span>Suspended / Inactive</span>
                  <AlertCircle className="w-4 h-4 text-rose-500" />
                </div>
                <div className="text-2xl font-bold font-mono text-rose-700 mt-2">
                  {users.filter((u) => u.status !== 'Active').length}
                </div>
              </div>

              <div className="p-4 rounded-2xl bg-white border border-slate-200/80 shadow-xs">
                <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                  <span>Administrators</span>
                  <Shield className="w-4 h-4 text-indigo-500" />
                </div>
                <div className="text-2xl font-bold font-mono text-indigo-700 mt-2">
                  {users.filter((u) => u.role === 'Admin').length}
                </div>
              </div>
            </div>

            {/* Filter and Search Bar */}
            <div className="p-3 bg-white rounded-2xl border border-slate-200/80 shadow-xs flex flex-col md:flex-row items-center gap-3 justify-between">
              <div className="relative flex-1 w-full md:max-w-md">
                <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search by username, full name, or email..."
                  className="w-full pl-9 pr-3 py-1.5 text-xs bg-slate-50 rounded-xl border border-slate-200 focus:bg-white focus:outline-none focus:border-indigo-500 transition-all text-slate-800"
                />
              </div>

              <div className="flex items-center gap-2 w-full md:w-auto">
                <div className="flex items-center gap-1.5 px-2.5 py-1 bg-slate-50 border border-slate-200 rounded-xl text-xs font-medium text-slate-600">
                  <Filter className="w-3 h-3 text-slate-400" />
                  <select
                    value={roleFilter}
                    onChange={(e) => setRoleFilter(e.target.value)}
                    className="bg-transparent text-xs text-slate-700 outline-none cursor-pointer font-medium"
                  >
                    <option value="all">All Roles</option>
                    <option value="Admin">Admin</option>
                    <option value="Warehouse Manager">Warehouse Manager</option>
                    <option value="Store Manager">Store Manager</option>
                    <option value="Store Staff">Store Staff</option>
                  </select>
                </div>

                <div className="flex items-center gap-1.5 px-2.5 py-1 bg-slate-50 border border-slate-200 rounded-xl text-xs font-medium text-slate-600">
                  <select
                    value={statusFilter}
                    onChange={(e) => setStatusFilter(e.target.value)}
                    className="bg-transparent text-xs text-slate-700 outline-none cursor-pointer font-medium"
                  >
                    <option value="all">All Statuses</option>
                    <option value="Active">Active</option>
                    <option value="Inactive">Inactive</option>
                    <option value="Suspended">Suspended</option>
                  </select>
                </div>

                <button
                  onClick={loadUsers}
                  className="p-1.5 text-slate-500 hover:text-slate-800 hover:bg-slate-100 rounded-xl transition-colors"
                  title="Refresh users directory"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            {/* Users Table */}
            <div className="rounded-2xl bg-white border border-slate-200/80 shadow-xs overflow-hidden">
              {isLoadingUsers ? (
                <div className="p-12 text-center text-slate-400 text-xs flex items-center justify-center gap-2">
                  <Loader2 className="w-4 h-4 animate-spin text-indigo-600" />
                  <span>Loading user accounts from database...</span>
                </div>
              ) : filteredUsers.length === 0 ? (
                <div className="p-12 text-center text-slate-400 text-xs">
                  {users.length === 0
                    ? 'No user accounts found in the database. Use "Add New User" to create the first account.'
                    : 'No users match the active search and filter criteria.'}
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50/80 border-b border-slate-200 text-slate-500 font-semibold uppercase tracking-wider text-[10px]">
                      <tr>
                        <th className="py-3 px-4">User Details</th>
                        <th className="py-3 px-3">Role</th>
                        <th className="py-3 px-3">Facility Scope</th>
                        <th className="py-3 px-3 text-center">Status</th>
                        <th className="py-3 px-4 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {filteredUsers.map((u) => {
                        const isSelf = currentUser?.user_id === u.user_id;
                        return (
                          <tr key={u.user_id} className="hover:bg-slate-50/50 transition-colors">
                            <td className="py-3 px-4">
                              <div className="flex items-center gap-2.5">
                                <div className="w-7 h-7 rounded-full bg-slate-800 text-white font-bold text-[10px] flex items-center justify-center shadow-xs">
                                  {(u.full_name || u.username).slice(0, 2).toUpperCase()}
                                </div>
                                <div>
                                  <div className="font-semibold text-slate-900 flex items-center gap-1.5">
                                    <span>{u.full_name || u.username}</span>
                                    {isSelf && (
                                      <span className="text-[9px] font-bold px-1.5 py-0.2 rounded bg-indigo-50 text-indigo-700 border border-indigo-200">
                                        You
                                      </span>
                                    )}
                                  </div>
                                  <div className="text-[11px] text-slate-400 font-mono">
                                    @{u.username} • {u.user_id}
                                  </div>
                                </div>
                              </div>
                            </td>

                            <td className="py-3 px-3">
                              <span
                                className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full font-semibold text-[11px] border ${
                                  u.role === 'Admin'
                                    ? 'bg-purple-50 text-purple-700 border-purple-200'
                                    : u.role === 'Warehouse Manager'
                                    ? 'bg-blue-50 text-blue-700 border-blue-200'
                                    : u.role === 'Store Manager'
                                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                    : 'bg-amber-50 text-amber-700 border-amber-200'
                                }`}
                              >
                                <Shield className="w-3 h-3" />
                                {u.role}
                              </span>
                            </td>

                            <td className="py-3 px-3 font-medium text-slate-700">
                              <span className="inline-flex items-center gap-1.5">
                                <Building2 className="w-3.5 h-3.5 text-slate-400" />
                                {u.facility_id === 'all' ? (
                                  <span className="font-semibold text-slate-900">Global (All Facilities)</span>
                                ) : (
                                  <span>{locations.find((l) => l.id === u.facility_id)?.name || u.facility_id}</span>
                                )}
                              </span>
                            </td>

                            <td className="py-3 px-3 text-center">
                              <span
                                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full font-semibold text-[10px] uppercase border ${
                                  u.status === 'Active'
                                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                    : u.status === 'Suspended'
                                    ? 'bg-rose-50 text-rose-700 border-rose-200'
                                    : 'bg-slate-100 text-slate-600 border-slate-200'
                                }`}
                              >
                                {u.status}
                              </span>
                            </td>

                            <td className="py-3 px-4 text-right">
                              <div className="flex items-center justify-end gap-1.5">
                                {/* Status Toggle Dropdown */}
                                <select
                                  disabled={isSelf}
                                  value={u.status}
                                  onChange={(e) =>
                                    handleStatusChange(
                                      u.user_id,
                                      e.target.value as 'Active' | 'Inactive' | 'Suspended'
                                    )
                                  }
                                  className={`text-xs px-2 py-1 rounded-lg border font-medium outline-none cursor-pointer transition-colors ${
                                    isSelf
                                      ? 'bg-slate-50 text-slate-300 border-slate-100 cursor-not-allowed'
                                      : 'bg-white hover:bg-slate-50 border-slate-200 text-slate-700'
                                  }`}
                                  title={isSelf ? 'Cannot deactivate your own account' : 'Change account status'}
                                >
                                  <option value="Active">Active</option>
                                  <option value="Inactive">Inactive</option>
                                  <option value="Suspended">Suspended</option>
                                </select>

                                {/* Reset Password Button */}
                                <button
                                  onClick={() => {
                                    setResetTargetUser(u);
                                    setNewPasswordInput('');
                                    setAutoGenPass(true);
                                    setTempPassAlert(null);
                                    setResetError(null);
                                    setIsResetModalOpen(true);
                                  }}
                                  className="p-1.5 text-slate-500 hover:text-indigo-600 hover:bg-indigo-50 border border-slate-200 rounded-lg transition-colors cursor-pointer"
                                  title={`Reset password for ${u.username}`}
                                >
                                  <KeyRound className="w-3.5 h-3.5" />
                                </button>
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        ) : (
          /* Non-Admin Security Notice */
          <div className="p-8 rounded-2xl bg-white border border-slate-200/80 shadow-xs space-y-4 text-center max-w-2xl mx-auto">
            <div className="w-12 h-12 rounded-2xl bg-amber-50 text-amber-600 flex items-center justify-center mx-auto shadow-inner border border-amber-200">
              <ShieldAlert className="w-6 h-6" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900">Administrator Privileges Required</h3>
              <p className="text-xs text-slate-500 mt-1 max-w-md mx-auto leading-relaxed">
                You are currently logged in as{' '}
                <span className="font-semibold text-slate-800">{currentUser?.full_name || currentUser?.username}</span> (
                <span className="font-medium text-indigo-600">{currentUser?.role || 'Guest'}</span>). User account
                creation, role assignment, and credential administration require Platform Administrator authorization.
              </p>
            </div>
            <div className="pt-2">
              <button
                onClick={() => setActiveTab('matrix')}
                className="px-4 py-2 bg-slate-900 hover:bg-black text-white text-xs font-semibold rounded-xl shadow-xs transition-colors"
              >
                View Role & Privilege Matrix
              </button>
            </div>
          </div>
        )
      ) : (
        /* Role & Privilege Matrix Tab */
        <div className="space-y-6">
          <div className="rounded-2xl bg-white border border-slate-200/80 shadow-xs overflow-hidden">
            <div className="p-5 border-b border-slate-100 bg-slate-50/60">
              <h3 className="font-bold text-sm text-slate-900">Enterprise Role & Permission Matrix</h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Formal operational permissions enforced across backend REST APIs and client interfaces.
              </p>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50/80 border-b border-slate-200 text-slate-500 font-semibold uppercase tracking-wider text-[10px]">
                  <tr>
                    <th className="py-3 px-4">System Workflow / Mutation Action</th>
                    <th className="py-3 px-3 text-center">Admin</th>
                    <th className="py-3 px-3 text-center">Warehouse Mgr</th>
                    <th className="py-3 px-3 text-center">Store Mgr</th>
                    <th className="py-3 px-3 text-center">Store Staff</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {workflowMatrix.map((row, idx) => (
                    <tr key={idx} className="hover:bg-slate-50/50 transition-colors">
                      <td className="py-3 px-4 font-medium text-slate-800">{row.action}</td>
                      <td className="py-3 px-3 text-center">
                        {row.admin ? (
                          <span className="inline-flex w-5 h-5 rounded-full bg-emerald-100 text-emerald-700 items-center justify-center mx-auto">
                            <Check className="w-3 h-3" />
                          </span>
                        ) : (
                          <span className="inline-flex w-5 h-5 rounded-full bg-slate-100 text-slate-400 items-center justify-center mx-auto">
                            <X className="w-3 h-3" />
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-3 text-center">
                        {row.warehouseMgr ? (
                          <span className="inline-flex w-5 h-5 rounded-full bg-emerald-100 text-emerald-700 items-center justify-center mx-auto">
                            <Check className="w-3 h-3" />
                          </span>
                        ) : (
                          <span className="inline-flex w-5 h-5 rounded-full bg-slate-100 text-slate-400 items-center justify-center mx-auto">
                            <X className="w-3 h-3" />
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-3 text-center">
                        {row.storeMgr ? (
                          <span className="inline-flex w-5 h-5 rounded-full bg-emerald-100 text-emerald-700 items-center justify-center mx-auto">
                            <Check className="w-3 h-3" />
                          </span>
                        ) : (
                          <span className="inline-flex w-5 h-5 rounded-full bg-slate-100 text-slate-400 items-center justify-center mx-auto">
                            <X className="w-3 h-3" />
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-3 text-center">
                        {row.storeStaff ? (
                          <span className="inline-flex w-5 h-5 rounded-full bg-emerald-100 text-emerald-700 items-center justify-center mx-auto">
                            <Check className="w-3 h-3" />
                          </span>
                        ) : (
                          <span className="inline-flex w-5 h-5 rounded-full bg-slate-100 text-slate-400 items-center justify-center mx-auto">
                            <X className="w-3 h-3" />
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Create User Modal */}
      {isCreateModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-mac-fade">
          <div className="w-full max-w-md bg-white rounded-2xl shadow-2xl border border-black/10 overflow-hidden text-left">
            <div className="flex items-center justify-between px-5 py-4 border-b border-black/[0.06] bg-slate-50/80">
              <div className="flex items-center gap-2">
                <UserPlus className="w-4 h-4 text-indigo-600" />
                <h3 className="font-semibold text-sm text-slate-900">Provision New User Account</h3>
              </div>
              <button
                onClick={() => setIsCreateModalOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700 hover:bg-black/5 rounded-lg transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {createError && (
              <div className="mx-5 mt-4 p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 flex items-center gap-2">
                <AlertCircle className="w-4 h-4 flex-shrink-0" />
                <span>{createError}</span>
              </div>
            )}

            <form onSubmit={handleCreateUser} className="p-5 space-y-3.5">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Username <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={createUsername}
                  onChange={(e) => setCreateUsername(e.target.value)}
                  placeholder="e.g. hubli_store_mgr"
                  className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:border-indigo-500 transition-all font-mono"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Initial Password (min 8 chars) <span className="text-rose-500">*</span>
                </label>
                <input
                  type="password"
                  required
                  value={createPassword}
                  onChange={(e) => setCreatePassword(e.target.value)}
                  placeholder="Enter secure initial password"
                  className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:border-indigo-500 transition-all"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    System Role <span className="text-rose-500">*</span>
                  </label>
                  <select
                    value={createRole}
                    onChange={(e) => {
                      setCreateRole(e.target.value);
                      if (e.target.value === 'Admin') setCreateFacility('all');
                      else if (e.target.value === 'Warehouse Manager') setCreateFacility('WH01');
                    }}
                    className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none font-medium"
                  >
                    <option value="Admin">Admin</option>
                    <option value="Warehouse Manager">Warehouse Manager</option>
                    <option value="Store Manager">Store Manager</option>
                    <option value="Store Staff">Store Staff</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Facility Scope <span className="text-rose-500">*</span>
                  </label>
                  <select
                    value={createFacility}
                    onChange={(e) => setCreateFacility(e.target.value)}
                    className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none font-medium"
                  >
                    <option value="all">Global (All)</option>
                    <option value="WH01">WH01 (Central Warehouse)</option>
                    <option value="ST01">ST01 (Hubli Mall Store)</option>
                    <option value="ST02">ST02 (Dharwad High St)</option>
                    <option value="ST03">ST03 (Belagavi Outlet)</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Full Display Name</label>
                <input
                  type="text"
                  value={createFullName}
                  onChange={(e) => setCreateFullName(e.target.value)}
                  placeholder="e.g. Ramesh Kumar"
                  className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:border-indigo-500 transition-all"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Email Address</label>
                <input
                  type="email"
                  value={createEmail}
                  onChange={(e) => setCreateEmail(e.target.value)}
                  placeholder="ramesh@atelier.ims"
                  className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:border-indigo-500 transition-all"
                />
              </div>

              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setIsCreateModalOpen(false)}
                  disabled={isCreating}
                  className="px-4 py-2 text-xs font-medium text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded-xl transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isCreating}
                  className="px-4 py-2 bg-slate-900 hover:bg-black text-white text-xs font-semibold rounded-xl shadow-xs transition-colors flex items-center gap-1.5 disabled:opacity-50"
                >
                  {isCreating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <UserPlus className="w-3.5 h-3.5" />}
                  <span>{isCreating ? 'Provisioning...' : 'Create Account'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Reset Password Modal */}
      {isResetModalOpen && resetTargetUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-mac-fade">
          <div className="w-full max-w-md bg-white rounded-2xl shadow-2xl border border-black/10 overflow-hidden text-left">
            <div className="flex items-center justify-between px-5 py-4 border-b border-black/[0.06] bg-slate-50/80">
              <div className="flex items-center gap-2">
                <KeyRound className="w-4 h-4 text-indigo-600" />
                <h3 className="font-semibold text-sm text-slate-900">
                  Reset Password for @{resetTargetUser.username}
                </h3>
              </div>
              <button
                onClick={() => setIsResetModalOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700 hover:bg-black/5 rounded-lg transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {resetError && (
              <div className="mx-5 mt-4 p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 flex items-center gap-2">
                <AlertCircle className="w-4 h-4 flex-shrink-0" />
                <span>{resetError}</span>
              </div>
            )}

            {tempPassAlert ? (
              <div className="p-5 space-y-3">
                <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-2xl text-xs text-emerald-900 space-y-2">
                  <div className="flex items-center gap-1.5 font-bold text-emerald-800">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                    <span>Password Successfully Reset!</span>
                  </div>
                  <p className="text-[11px] text-slate-600">
                    Secure temporary password for <strong>@{resetTargetUser.username}</strong>:
                  </p>
                  <p className="font-mono bg-white p-2 rounded-xl border border-emerald-300 font-bold select-all text-center text-sm text-slate-900">
                    {tempPassAlert}
                  </p>
                  <p className="text-[10px] text-slate-500">
                    Advise user to change this temporary password immediately upon next login.
                  </p>
                </div>
                <div className="pt-2 flex justify-end">
                  <button
                    onClick={() => setIsResetModalOpen(false)}
                    className="px-4 py-2 bg-slate-900 text-white text-xs font-semibold rounded-xl"
                  >
                    Done
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleResetPassword} className="p-5 space-y-3.5">
                <div className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    id="autoGen"
                    checked={autoGenPass}
                    onChange={(e) => setAutoGenPass(e.target.checked)}
                    className="rounded border-slate-300 text-indigo-600 cursor-pointer"
                  />
                  <label htmlFor="autoGen" className="cursor-pointer font-medium">
                    Generate high-entropy random password (Recommended)
                  </label>
                </div>

                {!autoGenPass && (
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      Custom New Password (min 8 chars)
                    </label>
                    <input
                      type="password"
                      required
                      value={newPasswordInput}
                      onChange={(e) => setNewPasswordInput(e.target.value)}
                      placeholder="Enter new password"
                      className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:border-indigo-500 transition-all"
                    />
                  </div>
                )}

                <div className="pt-2 flex items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setIsResetModalOpen(false)}
                    disabled={isResetting}
                    className="px-4 py-2 text-xs font-medium text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded-xl transition-colors"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={isResetting}
                    className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold rounded-xl shadow-xs transition-colors flex items-center gap-1.5 disabled:opacity-50"
                  >
                    {isResetting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Lock className="w-3.5 h-3.5" />}
                    <span>{isResetting ? 'Resetting...' : 'Reset Password'}</span>
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
