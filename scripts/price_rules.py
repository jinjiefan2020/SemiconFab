"""Read-only price rules shared by the estimation and BOM scripts."""
from pathlib import Path
from math import isfinite

ROOT = Path(__file__).resolve().parents[1]


def price_range(estimate):
    """Return (lo, hi) or None. A valid explicit zero is not an absent quote."""
    if not isinstance(estimate, dict) or estimate.get("basis") not in (
        "category_estimate", "reported", "observed_listing"
    ):
        return None
    lo, hi = estimate.get("low_usd"), estimate.get("high_usd")
    if not all(type(x) in (int, float) and isfinite(x) and x >= 0 for x in (lo, hi)):
        return None
    return (lo, hi) if lo <= hi else None
