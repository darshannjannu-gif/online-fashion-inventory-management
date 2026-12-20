import { AuthUser } from '../types/inventory';

export interface PermissionResult {
  allowed: boolean;
  reason?: string;
}

/**
 * E4 Stage 3: Client-side permission & facility scoping helper rules.
 * Enforces visual UX consistency with backend server-side RBAC policies.
 * Note: Backend server authorization remains the final security authority.
 */

const ADMIN_AND_WH_MANAGER = ['Admin', 'Warehouse Manager'];
const ADMIN_ONLY = ['Admin'];
const AUDIT_ROLES = ['Admin', 'Warehouse Manager', 'Store Manager'];

/** Simple helper to check if a signed-in user has one of the allowed roles. */
const checkRoles = (
  user: AuthUser | null,
  allowedRoles: string[],
  signInMsg: string,
  deniedMsg: string | ((role: string) => string)
): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: signInMsg };
  }
  if (allowedRoles.includes(user.role)) {
    return { allowed: true };
  }
  return {
    allowed: false,
    reason: typeof deniedMsg === 'function' ? deniedMsg(user.role) : deniedMsg
  };
};

/**
 * Simple helper for actions that allow Admin globally, and scoped roles
 * only for their assigned facility (or 'all').
 */
const checkScopedPermission = (
  user: AuthUser | null,
  options: {
    scopedRoles: string[];
    targetLocationId?: string;
    allowAllTarget?: boolean;
    requireTarget?: boolean;
    signInMsg: string;
    deniedMsg: string | ((role: string) => string);
    mismatchMsg: (user: AuthUser, target: string) => string;
  }
): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: options.signInMsg };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (options.scopedRoles.includes(user.role)) {
    const target = options.targetLocationId;
    const isTargetUnrestricted =
      (!options.requireTarget && !target) || (options.allowAllTarget && target === 'all');

    if (isTargetUnrestricted || user.facility_id === 'all' || user.facility_id === target) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: options.mismatchMsg(user, target || '')
    };
  }
  return {
    allowed: false,
    reason: typeof options.deniedMsg === 'function' ? options.deniedMsg(user.role) : options.deniedMsg
  };
};

export const canAdjustStock = (user: AuthUser | null, targetLocationId?: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Warehouse Manager', 'Store Manager'],
    targetLocationId,
    allowAllTarget: true,
    signInMsg: 'Sign in required to adjust stock.',
    deniedMsg: (role) => `Role '${role}' is not authorized to adjust inventory.`,
    mismatchMsg: (u, target) => `${u.role} is restricted to facility '${u.facility_id}', cannot adjust '${target}'.`
  });

export const canDeleteInventoryRecord = (user: AuthUser | null, targetLocationId?: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Warehouse Manager'],
    targetLocationId,
    allowAllTarget: true,
    signInMsg: 'Sign in required to retire inventory records.',
    deniedMsg: (role) => `Role '${role}' is not authorized to delete inventory records (Admin/Warehouse Manager only per FR-04).`,
    mismatchMsg: (u, target) => `Warehouse Manager is restricted to facility '${u.facility_id}', cannot retire records at '${target}'.`
  });

export const canCreateStockRequest = (user: AuthUser | null, destinationLocationId?: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Store Manager'],
    targetLocationId: destinationLocationId,
    signInMsg: 'Sign in required to create stock requests.',
    deniedMsg: (role) => `Role '${role}' cannot create replenishment requests (Store Manager or Admin only).`,
    mismatchMsg: (u, target) => `Store Manager is restricted to destination '${u.facility_id}', cannot request for '${target}'.`
  });

export const canApproveRequest = (user: AuthUser | null, sourceLocationId: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Warehouse Manager'],
    targetLocationId: sourceLocationId,
    requireTarget: true,
    signInMsg: 'Sign in required to approve requests.',
    deniedMsg: (role) => `Role '${role}' cannot approve replenishment requests (Warehouse Manager or Admin only).`,
    mismatchMsg: (u, target) => `Warehouse Manager at '${u.facility_id}' cannot approve requests from warehouse '${target}'.`
  });

