"""
Centralized Excess Stock Calculation & Optimization Engine (E6 - Original S0 Requirement).
Module: backend.excess_stock
Team: 9 - Online Fashion Inventory & Warehouse Management System (AtelierIMS)

Approved Mathematical Model:
- EXCESS_STOCK_MULTIPLIER = 2.5
- DEFAULT_FALLBACK_REORDER_LEVEL = 10
- Excess Threshold = math.ceil(reorder_level * EXCESS_STOCK_MULTIPLIER)
- Excess Quantity = max(0, QOH - Excess Threshold)
- Classified as Excess Stock only when QOH > Excess Threshold
- Available Quantity = max(0, QOH - Reserved Quantity)
- Transferable Excess = min(Excess Quantity, Available Quantity)
"""

import math
from typing import Dict, Any, List, Optional

EXCESS_STOCK_MULTIPLIER: float = 2.5
DEFAULT_FALLBACK_REORDER_LEVEL: int = 10


def calculate_excess_stock(
    quantity_on_hand: int,
    reorder_level: Optional[int],
    reserved_quantity: int = 0
) -> Dict[str, Any]:
    """
    Pure, deterministic excess stock calculation function.
    Safely handles edge cases: negative/zero reorder levels, nulls, and reservations.
    """
    qoh = max(0, int(quantity_on_hand or 0))

    # Reorder level sanitization with robust fallback
    rl = int(reorder_level or 0) if reorder_level is not None else DEFAULT_FALLBACK_REORDER_LEVEL
    if rl <= 0:
        rl = DEFAULT_FALLBACK_REORDER_LEVEL

    reserved = max(0, int(reserved_quantity or 0))

    # Excess threshold calculation using math.ceil for integer garment pieces
    threshold = math.ceil(rl * EXCESS_STOCK_MULTIPLIER)

    # Classification condition: strictly QOH > Excess Threshold
    is_excess = qoh > threshold
    excess_qty = max(0, qoh - threshold) if is_excess else 0

    # Physical available inventory after pending reservations
    available_qty = max(0, qoh - reserved)

    # Transferable excess cannot exceed physical unreserved units
    transferable_excess = min(excess_qty, available_qty)

    return {
        "reorder_level": rl,
        "excess_threshold": threshold,
        "is_excess": is_excess,
        "excess_quantity": excess_qty,
        "available_quantity": available_qty,
        "transferable_excess": transferable_excess
    }


