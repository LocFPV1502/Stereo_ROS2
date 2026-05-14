#!/usr/bin/env python3
"""Open a point cloud or mesh using the Open3D viewer."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def expand_path(path: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(path))).resolve()


def import_open3d():
    try:
        import open3d as o3d
        return o3d
    except Exception as exc:
        print("[ERROR] Cannot import Open3D.", file=sys.stderr)
        print("Install with:", file=sys.stderr)
        print("  sudo apt update && sudo apt install python3-pip -y", file=sys.stderr)
        print("  /usr/bin/python3 -m pip install --user open3d numpy", file=sys.stderr)
        print(f"Import error: {exc}", file=sys.stderr)
        sys.exit(1)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="View a PLY/PCD/OBJ point cloud or mesh with Open3D.")
    parser.add_argument("--file", required=True, help="Input file path.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    o3d = import_open3d()
    path = expand_path(args.file)

    if not path.exists():
        print(f"[ERROR] File does not exist: {path}", file=sys.stderr)
        return 2

    ext = path.suffix.lower()
    print(f"[INFO] Opening: {path}")

    if ext in (".obj", ".stl", ".off"):
        mesh = o3d.io.read_triangle_mesh(str(path))
        if len(mesh.vertices) == 0:
            print("[ERROR] Mesh has zero vertices or could not be read.", file=sys.stderr)
            return 3
        if len(mesh.triangles) > 0:
            mesh.compute_vertex_normals()
        print(f"[INFO] Drawing mesh: vertices={len(mesh.vertices)}, triangles={len(mesh.triangles)}")
        o3d.visualization.draw_geometries([mesh], window_name=str(path.name))
        return 0

    if ext in (".ply", ".pcd"):
        # A .ply may be a mesh or a point cloud. Try mesh first, then point cloud.
        mesh = o3d.io.read_triangle_mesh(str(path))
        if len(mesh.vertices) > 0 and len(mesh.triangles) > 0:
            mesh.compute_vertex_normals()
            print(f"[INFO] Drawing mesh: vertices={len(mesh.vertices)}, triangles={len(mesh.triangles)}")
            o3d.visualization.draw_geometries([mesh], window_name=str(path.name))
            return 0

        pcd = o3d.io.read_point_cloud(str(path))
        if len(pcd.points) == 0:
            print("[ERROR] File could not be read as a mesh or point cloud, or it is empty.", file=sys.stderr)
            return 4
        print(f"[INFO] Drawing point cloud: points={len(pcd.points)}, colors={pcd.has_colors()}, normals={pcd.has_normals()}")
        o3d.visualization.draw_geometries([pcd], window_name=str(path.name))
        return 0

    print(f"[ERROR] Unsupported extension: {ext}. Use .ply, .pcd, .obj, .stl, or .off.", file=sys.stderr)
    return 5


if __name__ == "__main__":
    sys.exit(main())