export const canRejectRequest = (user: AuthUser | null, sourceLocationId: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Warehouse Manager'],
    targetLocationId: sourceLocationId,
    requireTarget: true,
    signInMsg: 'Sign in required to reject requests.',
    deniedMsg: (role) => `Role '${role}' cannot reject replenishment requests (Warehouse Manager or Admin only).`,
    mismatchMsg: (u, target) => `Warehouse Manager at '${u.facility_id}' cannot reject requests from warehouse '${target}'.`
  });

export const canDispatchTransfer = (user: AuthUser | null, sourceLocationId: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Warehouse Manager'],
    targetLocationId: sourceLocationId,
    requireTarget: true,
    signInMsg: 'Sign in required to dispatch transfers.',
    deniedMsg: (role) => `Role '${role}' cannot dispatch transfers (Warehouse Manager or Admin only).`,
    mismatchMsg: (u, target) => `Warehouse Manager at '${u.facility_id}' cannot dispatch transfers from warehouse '${target}'.`
  });

export const canReceiveTransfer = (user: AuthUser | null, destinationLocationId: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Store Manager', 'Warehouse Manager'],
    targetLocationId: destinationLocationId,
    requireTarget: true,
    signInMsg: 'Sign in required to confirm transfer receipt.',
    deniedMsg: (role) => `Role '${role}' cannot receive transfers (Store Manager at destination or Admin only).`,
    mismatchMsg: (u, target) => `Manager at '${u.facility_id}' cannot receive transfers at '${target}'.`
  });

export const canRunAudit = (user: AuthUser | null): PermissionResult =>
  checkRoles(
    user,
    AUDIT_ROLES,
    'Sign in required to run consistency audit.',
    'Store Staff role cannot access the consistency audit engine.'
  );

export const canRepairConsistency = (user: AuthUser | null, targetFacilityId?: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Warehouse Manager'],
    targetLocationId: targetFacilityId,
    signInMsg: 'Sign in required to repair consistency.',
    deniedMsg: 'Only Platform Administrators and Warehouse Managers can execute consistency repairs.',
    mismatchMsg: (u, target) => `Warehouse Manager at '${u.facility_id}' cannot repair facility '${target}'.`
  });

export const canManageUsers = (user: AuthUser | null): PermissionResult =>
  checkRoles(
    user,
    ADMIN_ONLY,
    'Administrator sign in required.',
    'User account management is strictly restricted to Platform Administrators.'
  );

export const canViewSuppliers = (user: AuthUser | null): PermissionResult =>
  checkRoles(
    user,
    ADMIN_AND_WH_MANAGER,
    'Sign in required to view suppliers.',
    'Viewing suppliers is restricted to Administrators and Warehouse Managers.'
  );

export const canManageSuppliers = (user: AuthUser | null): PermissionResult =>
  checkRoles(
    user,
    ADMIN_AND_WH_MANAGER,
    'Sign in required to manage suppliers.',
    'Registering, updating, or modifying suppliers is restricted to Platform Administrators and Warehouse Managers.'
  );

export const canViewPurchaseOrders = (user: AuthUser | null): PermissionResult =>
  checkRoles(
    user,
    ADMIN_AND_WH_MANAGER,
    'Sign in required to view purchase orders.',
    'Viewing purchase orders is restricted to Administrators and Warehouse Managers.'
  );

export const canManagePurchaseOrders = (user: AuthUser | null): PermissionResult =>
  checkRoles(
    user,
    ADMIN_AND_WH_MANAGER,
    'Sign in required to manage purchase orders.',
    'Creating, editing, submitting, approving, or cancelling purchase orders is restricted to Administrators and Warehouse Managers.'
  );

export const canViewGoodsReceipts = (user: AuthUser | null): PermissionResult =>
  checkRoles(
    user,
    ADMIN_AND_WH_MANAGER,
    'Sign in required to view goods receipts.',
    'Viewing goods receipts is restricted to Administrators and Warehouse Managers.'
  );