def enrich_inventory_item(
    inv_doc: Dict[str, Any],
    product_doc: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Enriches an inventory record with derived excess metrics and product metadata.
    Does NOT mutate underlying database documents.
    """
    prod = product_doc or {}
    qoh = int(inv_doc.get("quantity_on_hand", 0))
    reorder = inv_doc.get("reorder_level")
    reserved = int(inv_doc.get("reserved_quantity", 0))

    calc = calculate_excess_stock(qoh, reorder, reserved)

    price_inr = float(prod.get("price_inr", inv_doc.get("price_inr", 0.0)) or 0.0)
    excess_val = round(calc["excess_quantity"] * price_inr, 2)
    transferable_val = round(calc["transferable_excess"] * price_inr, 2)

    # Derived stock_status without altering database documents
    if qoh == 0:
        stock_status = "OUT_OF_STOCK"
    elif qoh <= calc["reorder_level"]:
        stock_status = "LOW_STOCK"
    elif calc["is_excess"]:
        stock_status = "EXCESS_STOCK"
    else:
        stock_status = "NORMAL"

    enriched = {
        "inventory_id": str(inv_doc.get("inventory_id") or inv_doc.get("_id") or ""),
        "sku": inv_doc.get("sku", ""),
        "product_name": prod.get("product_name", inv_doc.get("product_name", "")),
        "category": prod.get("category", inv_doc.get("category", "")),
        "brand": prod.get("brand", inv_doc.get("brand", "")),
        "size": prod.get("size", inv_doc.get("size", "")),
        "colour": prod.get("colour", inv_doc.get("colour", "")),
        "location_id": inv_doc.get("location_id", ""),
        "location_name": inv_doc.get("location_name", ""),
        "location_type": inv_doc.get("location_type", ""),
        "city": inv_doc.get("city", ""),
        "price_inr": price_inr,
        "quantity_on_hand": qoh,
        "reserved_quantity": reserved,
        "available_quantity": calc["available_quantity"],
        "reorder_level": calc["reorder_level"],
        "excess_threshold": calc["excess_threshold"],
        "is_excess": calc["is_excess"],
        "excess_quantity": calc["excess_quantity"],
        "transferable_excess": calc["transferable_excess"],
        "excess_value_inr": excess_val,
        "transferable_value_inr": transferable_val,
        "stock_status": stock_status
    }
    return enriched


def evaluate_excess_stock_dataset(
    inventory_items: List[Dict[str, Any]],
    products_map: Dict[str, Dict[str, Any]],
    location_id: Optional[str] = "all",
    category: Optional[str] = "All",
    search: Optional[str] = "",
    sort_by: str = "excess_quantity",
    sort_order: str = "desc",
    skip: int = 0,
    limit: int = 100
) -> Dict[str, Any]:
    """
    Evaluates an inventory dataset in memory, filters for excess-stock items,
    applies business search/filters, computes aggregates, and returns paginated result.
    """
    excess_items = []
    tot_excess_units = 0
    tot_transferable_units = 0
    tot_excess_valuation = 0.0
    tot_transferable_valuation = 0.0

    search_term = (search or "").strip().lower()
    norm_cat = (category or "").strip()
    norm_loc = (location_id or "").strip()

    for inv in inventory_items:
        prod = products_map.get(inv.get("sku", ""), {})
        enriched = enrich_inventory_item(inv, prod)

        # Must qualify as excess stock
        if not enriched["is_excess"]:
            continue

        # Location filter
        if norm_loc and norm_loc.lower() != "all" and enriched["location_id"] != norm_loc:
            continue

        # Category filter
        if norm_cat and norm_cat.lower() != "all" and enriched["category"].lower() != norm_cat.lower():
            continue

        # Search filter
        if search_term:
            match_fields = [
                enriched["sku"],
                enriched["product_name"],
                enriched["category"],
                enriched["brand"],
                enriched["location_id"],
                enriched["location_name"],
                enriched["city"],
                enriched["size"],
                enriched["colour"]
            ]
            if not any(search_term in str(f).lower() for f in match_fields):
                continue

        # Accumulate metrics
        tot_excess_units += enriched["excess_quantity"]
        tot_transferable_units += enriched["transferable_excess"]
        tot_excess_valuation += enriched["excess_value_inr"]
        tot_transferable_valuation += enriched["transferable_value_inr"]
        excess_items.append(enriched)

    # Sorting
    reverse_sort = (sort_order.lower() == "desc")
    sort_keys = {
        "excess_quantity": lambda x: x["excess_quantity"],
        "transferable_excess": lambda x: x["transferable_excess"],
        "excess_value_inr": lambda x: x["excess_value_inr"],
        "quantity_on_hand": lambda x: x["quantity_on_hand"],
        "sku": lambda x: x["sku"],
        "product_name": lambda x: x["product_name"],
        "reorder_level": lambda x: x["reorder_level"],
        "threshold": lambda x: x["excess_threshold"]
    }
    key_func = sort_keys.get(sort_by, lambda x: x["excess_quantity"])
    excess_items.sort(key=key_func, reverse=reverse_sort)

    total_count = len(excess_items)

    # Pagination
    if limit > 0:
        paged_items = excess_items[skip:skip + limit]
    else:
        paged_items = excess_items[skip:]

    return {
        "success": True,
        "count": total_count,
        "total_excess_units": tot_excess_units,
        "total_transferable_units": tot_transferable_units,
        "total_excess_valuation_inr": round(tot_excess_valuation, 2),
        "total_transferable_valuation_inr": round(tot_transferable_valuation, 2),
        "multiplier_used": EXCESS_STOCK_MULTIPLIER,
        "items": paged_items
    }

