"""Read-only cleanroom WFE estimate. Never treat a missing bound as zero."""
from collections import defaultdict
import json
from price_rules import ROOT, price_range


def calculate(tools, estimates):
    groups = defaultdict(lambda: {"low": 0, "high": 0, "count": 0, "priced": 0})
    for tool in tools:
        g = groups[tool.get("category", "other")]
        g["count"] += 1
        bounds = price_range(estimates.get(tool["tool_id"]))
        if bounds is None:
            continue
        g["priced"] += 1
        g["low"] += bounds[0]
        g["high"] += bounds[1]
    priced = sum(g["priced"] for g in groups.values())
    lo = sum(g["low"] for g in groups.values()) if priced else None
    hi = sum(g["high"] for g in groups.values()) if priced else None
    for g in groups.values():
        if not g["priced"]:
            g["low"] = g["high"] = None
    return groups, priced, lo, hi


def report(tools, estimates):
    groups, priced, lo, hi = calculate(tools, estimates)
    print(f"Tools priced: {priced}/{len(tools)}. Missing prices: {len(tools) - priced}.")
    if not priced:
        print("No priced tools: WFE unavailable.")
        return
    label = "Total" if priced == len(tools) else "Partial subtotal (priced tools only)"
    mid = (lo + hi) / 2
    print(f"WFE {label}: low ${lo:,.0f}; midpoint ${mid:,.0f}; high ${hi:,.0f}")
    for cat, g in sorted(groups.items(), key=lambda kv: kv[1]["low"] if kv[1]["priced"] else -1, reverse=True):
        coverage = f'{g["priced"]}/{g["count"]}'
        if not g["priced"]:
            print(f"{cat} ({coverage}): missing price")
            continue
        amount = (g["low"] + g["high"]) / 2
        share = f"{amount / mid:.1%} of priced WFE" if mid else "share unavailable"
        print(f'{cat} ({coverage} priced): ${g["low"]:,.0f} to ${g["high"]:,.0f}; {share}')


if __name__ == "__main__":
    report(json.loads((ROOT / "twin/layout-default.json").read_bytes())["tools"],
           json.loads((ROOT / "data/price_estimates.json").read_bytes()))
