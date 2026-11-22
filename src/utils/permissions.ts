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

export const canAdjustStock = (user: AuthUser | null, targetLocationId?: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to adjust stock.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Warehouse Manager') {
    if (!targetLocationId || targetLocationId === 'all' || user.facility_id === 'all' || user.facility_id === targetLocationId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Warehouse Manager is restricted to facility '${user.facility_id}', cannot adjust '${targetLocationId}'.`
    };
  }
  if (user.role === 'Store Manager') {
    if (!targetLocationId || targetLocationId === 'all' || user.facility_id === 'all' || user.facility_id === targetLocationId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Store Manager is restricted to facility '${user.facility_id}', cannot adjust '${targetLocationId}'.`
    };
  }
  return {
    allowed: false,
    reason: `Role '${user.role}' is not authorized to adjust inventory.`
  };
};

export const canDeleteInventoryRecord = (user: AuthUser | null, targetLocationId?: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to retire inventory records.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Warehouse Manager') {
    if (!targetLocationId || targetLocationId === 'all' || user.facility_id === 'all' || user.facility_id === targetLocationId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Warehouse Manager is restricted to facility '${user.facility_id}', cannot retire records at '${targetLocationId}'.`
    };
  }
  return {
    allowed: false,
    reason: `Role '${user.role}' is not authorized to delete inventory records (Admin/Warehouse Manager only per FR-04).`
  };
};

export const canCreateStockRequest = (user: AuthUser | null, destinationLocationId?: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to create stock requests.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Store Manager') {
    if (!destinationLocationId || user.facility_id === 'all' || user.facility_id === destinationLocationId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Store Manager is restricted to destination '${user.facility_id}', cannot request for '${destinationLocationId}'.`
    };
  }
  return {
    allowed: false,
    reason: `Role '${user.role}' cannot create replenishment requests (Store Manager or Admin only).`
  };
};

export const canApproveRequest = (user: AuthUser | null, sourceLocationId: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to approve requests.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Warehouse Manager') {
    if (user.facility_id === 'all' || user.facility_id === sourceLocationId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Warehouse Manager at '${user.facility_id}' cannot approve requests from warehouse '${sourceLocationId}'.`
    };
  }
  return {
    allowed: false,
    reason: `Role '${user.role}' cannot approve replenishment requests (Warehouse Manager or Admin only).`
  };
};

export const canRejectRequest = (user: AuthUser | null, sourceLocationId: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to reject requests.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Warehouse Manager') {
    if (user.facility_id === 'all' || user.facility_id === sourceLocationId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Warehouse Manager at '${user.facility_id}' cannot reject requests from warehouse '${sourceLocationId}'.`
    };
  }
  return {
    allowed: false,
    reason: `Role '${user.role}' cannot reject replenishment requests (Warehouse Manager or Admin only).`
  };
};

export const canDispatchTransfer = (user: AuthUser | null, sourceLocationId: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to dispatch transfers.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Warehouse Manager') {
    if (user.facility_id === 'all' || user.facility_id === sourceLocationId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Warehouse Manager at '${user.facility_id}' cannot dispatch transfers from warehouse '${sourceLocationId}'.`
    };
  }
  return {
    allowed: false,
    reason: `Role '${user.role}' cannot dispatch transfers (Warehouse Manager or Admin only).`
  };
};

export const canReceiveTransfer = (user: AuthUser | null, destinationLocationId: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to confirm transfer receipt.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Store Manager' || user.role === 'Warehouse Manager') {
    if (user.facility_id === 'all' || user.facility_id === destinationLocationId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Manager at '${user.facility_id}' cannot receive transfers at '${destinationLocationId}'.`
    };
  }
  return {
    allowed: false,
    reason: `Role '${user.role}' cannot receive transfers (Store Manager at destination or Admin only).`
  };
};

export const canRunAudit = (user: AuthUser | null): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to run consistency audit.' };
  }
  if (['Admin', 'Warehouse Manager', 'Store Manager'].includes(user.role)) {
    return { allowed: true };
  }
  return {
    allowed: false,
    reason: 'Store Staff role cannot access the consistency audit engine.'
  };
};

export const canRepairConsistency = (user: AuthUser | null, targetFacilityId?: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to repair consistency.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Warehouse Manager') {
    if (!targetFacilityId || user.facility_id === 'all' || user.facility_id === targetFacilityId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Warehouse Manager at '${user.facility_id}' cannot repair facility '${targetFacilityId}'.`
    };
  }
  return {
    allowed: false,
    reason: 'Only Platform Administrators and Warehouse Managers can execute consistency repairs.'
  };
};

export const canManageUsers = (user: AuthUser | null): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Administrator sign in required.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  return {
    allowed: false,
    reason: 'User account management is strictly restricted to Platform Administrators.'
  };
};

export const canViewSuppliers = (user: AuthUser | null): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to view suppliers.' };
  }
  if (user.role === 'Admin' || user.role === 'Warehouse Manager') {
    return { allowed: true };
  }
  return {
    allowed: false,
    reason: 'Viewing suppliers is restricted to Administrators and Warehouse Managers.'
  };
};

export const canManageSuppliers = (user: AuthUser | null): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to manage suppliers.' };
  }
  if (user.role === 'Admin' || user.role === 'Warehouse Manager') {
    return { allowed: true };
  }
  return {
    allowed: false,
    reason: 'Registering, updating, or modifying suppliers is restricted to Platform Administrators and Warehouse Managers.'
  };
};

export const canViewPurchaseOrders = (user: AuthUser | null): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to view purchase orders.' };
  }
  if (user.role === 'Admin' || user.role === 'Warehouse Manager') {
    return { allowed: true };
  }
  return {
    allowed: false,
    reason: 'Viewing purchase orders is restricted to Administrators and Warehouse Managers.'
  };
};

export const canManagePurchaseOrders = (user: AuthUser | null): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to manage purchase orders.' };
  }
  if (user.role === 'Admin' || user.role === 'Warehouse Manager') {
    return { allowed: true };
  }
  return {
    allowed: false,
    reason: 'Creating, editing, submitting, approving, or cancelling purchase orders is restricted to Administrators and Warehouse Managers.'
  };
};

export const canViewGoodsReceipts = (user: AuthUser | null): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to view goods receipts.' };
  }
  if (user.role === 'Admin' || user.role === 'Warehouse Manager') {
    return { allowed: true };
  }
  return {
    allowed: false,
    reason: 'Viewing goods receipts is restricted to Administrators and Warehouse Managers.'
  };
};

export const canCreateGoodsReceipt = (user: AuthUser | null, warehouseId?: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to receive goods.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Warehouse Manager') {
    if (!warehouseId || user.facility_id === 'all' || user.facility_id === warehouseId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Warehouse Manager is restricted to facility '${user.facility_id}', cannot receive goods at '${warehouseId}'.`
    };
  }
  return {
    allowed: false,
    reason: 'Processing goods receipts is restricted to Administrators and Warehouse Managers.'
  };
};