export const canCreateGoodsReceipt = (user: AuthUser | null, warehouseId?: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Warehouse Manager'],
    targetLocationId: warehouseId,
    signInMsg: 'Sign in required to receive goods.',
    deniedMsg: 'Processing goods receipts is restricted to Administrators and Warehouse Managers.',
    mismatchMsg: (u, target) => `Warehouse Manager is restricted to facility '${u.facility_id}', cannot receive goods at '${target}'.`
  });

export const canViewInvoices = (user: AuthUser | null): PermissionResult =>
  checkRoles(
    user,
    ADMIN_AND_WH_MANAGER,
    'Sign in required to view supplier invoices.',
    'Viewing supplier invoices is restricted to Administrators and Warehouse Managers.'
  );

export const canManageInvoices = (user: AuthUser | null, warehouseId?: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Warehouse Manager'],
    targetLocationId: warehouseId,
    signInMsg: 'Sign in required to create supplier invoices.',
    deniedMsg: 'Creating or managing supplier invoices is restricted to Administrators and Warehouse Managers.',
    mismatchMsg: (u, target) => `Warehouse Manager is restricted to facility '${u.facility_id}', cannot invoice for '${target}'.`
  });

export const canViewPayments = (user: AuthUser | null): PermissionResult =>
  checkRoles(
    user,
    ADMIN_AND_WH_MANAGER,
    'Sign in required to view supplier payments.',
    'Viewing supplier payments is restricted to Administrators and Warehouse Managers.'
  );

export const canRecordPayment = (user: AuthUser | null, warehouseId?: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Warehouse Manager'],
    targetLocationId: warehouseId,
    signInMsg: 'Sign in required to record supplier payments.',
    deniedMsg: 'Recording supplier payments is restricted to Administrators and Warehouse Managers.',
    mismatchMsg: (u, target) => `Warehouse Manager is restricted to facility '${u.facility_id}', cannot record payment for '${target}'.`
  });

export const canViewFinancialSummary = (user: AuthUser | null): PermissionResult =>
  checkRoles(
    user,
    ADMIN_AND_WH_MANAGER,
    'Sign in required to view supplier financial summaries.',
    'Viewing supplier financial summaries is restricted to Administrators and Warehouse Managers.'
  );

// ==========================================
// E5.5 – Supplier Returns Permissions
// ==========================================

export const canViewSupplierReturns = (user: AuthUser | null): PermissionResult =>
  checkRoles(
    user,
    ADMIN_AND_WH_MANAGER,
    'Sign in required to view supplier returns.',
    'Viewing supplier returns is restricted to Administrators and Warehouse Managers.'
  );

export const canManageSupplierReturns = (user: AuthUser | null, warehouseId?: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Warehouse Manager'],
    targetLocationId: warehouseId,
    signInMsg: 'Sign in required to create or edit supplier returns.',
    deniedMsg: 'Creating or managing supplier returns is restricted to Administrators and Warehouse Managers.',
    mismatchMsg: (u, target) => `Warehouse Manager is restricted to facility '${u.facility_id}', cannot manage returns for '${target}'.`
  });

export const canApproveSupplierReturns = (user: AuthUser | null, warehouseId?: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Warehouse Manager'],
    targetLocationId: warehouseId,
    signInMsg: 'Sign in required to approve supplier returns.',
    deniedMsg: 'Approving or rejecting supplier returns is restricted to Administrators and Warehouse Managers.',
    mismatchMsg: (u, target) => `Warehouse Manager is restricted to facility '${u.facility_id}', cannot approve returns for '${target}'.`
  });

export const canDispatchSupplierReturns = (user: AuthUser | null, warehouseId?: string): PermissionResult =>
  checkScopedPermission(user, {
    scopedRoles: ['Warehouse Manager'],
    targetLocationId: warehouseId,
    signInMsg: 'Sign in required to dispatch supplier returns.',
    deniedMsg: 'Dispatching supplier returns is restricted to Administrators and Warehouse Managers.',
    mismatchMsg: (u, target) => `Warehouse Manager is restricted to facility '${u.facility_id}', cannot dispatch returns for '${target}'.`
  });
