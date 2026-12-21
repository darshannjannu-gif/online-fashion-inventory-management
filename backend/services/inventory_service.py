"""Shared inventory service helpers and sequential entity ID generators."""

from utils.helpers import generate_next_id, utc_now_iso


def generate_next_supplier_id(db) -> str:
    """Generate sequential SUP0001 identifier."""
    return generate_next_id(db.suppliers, "supplier_id", "SUP", width=4)


def generate_next_po_id(db) -> str:
    """Generate sequential PO0001 identifier."""
    return generate_next_id(db.purchase_orders, "purchase_order_id", "PO", width=4)


def generate_next_gr_id(db, session=None) -> str:
    """Generate sequential GR0001 identifier."""
    return generate_next_id(db.goods_receipts, "goods_receipt_id", "GR", width=4, session=session)


def generate_next_invoice_id(db, session=None) -> str:
    """Generate sequential INV0001 identifier."""
    return generate_next_id(db.supplier_invoices, "invoice_id", "INV", width=4, session=session)


def generate_next_payment_id(db, session=None) -> str:
    """Generate sequential PAY0001 identifier."""
    return generate_next_id(db.supplier_payments, "payment_id", "PAY", width=4, session=session)


def generate_next_credit_id(db, session=None) -> str:
    """Generate sequential CRD0001 identifier."""
    return generate_next_id(db.supplier_credits, "credit_id", "CRD", width=4, session=session)


def generate_next_return_id(db, session=None) -> str:
    """Generate sequential RET0001 identifier."""
    return generate_next_id(db.supplier_returns, "return_id", "RET", width=4, session=session)


def generate_next_return_audit_id(db, session=None) -> str:
    """Generate sequential AUD-RET-00001 identifier."""
    return generate_next_id(
        db.supplier_return_audits, "audit_id", "AUD-RET-", width=5, session=session
    )


def generate_next_transaction_id(db, session=None):
    """Generate next sequential TXN ID like TXN001201 with collision resistance."""
    return generate_next_id(
        db.transactions, "transaction_id", "TXN", width=6, session=session, fallback_to_count=True
    )


def generate_next_request_id(db, session=None):
    """Generate next sequential Request ID like REQ0101 with collision resistance."""
    return generate_next_id(
        db.stock_requests, "request_id", "REQ", width=4, session=session, fallback_to_count=True
    )


def generate_next_reservation_id(db, session=None):
    """Generate next sequential Reservation ID like RES0054 with collision resistance."""
    return generate_next_id(
        db.reservations, "reservation_id", "RES", width=4, session=session, fallback_to_count=True
    )


def generate_next_transfer_id(db, session=None):
    """Generate next sequential Transfer ID like TRF0034 with collision resistance."""
    return generate_next_id(
        db.transfers, "transfer_id", "TRF", width=4, session=session, fallback_to_count=True
    )


def sync_low_stock(db, sku, location_id, session=None):
    """Synchronize low_stock collection status with inventory table."""
    inv = db.inventory.find_one({"sku": sku, "location_id": location_id}, session=session)
    if not inv:
        return
    qoh = int(inv.get("quantity_on_hand", 0))
    reorder = int(inv.get("reorder_level", 12))
    now_iso = utc_now_iso()
    if qoh <= reorder:
        stock_status = "OUT_OF_STOCK" if qoh == 0 else "LOW_STOCK"
        db.low_stock.update_one(
            {"sku": sku, "location_id": location_id},
            {
                "$set": {
                    "sku": sku,
                    "variant_id": inv.get("variant_id"),
                    "location_id": location_id,
                    "location_name": inv.get("location_name"),
                    "quantity_on_hand": qoh,
                    "reserved_quantity": int(inv.get("reserved_quantity", 0)),
                    "reorder_level": reorder,
                    "stock_status": stock_status,
                    "last_updated": now_iso,
                }
            },
            upsert=True,
            session=session,
        )
    else:
        db.low_stock.delete_one({"sku": sku, "location_id": location_id}, session=session)
