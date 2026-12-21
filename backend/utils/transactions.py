"""
Reusable MongoDB transaction and standalone fallback helper.

Attempts to execute a multi-document operation inside a MongoDB ACID transaction
when supported by the cluster (replica set / Atlas). When running against a
standalone MongoDB instance that rejects multi-document transactions with
OperationFailure or InvalidOperation, safely falls back to a non-transactional
execution using the caller's optional compensation hook.
"""

from typing import Any, Callable, Optional, TypeVar
import pymongo

T = TypeVar("T")


class AbortTransaction(Exception):
    """
    Raise inside a transactional callback to cleanly abort the MongoDB
    transaction and return a specific HTTP response tuple (payload, status_code).
    Prevents accidental commits on early returns inside ``with session.start_transaction():``.
    """

    def __init__(self, payload: Any, status_code: int):
        super().__init__(str(payload))
        self.payload = payload
        self.status_code = status_code


def is_transaction_unsupported(error: Exception) -> bool:
    """Return True when the error indicates transactions are unsupported in this deployment."""
    return isinstance(error, (pymongo.errors.OperationFailure, pymongo.errors.InvalidOperation))


def run_in_transaction(
    client,
    operation: Callable[[Any], T],
    fallback_operation: Optional[Callable[[], T]] = None,
) -> T:
    """
    Execute ``operation(session)`` inside a MongoDB ACID transaction if available.
    If the deployment does not support multi-document transactions and
    ``fallback_operation`` is provided, execute ``fallback_operation()`` instead.
    """
    session = None
    try:
        session = client.start_session()
    except Exception:
        if fallback_operation is not None:
            return fallback_operation()
        raise

    try:
        with session:
            with session.start_transaction():
                return operation(session)
    except AbortTransaction:
        # Transaction is already aborted by the context manager exit.
        raise
    except (pymongo.errors.OperationFailure, pymongo.errors.InvalidOperation):
        if fallback_operation is not None:
            return fallback_operation()
        raise
