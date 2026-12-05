#!/usr/bin/env python3
"""Package dsh.purge into {id}_{version}.zip with plugin.json at archive root."""
import json
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
SKIP_DIRS = {"node_modules", ".git", "__pycache__"}
SKIP_FILES = {".DS_Store"}


def manifest():
    return json.loads((SRC / "plugin.json").read_text(encoding="utf-8"))


def collect():
    files = []
    for dirpath, dirnames, filenames in os.walk(SRC):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if name in SKIP_FILES:
                continue
            files.append((Path(dirpath) / name).relative_to(SRC))
    return sorted(files)


def main():
    m = manifest()
    plugin_id, version = m["id"], m["version"]
    out = ROOT / f"{plugin_id}_{version}.zip"
    files = collect()

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in files:
            zf.write(SRC / rel, rel.as_posix())

    total = out.stat().st_size
    biggest = max(files, key=lambda p: (SRC / p).stat().st_size)
    unpacked = sum((SRC / p).stat().st_size for p in files)
    print(f"id       : {plugin_id}")
    print(f"version  : {version}")
    print(f"publisher: {m.get('publisher')}")
    print(f"repo     : {m.get('repository')}")
    print(f"archive  : {out.name}  ({total} bytes)")
    print(f"files    : {len(files)}")
    print(f"unpacked : {unpacked} bytes")
    print(f"largest  : {biggest.as_posix()} ({(SRC / biggest).stat().st_size} bytes)")

    problems = []
    if total > 16 * 1024 * 1024:
        problems.append("archive exceeds 16 MiB")
    if len(files) > 512:
        problems.append("more than 512 files")
    if unpacked > 32 * 1024 * 1024:
        problems.append("unpacked exceeds 32 MiB")
    for rel in files:
        size = (SRC / rel).stat().st_size
        if size > 4 * 1024 * 1024:
            problems.append(f"{rel.as_posix()} exceeds 4 MiB")
        posix = rel.as_posix()
        if posix.startswith("/") or ".." in rel.parts or "\\" in posix:
            problems.append(f"illegal path {posix}")
    with zipfile.ZipFile(out) as zf:
        if zf.testzip() is not None:
            problems.append("zip integrity check failed")
        if "plugin.json" not in zf.namelist():
            problems.append("plugin.json is not at archive root")
    if problems:
        print("FAIL: " + "; ".join(problems))
        return 1
    print("checks   : OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