export const canViewInvoices = (user: AuthUser | null): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to view supplier invoices.' };
  }
  if (user.role === 'Admin' || user.role === 'Warehouse Manager') {
    return { allowed: true };
  }
  return {
    allowed: false,
    reason: 'Viewing supplier invoices is restricted to Administrators and Warehouse Managers.'
  };
};

export const canManageInvoices = (user: AuthUser | null, warehouseId?: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to create supplier invoices.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Warehouse Manager') {
    if (!warehouseId || user.facility_id === 'all' || user.facility_id === warehouseId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Warehouse Manager is restricted to facility '${user.facility_id}', cannot invoice for '${warehouseId}'.`
    };
  }
  return {
    allowed: false,
    reason: 'Creating or managing supplier invoices is restricted to Administrators and Warehouse Managers.'
  };
};

export const canViewPayments = (user: AuthUser | null): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to view supplier payments.' };
  }
  if (user.role === 'Admin' || user.role === 'Warehouse Manager') {
    return { allowed: true };
  }
  return {
    allowed: false,
    reason: 'Viewing supplier payments is restricted to Administrators and Warehouse Managers.'
  };
};

export const canRecordPayment = (user: AuthUser | null, warehouseId?: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to record supplier payments.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Warehouse Manager') {
    if (!warehouseId || user.facility_id === 'all' || user.facility_id === warehouseId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Warehouse Manager is restricted to facility '${user.facility_id}', cannot record payment for '${warehouseId}'.`
    };
  }
  return {
    allowed: false,
    reason: 'Recording supplier payments is restricted to Administrators and Warehouse Managers.'
  };
};

export const canViewFinancialSummary = (user: AuthUser | null): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to view supplier financial summaries.' };
  }
  if (user.role === 'Admin' || user.role === 'Warehouse Manager') {
    return { allowed: true };
  }
  return {
    allowed: false,
    reason: 'Viewing supplier financial summaries is restricted to Administrators and Warehouse Managers.'
  };
};

// ==========================================
// E5.5 – Supplier Returns Permissions
// ==========================================

export const canViewSupplierReturns = (user: AuthUser | null): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to view supplier returns.' };
  }
  if (user.role === 'Admin' || user.role === 'Warehouse Manager') {
    return { allowed: true };
  }
  return {
    allowed: false,
    reason: 'Viewing supplier returns is restricted to Administrators and Warehouse Managers.'
  };
};

export const canManageSupplierReturns = (user: AuthUser | null, warehouseId?: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to create or edit supplier returns.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Warehouse Manager') {
    if (!warehouseId || user.facility_id === 'all' || user.facility_id === warehouseId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Warehouse Manager is restricted to facility '${user.facility_id}', cannot manage returns for '${warehouseId}'.`
    };
  }
  return {
    allowed: false,
    reason: 'Creating or managing supplier returns is restricted to Administrators and Warehouse Managers.'
  };
};

export const canApproveSupplierReturns = (user: AuthUser | null, warehouseId?: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to approve supplier returns.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Warehouse Manager') {
    if (!warehouseId || user.facility_id === 'all' || user.facility_id === warehouseId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Warehouse Manager is restricted to facility '${user.facility_id}', cannot approve returns for '${warehouseId}'.`
    };
  }
  return {
    allowed: false,
    reason: 'Approving or rejecting supplier returns is restricted to Administrators and Warehouse Managers.'
  };
};

export const canDispatchSupplierReturns = (user: AuthUser | null, warehouseId?: string): PermissionResult => {
  if (!user) {
    return { allowed: false, reason: 'Sign in required to dispatch supplier returns.' };
  }
  if (user.role === 'Admin') {
    return { allowed: true };
  }
  if (user.role === 'Warehouse Manager') {
    if (!warehouseId || user.facility_id === 'all' || user.facility_id === warehouseId) {
      return { allowed: true };
    }
    return {
      allowed: false,
      reason: `Warehouse Manager is restricted to facility '${user.facility_id}', cannot dispatch returns for '${warehouseId}'.`
    };
  }
  return {
    allowed: false,
    reason: 'Dispatching supplier returns is restricted to Administrators and Warehouse Managers.'
  };
};




