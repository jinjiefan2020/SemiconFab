#!/usr/bin/env python3
"""Build a static preview from reviewed Git blobs. No upload or deployment."""
import argparse
from hashlib import sha256
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZipInfo

from check_site import INTERNAL, PUBLIC_DATA, PUBLIC_DOCS, REQUIRED, ROOT

ALLOWLIST = "scripts/pages-public.txt"
CONTROL = {"_headers", "_redirects"}
DIRECTORIES = {"assets", "benchmark", "css", "data", "diagrams", "js", "schema", "twin", "vendor"}


def reviewed_paths(text):
    paths = text.splitlines()
    if paths != sorted(set(paths)) or len({p.lower() for p in paths}) != len(paths):
        raise ValueError("Use one unique, sorted, case-unambiguous literal path per line")
    for path in paths:
        parts = path.split("/")
        if any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", p) or p.endswith(".") for p in parts):
            raise ValueError("Unsafe allowlist path")
        if ((len(parts) > 1 and parts[0] not in DIRECTORIES)
                or (path.startswith("_") and path not in CONTROL)
                or (path.startswith("data/") and path not in PUBLIC_DATA)
                or (path.endswith(".md") and len(parts) == 1
                    and path not in PUBLIC_DOCS | {"TRADEMARK.md", "THIRD-PARTY-NOTICES.md"})
                or path in INTERNAL or path == "benchmark/routes-v1.1.json"):
            raise ValueError(f"Restricted path: {path}")
    if (REQUIRED | PUBLIC_DOCS | PUBLIC_DATA | CONTROL) - set(paths):
        raise ValueError("Required page, runtime asset, data or Pages control missing")
    return paths


def collect(root=ROOT):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root)

    index = {}
    for entry in git("ls-files", "--stage", "-z").split(b"\0")[:-1]:
        meta, path = entry.decode().split("\t", 1)
        mode, oid, stage = meta.split()
        if stage != "0" or mode not in {"100644", "100755"}:
            raise ValueError("Unmerged, symlink or non-file Git entry")
        index[path] = oid

    def blob(name):
        if name not in index:
            raise ValueError(f"Not tracked: {name}")
        source = root / name
        if source.resolve(strict=True) != source or not source.is_file():
            raise ValueError(f"Unsafe source: {name}")
        data = git("cat-file", "blob", index[name])
        if source.read_bytes() != data:
            raise ValueError(f"Unstaged change: {name}")
        return data

    paths = reviewed_paths(blob(ALLOWLIST).decode("ascii"))
    blob(".pagesignore")
    # A second inventory check, never the source of the files we export.
    hidden = set(git("ls-files", "-ci", "-z", "--exclude-from=.pagesignore").decode().split("\0"))
    if set(index) - hidden != set(paths):
        raise ValueError("Review unclassified, missing or excluded paths; do not auto-expand the allowlist")
    return {path: blob(path) for path in paths}


def fresh(path):
    path = Path(os.path.abspath(path))
    if (path.resolve() != path or path.exists() or path.is_symlink()
            or not path.parent.is_dir() or ".git" in path.parts):
        raise ValueError(f"Expected a new destination under a real existing directory: {path}")
    return path


def build(files, output, archive=None):
    reviewed_paths("\n".join(files))
    output = fresh(output)
    if archive:
        archive = fresh(archive)
        if archive == output:
            raise ValueError("Output directory and archive must differ")
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "site"
        stage.mkdir()
        for name, data in files.items():
            dest = stage / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as f:
                f.write(data)
        stage.rename(output)
    if archive:
        # Fixed ordering/metadata and stored bytes make the ZIP independent of zlib and mtimes.
        with ZipFile(archive, "x") as z:
            for name, data in files.items():
                info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                z.writestr(info, data)
        print(f"ZIP SHA256 {sha256(archive.read_bytes()).hexdigest()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="Fresh static root")
    parser.add_argument("--zip", type=Path, help="Optional new ZIP outside the static root")
    args = parser.parse_args()
    files = collect()
    build(files, args.output, args.zip)
    print(f"Exported {len(files) - len(CONTROL)} public files and {len(CONTROL)} Pages controls")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Static build refused: {exc}")
