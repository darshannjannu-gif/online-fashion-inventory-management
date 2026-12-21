"""Shared financial business logic helpers."""

import datetime


def compute_invoice_payment_status(
    total_amount: float,
    paid_amount: float,
    due_date_str: str,
    credit_amount: float = 0.0,
) -> str:
    """
    Compute invoice payment status according to E5.4 and return credit rules:
    - Paid: outstanding balance equals zero (or <= 0.005)
    - Partially Paid: (paid + credit) > 0, balance remains, and not overdue
    - Unpaid: (paid + credit) == 0, and not overdue
    - Overdue: balance remains and due date has passed
    """
    outstanding = round(float(total_amount) - float(paid_amount) - float(credit_amount), 2)
    if outstanding <= 0.005:
        return "Paid"

    is_overdue = False
    if due_date_str:
        try:
            clean_due = str(due_date_str).split("T")[0].strip()
            due_dt = datetime.datetime.strptime(clean_due, "%Y-%m-%d").date()
            today_dt = datetime.datetime.now(datetime.timezone.utc).date()
            if today_dt > due_dt:
                is_overdue = True
        except Exception:
            pass

    if is_overdue:
        return "Overdue"
    if (float(paid_amount) + float(credit_amount)) > 0.005:
        return "Partially Paid"
    return "Unpaid"
