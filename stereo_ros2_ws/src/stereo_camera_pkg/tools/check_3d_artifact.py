#!/usr/bin/env python3
"""Inspect simple metadata from .ply/.pcd/.obj 3D artifact files."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def expand_path(path: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(path))).resolve()


def parse_ply_header(path: Path) -> dict:
    result = {
        "kind": "ply",
        "format": "unknown",
        "vertices": "unknown",
        "faces": "unknown",
        "has_color": False,
        "has_normals": False,
        "parse_note": "",
    }
    try:
        with path.open("rb") as f:
            first = f.readline().decode("ascii", errors="replace").strip()
            if first != "ply":
                result["parse_note"] = "not a PLY header"
                return result
            for _ in range(500):
                raw = f.readline()
                if not raw:
                    result["parse_note"] = "header ended unexpectedly"
                    break
                line = raw.decode("ascii", errors="replace").strip()
                if line.startswith("format "):
                    result["format"] = line.split()[1]
                elif line.startswith("element vertex "):
                    result["vertices"] = line.split()[-1]
                elif line.startswith("element face "):
                    result["faces"] = line.split()[-1]
                elif line in ("property uchar red", "property uint8 red"):
                    result["has_color"] = True
                elif line == "property float nx":
                    result["has_normals"] = True
                elif line == "end_header":
                    break
    except Exception as exc:
        result["parse_note"] = f"could not parse header: {exc}"
    return result


def parse_pcd_header(path: Path) -> dict:
    result = {
        "kind": "pcd",
        "format": "unknown",
        "points": "unknown",
        "width": "unknown",
        "height": "unknown",
        "fields": "unknown",
        "has_color": False,
        "parse_note": "",
    }
    try:
        with path.open("rb") as f:
            for _ in range(200):
                raw = f.readline()
                if not raw:
                    result["parse_note"] = "header ended unexpectedly"
                    break
                line = raw.decode("ascii", errors="replace").strip()
                upper = line.upper()
                if upper.startswith("FIELDS "):
                    fields = line.split()[1:]
                    result["fields"] = " ".join(fields)
                    result["has_color"] = "rgb" in fields or "rgba" in fields
                elif upper.startswith("WIDTH "):
                    result["width"] = line.split()[-1]
                elif upper.startswith("HEIGHT "):
                    result["height"] = line.split()[-1]
                elif upper.startswith("POINTS "):
                    result["points"] = line.split()[-1]
                elif upper.startswith("DATA "):
                    result["format"] = line.split()[-1]
                    break
    except Exception as exc:
        result["parse_note"] = f"could not parse header: {exc}"
    return result


def parse_obj_counts(path: Path) -> dict:
    result = {"kind": "obj", "vertices": 0, "faces": 0, "parse_note": ""}
    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("v "):
                    result["vertices"] += 1
                elif line.startswith("f "):
                    result["faces"] += 1
    except Exception as exc:
        result["parse_note"] = f"could not parse OBJ: {exc}"
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check metadata of .ply/.pcd/.obj files.")
    parser.add_argument("--file", required=True, help="Artifact file path.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    path = expand_path(args.file)

    print("========== 3D Artifact Check ==========")
    print(f"path       : {path}")

    if not path.exists():
        print("exists     : no")
        print("[ERROR] File does not exist.", file=sys.stderr)
        return 2

    size_mb = path.stat().st_size / (1024.0 * 1024.0)
    ext = path.suffix.lower()
    print("exists     : yes")
    print(f"size MB    : {size_mb:.3f}")
    print(f"extension  : {ext}")

    if ext == ".ply":
        meta = parse_ply_header(path)
        print(f"format     : {meta['format']}")
        print(f"vertices   : {meta['vertices']}")
        print(f"faces      : {meta['faces']}")
        print(f"has color  : {meta['has_color']}")
        print(f"has normals: {meta['has_normals']}")
        if meta["format"] != "ascii":
            print("note       : binary or unknown PLY; only header metadata was parsed")
        if meta["parse_note"]:
            print(f"parse note : {meta['parse_note']}")
    elif ext == ".pcd":
        meta = parse_pcd_header(path)
        print(f"format     : {meta['format']}")
        print(f"points     : {meta['points']}")
        print(f"width      : {meta['width']}")
        print(f"height     : {meta['height']}")
        print(f"fields     : {meta['fields']}")
        print(f"has color  : {meta['has_color']}")
        if meta["parse_note"]:
            print(f"parse note : {meta['parse_note']}")
    elif ext == ".obj":
        meta = parse_obj_counts(path)
        print(f"vertices   : {meta['vertices']}")
        print(f"faces      : {meta['faces']}")
        if meta["parse_note"]:
            print(f"parse note : {meta['parse_note']}")
    else:
        print("note       : supported extensions are .ply, .pcd, .obj")

    print("=======================================")
    return 0


if __name__ == "__main__":
    sys.exit(main())

