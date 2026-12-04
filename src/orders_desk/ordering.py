"""Deterministic store/shipping ordering for generated order workbooks."""
from __future__ import annotations


def store_shipping_sort_key(group_key, store_order: dict[str, int]):
    """Sort stores by source-sheet order; for each store, Overnight then Ground."""
    ident, shipping = group_key
    ship_rank = 0 if str(shipping).strip().lower() == "overnight" else 1
    return (store_order.get(str(ident), 10**9), ship_rank, str(ident))
