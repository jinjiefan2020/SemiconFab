#!/usr/bin/env python3
"""Verify the pinned component subset; regenerate the public mirrors and Twin data.

The default run is offline. Use --archives DIR with both named source ZIPs
(or --fetch) to recreate the subset. --check never writes to the checkout.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sys
import tempfile
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
COUNTS = {"A": 120, "B": 104, "C": 92}
ROUTES = "mimac2026/data/routes.json"
CONFIG = "mimac2026/mimac2026/data/fab_config.json"
SCHEMA = "schema/schema.json"
SCHEMA_ID = "https://semiconfab.org/schema/equipment/1.0/schema.json"
SCHEMA_MIRRORS = ("schema.json", "schema/equipment/1.0/schema.json")
PUBLIC = "benchmark/routes.json"
TWIN = "twin.html"
START = "      // BEGIN GENERATED WAFER ROUTES (scripts/sync_vendor.py)"
END = "      // END GENERATED WAFER ROUTES"

# Update pins only alongside a reviewed upstream release; never infer from HEAD.
SYNC_DATE = "2026-12-14"  # UTC, not the date of a local verification
RELEASES = {
    "mimac2026": {
        "repo": "jinjiefan2020/mimac2026", "tag": "v1.0.1",
        "commit": "435798f545440ac8addf8a0badba1c9e0f09e703",
        "archive": "mimac2026-1.0.1-source.zip", "prefix": "mimac2026/",
        "sha256": "bda17d7046516f6f463a3ba60ee5afd2b39725e2a9bc5caa36da4c28a804c178",
    },
    "schema": {
        "repo": "jinjiefan2020/semiconfab-equipment-schema", "tag": "v1.0.1",
        "commit": "1706fa9d2ea17dbde7d84c67892f0b2b9e9c357e",
        "archive": "semiconfab-equipment-schema-v1.0.1.zip",
        "prefix": "semiconfab-equipment-schema-1.0.1/",
        "sha256": "5fd0f10eafeb030ca475e3693b6a095a455baaa2d24da963277702daae4c1e1f",
    },
}
WHEEL = "benchmark/vendor/simpy-4.1.1-py3-none-any.whl"
WHEEL_SHA = "7c5ae380240fd2238671160e4830956f8055830a8317edf5c05e495b3823cd88"
PINS = {
    "mimac2026/LICENSE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "mimac2026/LICENSES/CC-BY-4.0.txt": "9ba9550ad48438d0836ddab3da480b3b69ffa0aac7b7878b5a0039e7ab429411",
    "mimac2026/LICENSING.md": "e71142dd0f35d0c97afa6769457d18e737d1203fa45c1a3c8b2ab96586fa53d6",
    "mimac2026/NOTICE": "575008f9d1260d601ebbe66c802fe6ba10d3d092e5b760349dfca14cb07d007c",
    "mimac2026/THIRD-PARTY-NOTICES.md": "64f1e5e55f836a4bc26d33aae9653b415715003dc63b07e7ceb4c06ffb29c421",
    "mimac2026/data/routes.json": "95799cee3efeb8b6b47070754024739394f9b6c2157652a427a3a06a0fd53f79",
    "mimac2026/mimac2026/_engine/__init__.py": "0e696392144b1af5b8cbc65e09f6a82b7426577bf996854db97987f5c55d4e7a",
    "mimac2026/mimac2026/_engine/baselines.py": "805dceefaad5fc2790042638eb8066c80d543590b0aa6d55e3bba2ebf7be7181",
    "mimac2026/mimac2026/_engine/events.py": "4e4891c4e79dedd01b37c9c930bc272689b2f65fbd4d87d1e958ba8531fd4c8d",
    "mimac2026/mimac2026/_engine/gym_api.py": "42e7ca6f6fae70ea663e9487c982d0cf99bf2311dada8bb41913a4ca9ffc964e",
    "mimac2026/mimac2026/_engine/metrics.py": "00cd18b77e236948fd83705d1e7838d366b5440896eb79effd333054785c0dc3",
    "mimac2026/mimac2026/_engine/model.py": "701ab7587c0be41bb831af711aa77f9c6369593808f73742af6760e31057e309",
    "mimac2026/mimac2026/_engine/sim.py": "30cbc43aefdec7cbb3215b823a5832210becea6e81cfdc1e42772c9d02581d5a",
    "mimac2026/mimac2026/data/fab_config.json": "c55e32062054aa1dc95519948f3715f606b409dc61dbb9a8102c74a85deea8dd",
    "schema/LICENSES/Apache-2.0.txt": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "schema/schema.json": "dd108062a103a775bff8eeeb5a629c719b6ecc0598f59678594c715ed1dd43e5",
    "simpy/LICENSE.rst": "5f09a7bdf08f239271b15df1cbe2ba7f62649f8b497988274626f48638b84802",
}


def release_url(spec):
    return f"https://github.com/{spec['repo']}/releases/download/{spec['tag']}/{spec['archive']}"


def require_hash(name, data, digest):
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"{name}: SHA256 mismatch")
    return data


def release_bytes(key, path=None):
    """Read only a specific, digest-pinned release archive. Never use a moving branch."""
    spec = RELEASES[key]
    if path is None:
        with urlopen(release_url(spec), timeout=45) as response:
            data = response.read(16 * 1024 * 1024)
    else:
        data = Path(path).read_bytes()
    return require_hash(spec["archive"], data, spec["sha256"])


def upstream_path(name):
    if name == SCHEMA:
        return "schema/schema.json"
    if name == "simpy/LICENSE.rst":
        return "simpy-4.1.1.dist-info/LICENSE.rst"
    return name.split("/", 1)[1]


def load_sources(root, archives, fetch):
    files = {}
    for key, spec in RELEASES.items():
        names = [p for p in PINS if p.startswith(key + "/")]
        if archives is not None or fetch:
            path = None if fetch else archives / spec["archive"]
            with ZipFile(io.BytesIO(release_bytes(key, path))) as z:
                for name in names:
                    files[name] = z.read(spec["prefix"] + upstream_path(name))
        else:
            for name in names:
                files[name] = (root / "vendor" / name).read_bytes()
    wheel = require_hash(WHEEL, (root / WHEEL).read_bytes(), WHEEL_SHA)
    with ZipFile(io.BytesIO(wheel)) as z:
        files["simpy/LICENSE.rst"] = z.read(upstream_path("simpy/LICENSE.rst"))
    for name, digest in PINS.items():
        require_hash(name, files[name], digest)
    return files


def verify_schema(data):
    require_hash(SCHEMA, data, PINS[SCHEMA])
    schema = json.loads(data)
    if schema.get("$id") != SCHEMA_ID:
        raise ValueError("Review the expected schema version and canonical URL before syncing")
    return schema


def checked_schema(root=ROOT):
    """Load only the pinned schema and its two aliases, including in catalog builds."""
    data = (root / "vendor" / SCHEMA).read_bytes()
    schema = verify_schema(data)
    for path in SCHEMA_MIRRORS:
        if (root / path).read_bytes() != data:
            raise ValueError(f"{path}: stale equipment schema")
    return schema


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def validate(routes, name):
    if not isinstance(routes, dict) or routes.keys() != COUNTS.keys():
        raise ValueError(f"{name}: expected products A, B and C")
    for product, length in COUNTS.items():
        steps = routes[product]
        if not isinstance(steps, list) or len(steps) != length:
            raise ValueError(f"{name}: {product} expected {length} steps")
        for index, item in enumerate(steps, 1):
            location = f"{name}: {product}:{index}"
            if not isinstance(item, dict) or set(item) - {"step", "tool_group", "recipe"}:
                raise ValueError(f"{location} unexpected step fields")
            if type(item.get("step")) is not int or item["step"] != index:
                raise ValueError(f"{location} step number out of sequence")
            for field, pattern in (("tool_group", r"TG[0-9]{2}_[A-Z0-9_]+"), ("recipe", r"REC_[A-Z0-9_]+")):
                if field == "recipe" and field not in item:
                    continue  # An absent recipe is not a null, empty, or invented recipe.
                if not isinstance(item.get(field), str) or not re.fullmatch(pattern, item[field]):
                    raise ValueError(f"{location} invalid {field}")
    return routes


def read_routes(data, name):
    doc = json.loads(data, object_pairs_hook=unique_keys)
    if doc["_meta"]["product_step_counts"] != COUNTS:
        raise ValueError(f"{name}: product step counts do not match MIMAC v1")
    return validate({k: v["route"] for k, v in doc["products"].items()}, name)


def block(routes):
    lines = [START, "      // prettier-ignore", "      const EMBEDDED_WAFER_ROUTES = {"]
    for product in COUNTS:
        lines.append('        "' + product + '": [')
        lines.append(",\n".join("          " + json.dumps(step, ensure_ascii=True)
                                  for step in routes[product]))
        lines.append("        ]" + ("," if product != "C" else ""))
    return "\n".join(lines + ["      };", END])


def compare(expected, actual, name):
    for product, steps in expected.items():
        for i, item in enumerate(steps):
            if item != actual[product][i]:
                raise ValueError(f"{name}: {product}:{i + 1} step/tool_group/recipe diverged")


def vendor_doc():
    source = RELEASES["mimac2026"]
    upstream = f"https://github.com/{source['repo']}/tree/{source['tag']}"
    lines = [
        "# Read-only browser runtime and schema mirror",
        "",
        f"Snapshot date: {SYNC_DATE} UTC. Generated by `scripts/sync_vendor.py`; do not edit by hand.",
        "Make changes and publish releases only in the upstream repositories. Refresh this mirror from a reviewed release.",
        "The platform license does not replace upstream terms.",
        "",
        "Pyodide mounts the seven frozen engine modules as `/mimac2026/` and reads the synthetic configuration",
        "as `/fab_config.json` in memory. It does not need the package adapter, CLI or release bundle.",
        f"See the [formal T1 results]({upstream}/results/formal-t1) upstream. No result files are mirrored.",
        "The browser uses the local SimPy wheel below, not the upstream replay environment.",
        "",
    ]
    for name, spec in RELEASES.items():
        repo, commit = spec["repo"], spec["commit"]
        lines += [
            f"- [{repo}](https://github.com/{repo}) [{spec['tag']}]({release_url(spec)}) · "
            f"[{commit}](https://github.com/{repo}/tree/{commit}) · ZIP SHA256 `{spec['sha256']}`",
        ]
    lines += [
        f"- SimPy 4.1.1 · `{WHEEL}` · SHA256 `{WHEEL_SHA}`. Its MIT notice is extracted verbatim.",
        "",
        "## Attribution",
        "",
        "SemiconFab.org, MIMAC-2026 Benchmark Testbed, SPEC v1.0. Frozen engine: Apache-2.0.",
        "Synthetic configuration and routes: [CC BY 4.0](mimac2026/LICENSES/CC-BY-4.0.txt).",
        "See [the component map](mimac2026/LICENSING.md) and [NOTICE](mimac2026/NOTICE).",
        "The route JSON is unchanged. Twin embeds just the three ordered step lists, without document metadata.",
        "Equipment schema © 2026 SemiconFab.org: [Apache-2.0](schema/LICENSES/Apache-2.0.txt).",
        "No validator code, equipment catalog or prices are included. [SimPy license](simpy/LICENSE.rst).",
        "",
        "## Sync and verify",
        "",
        "1. From the site root, run `python3 scripts/sync_vendor.py --archives DIR` with both named ZIPs above,",
        "   or `python3 scripts/sync_vendor.py --fetch` to retrieve those exact releases. All input hashes are pinned.",
        "2. Offline, `python3 scripts/sync_vendor.py` rebuilds derived files from verified vendor inputs.",
        "   `python3 scripts/sync_vendor.py --check` verifies without writing; it also compares every route step.",
        "3. `python3 scripts/sync_vendor.py --check --fetch` compares local files to the public archives without writing.",
        "4. Update pins, date and notices only after reviewing a new release. Commit all regenerated files together.",
        "",
        "## Byte-for-byte copies",
        "",
        "| Local path relative to vendor/ | Upstream path in the named archive | SHA256 |",
        "| --- | --- | --- |",
    ]
    for name, digest in sorted(PINS.items()):
        lines.append(f"| `{name}` | `{upstream_path(name)}` | `{digest}` |")
    lines += [
        "",
        "## Generated public paths (never edit these directly)",
        "",
        f"- `/{PUBLIC}` is byte-identical to `{ROUTES}`.",
        f"- `/{SCHEMA_MIRRORS[0]}` and `/{SCHEMA_MIRRORS[1]}` are byte-identical to `{SCHEMA}`.",
        "- `twin.html` embeds all 316 ordered steps with tool groups and original recipe presence/values.",
    ]
    return ("\n".join(lines) + "\n").encode()


def sync(root=ROOT, *, check=False, archives=None, fetch=False):
    files = load_sources(root, archives, fetch)
    verify_schema(files[SCHEMA])
    routes = read_routes(files[ROUTES], ROUTES)
    mix = json.loads(files[CONFIG])["product_mix"]
    for product, steps in routes.items():
        if [s["tool_group"] for s in steps] != mix[product]["route"]:
            raise ValueError(f"{product}: routes and packaged configuration disagree")

    html = (root / TWIN).read_bytes().decode()
    declaration = "const EMBEDDED_WAFER_ROUTES = "
    if any(html.count(s) != 1 for s in (START, END, declaration)):
        raise ValueError("Twin: missing or ambiguous route markers")
    start = html.index(START)
    end = html.index(END, start) + len(END)
    updated = html[:start] + block(routes) + html[end:]
    if check:
        compare(routes, read_routes((root / PUBLIC).read_bytes(), PUBLIC), PUBLIC)
        literal = html[start:end].split(declaration, 1)[1].rsplit(";", 1)[0]
        embedded = validate(json.loads(literal, object_pairs_hook=unique_keys), TWIN)
        compare(routes, embedded, TWIN)

    outputs = {f"vendor/{name}": b for name, b in files.items()}
    outputs["vendor/VENDOR.md"] = vendor_doc()
    outputs[PUBLIC] = files[ROUTES]
    for path in SCHEMA_MIRRORS:
        outputs[path] = files[SCHEMA]
    outputs[TWIN] = updated.encode()
    for file in (root / "vendor").rglob("*"):
        if file.is_symlink() or (file.is_file() and file.relative_to(root).as_posix() not in outputs):
            raise ValueError(f"Unexpected vendored file: {file}")
    for name, data in outputs.items():
        path = root / name
        if path.is_file() and path.read_bytes() == data:
            continue
        if check:
            raise ValueError(f"{name}: missing or stale; run scripts/sync_vendor.py")
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as temporary:
            draft = Path(temporary) / path.name
            draft.write_bytes(data)
            draft.replace(path)
    return routes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify without writing")
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--archives", type=Path, help="directory with both pinned release ZIPs")
    sources.add_argument("--fetch", action="store_true", help="download digest-pinned ZIPs from GitHub")
    args = parser.parse_args()
    try:
        routes = sync(check=args.check, archives=args.archives, fetch=args.fetch)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, BadZipFile) as exc:
        sys.exit(f"Vendor verification failed: {exc}")
    steps = [step for product in routes.values() for step in product]
    print(f"Verified {len(PINS)} vendored files, both schema mirrors and {len(steps)} steps "
          f"({sum('recipe' in s for s in steps)} explicit recipes).")


if __name__ == "__main__":
    main()
