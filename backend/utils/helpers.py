"""Shared helper utilities for backend routes and services."""

import datetime
import re
from typing import Optional


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format (YYYY-MM-DDTHH:MM:SSZ)."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sanitize_doc(doc):
    """Remove MongoDB _id or convert it to string for JSON serialization."""
    if not doc:
        return doc
    if "_id" in doc:
        doc["_id"] = str(doc["_id"])
    return doc


def sanitize_docs(docs):
    """Sanitize a list of MongoDB documents."""
    return [sanitize_doc(d) for d in docs]


def generate_next_id(
    collection,
    field_name: str,
    prefix: str,
    width: int = 4,
    session=None,
    fallback_to_count: bool = False,
) -> str:
    """
    Generate the next sequential string ID (e.g., SUP0001, TXN001201, AUD-RET-00001).
    Shared helper used by all entity ID generators so sequential ID logic lives in one place.
    """
    find_kwargs = {
        "sort": [(field_name, -1)],
    }
    if session is not None:
        find_kwargs["session"] = session

    if fallback_to_count:
        regex_pattern = f"^{re.escape(prefix)}"
        find_kwargs["projection"] = {field_name: 1, "_id": 0}
    else:
        regex_pattern = rf"^{re.escape(prefix)}\d{{{width},}}$"

    latest = collection.find_one({field_name: {"$regex": regex_pattern}}, **find_kwargs)

    if latest and field_name in latest:
        if fallback_to_count:
            match = re.search(r"\d+", str(latest[field_name]))
            if match:
                return f"{prefix}{int(match.group()) + 1:0{width}d}"
        else:
            try:
                num = int(str(latest[field_name])[len(prefix):]) + 1
                return f"{prefix}{num:0{width}d}"
            except (ValueError, IndexError):
                return f"{prefix}{1:0{width}d}"

    if fallback_to_count:
        count_kwargs = {"session": session} if session is not None else {}
        return f"{prefix}{collection.count_documents({}, **count_kwargs) + 1:0{width}d}"

    return f"{prefix}{1:0{width}d}"


def parse_date_param(val: str, is_end: bool = False) -> Optional[str]:
    """
    Validate and normalize date filter string (YYYY-MM-DD or ISO 8601).
    Returns normalized ISO string or raises ValueError.
    """
    if not val:
        return None
    val = val.strip()
    if len(val) == 10:
        try:
            datetime.datetime.strptime(val, "%Y-%m-%d")
            return f"{val}T23:59:59Z" if is_end else f"{val}T00:00:00Z"
        except ValueError:
            raise ValueError(f"Invalid date format '{val}'. Expected YYYY-MM-DD.")
    try:
        iso_clean = val.replace("Z", "+00:00")
        datetime.datetime.fromisoformat(iso_clean)
        return val
    except ValueError:
        raise ValueError(f"Invalid ISO datetime format '{val}'.")
