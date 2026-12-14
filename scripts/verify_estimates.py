#!/usr/bin/env python3
"""Fail closed on changes to any of the four approved October 2026 price copies."""
from hashlib import sha256
import json
import re
from price_rules import ROOT, price_range

# From e9f7102f8a57be5042198f3e976e4259575a2187. No automatic refresh command.
PINS = {
    "data/price_estimates.json": "b8ed3e89918eef0ee80d863b8f4cd01e9d8fa5891f4b0b99b9064156e63ac8ed",
    "js/price-estimates-fallback.js": "189a0650b8c1dbcb751c88ba377aef9d89e5fab5f9327cf4aa65779062a3baf0",
    "data/twin_bom_costs.json": "d89d59da3a371f4efaee7f2f16ce2572c2e595deadaef28e9454f33bb2093fd0",
    "fab-capex.html": "15167e67c568f93bfd865f617ba3cb43809148ffa3a78da905b5215c6060535e",
}


def verify(root=ROOT):
    copies = {}
    for path, expected in PINS.items():
        raw = (root / path).read_bytes()
        if path == "fab-capex.html":
            sections = re.findall(br'<script id="embedded-bom-data".*?</script>', raw, re.S)
            if len(sections) != 1 or raw.count(b'id="embedded-bom-data"') != 1:
                raise ValueError("Expected one embedded BOM")
            raw = sections[0]
        if sha256(raw).hexdigest() != expected:
            raise ValueError(f"{path}: G2 snapshot changed; stop and obtain separate batch approval")
        copies[path] = raw

    snapshot = json.loads(copies["data/price_estimates.json"])
    ids = {x["record_id"] for x in json.loads((root / "catalog.json").read_bytes())}
    if len(snapshot) != 167 or not snapshot.keys() <= ids:
        raise ValueError("Approved IDs no longer match the catalog")
    reported = [x for x in snapshot.values() if x["basis"] == "reported"]
    if (len(reported) != 36 or any(not x["source_url"].startswith(("http://", "https://")) for x in reported)
        or sum(x["basis"] == "category_estimate" for x in snapshot.values()) != 131
        or any(x["as_of"] != "2026-10" or price_range(x) is None for x in snapshot.values())):
        raise ValueError("Snapshot coverage, citation, or price validation failed")

    bom = json.loads(copies["data/twin_bom_costs.json"])
    embedded = json.loads(copies["fab-capex.html"].split(b">", 1)[1].split(b"</script>", 1)[0])
    if embedded != bom or len(bom) != 103 or sum(x["count"] for x in bom) != 121:
        raise ValueError("BOM coverage or fallback mismatch")
    for row in bom:
        original = snapshot[row["tool_id"]]
        if any(row[k] != original[k] for k in ("low_usd", "high_usd", "basis", "condition", "note", "source_url")):
            raise ValueError("Price or citation differs from the approved snapshot")
    return len(ids), len(snapshot)


if __name__ == "__main__":
    total, size = verify()
    print(f"G2 hashes 4/4 intact; {size}/{total} IDs; {total-size} unpriced; "
          "36 reported citations, 131 category estimates; 103 BOM rows, 121 tools")
