#!/usr/bin/env python3
"""Derive an in-memory preview only. No write path to the frozen public BOM."""
import json
from price_rules import ROOT, price_range


def preview(tools, estimates, catalog):
    groups = {}
    for tool in tools:
        tid = tool["tool_id"]
        est = estimates.get(tid)
        if not isinstance(est, dict):
            est = {}
        bounds = price_range(est)
        # Don't inherit another ID's price from a matching display name.
        if tid not in groups:
            groups[tid] = {
                "tool_id": tid,
                "vendor": tool["vendor"],
                "model": tool["model"],
                "category": tool["category"],
                "bay": tool["bay"],
                "count": 0,
                "low_usd": bounds[0] if bounds is not None else None,
                "high_usd": bounds[1] if bounds is not None else None,
                "condition": est.get("condition"),
                "basis": est.get("basis") if bounds is not None else "unknown",
                "source_url": est.get("source_url") or "",
                "note": est.get("note") or "",
                "conformance_level": catalog.get(tid, {}).get("conformance_level") or "draft",
                "positions": [],
            }
            if bounds is None:
                groups[tid]["price_status"] = "missing"
        item = groups[tid]
        item["count"] += 1
        item["positions"].append({"x": tool["x"], "z": tool["z"]})
    return sorted(groups.values(), key=lambda item:
                  -1 if item["low_usd"] is None else
                  (item["low_usd"] + item["high_usd"]) * item["count"], reverse=True)


if __name__ == "__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    tools = json.loads((ROOT / "twin/layout-default.json").read_bytes())["tools"]
    estimates = json.loads((ROOT / "data/price_estimates.json").read_bytes())
    catalog = {x["record_id"]: x for x in json.loads((ROOT / "catalog.json").read_bytes())}
    items = preview(tools, estimates, catalog)
    missing = 0
    for row in items:
        if row.get("price_status") == "missing":
            missing += row["count"]
            print(f"{row['tool_id']}: price_status=missing ({row['count']} tools)")
    print(f"READ-ONLY: {len(tools)} tools, {len(items)} groups, missing price: {missing}. Public BOM not written.")
