#!/usr/bin/env python3
"""Create a simple mesh from a cleaned point cloud with Open3D."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import numpy as np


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


def make_report_path(output_path: Path, explicit_report: str) -> Path | None:
    if explicit_report.lower() in ("none", "false", "no", "0"):
        return None
    if explicit_report.lower() != "auto":
        return expand_path(explicit_report)
    reports_dir = Path.home() / "Stereo_ROS2" / "reports"
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    return reports_dir / f"{output_path.stem}_mesh_report_{timestamp}.md"


def write_report(report_path: Path | None, summary: dict) -> None:
    if report_path is None:
        return
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Stage 11 Open3D Mesh Reconstruction Report", ""]
    for key, value in summary.items():
        lines.append(f"- {key}: `{value}`")
    lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[INFO] Report written: {report_path}")


def ensure_normals(pcd, o3d, radius: float, max_nn: int) -> bool:
    if pcd.has_normals():
        print("[INFO] Input point cloud already has normals.")
        return False
    if len(pcd.points) < 3:
        raise RuntimeError("Not enough points to estimate normals.")
    print(f"[INFO] Estimating normals: radius={radius}, max_nn={max_nn}")
    pcd.estimate_normals(search_param=o3d.geometry.KDTreeSearchParamHybrid(radius=radius, max_nn=max_nn))
    pcd.normalize_normals()
    try:
        pcd.orient_normals_consistent_tangent_plane(k=min(30, max(3, len(pcd.points) - 1)))
        print("[INFO] Oriented normals with consistent tangent plane.")
    except Exception as exc:
        print(f"[WARN] Could not orient normals consistently: {exc}")
    return True


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Reconstruct mesh from point cloud using Open3D.")
    parser.add_argument("--input", required=True, help="Input cleaned .ply/.pcd point cloud.")
    parser.add_argument("--output", required=True, help="Output mesh .ply path.")
    parser.add_argument("--method", choices=["poisson", "ball_pivoting", "alpha_shape"], default="poisson", help="Mesh reconstruction method.")
    parser.add_argument("--poisson-depth", type=int, default=8, help="Poisson reconstruction depth.")
    parser.add_argument("--density-quantile", type=float, default=0.02, help="Remove Poisson vertices below this density quantile. Use 0 to disable.")
    parser.add_argument("--alpha", type=float, default=0.05, help="Alpha value for alpha shape.")
    parser.add_argument("--ball-radius", type=float, default=0.03, help="Base radius for ball pivoting.")
    parser.add_argument("--normal-radius", type=float, default=0.1, help="Normal estimation radius if normals are missing.")
    parser.add_argument("--normal-max-nn", type=int, default=30, help="Normal estimation max neighbors if normals are missing.")
    parser.add_argument("--report", default="auto", help="Markdown report path, 'auto', or 'none'. Default: auto.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    o3d = import_open3d()

    input_path = expand_path(args.input)
    output_path = expand_path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not input_path.exists():
        print(f"[ERROR] Input file does not exist: {input_path}", file=sys.stderr)
        return 2

    start = time.time()
    print(f"[INFO] Loading point cloud: {input_path}")
    pcd = o3d.io.read_point_cloud(str(input_path))
    input_points = len(pcd.points)
    print(f"[INFO] Input points: {input_points}")
    if input_points == 0:
        print("[ERROR] Input point cloud is empty or could not be parsed.", file=sys.stderr)
        return 3

    normals_estimated = False
    mesh = None
    density_threshold = None

    if args.method == "poisson":
        normals_estimated = ensure_normals(pcd, o3d, args.normal_radius, args.normal_max_nn)
        print(f"[INFO] Running Poisson reconstruction: depth={args.poisson_depth}")
        mesh, densities = o3d.geometry.TriangleMesh.create_from_point_cloud_poisson(pcd, depth=args.poisson_depth)
        densities = np.asarray(densities)
        if args.density_quantile > 0 and len(densities) > 0:
            density_threshold = float(np.quantile(densities, args.density_quantile))
            print(f"[INFO] Removing low-density vertices below quantile {args.density_quantile}: threshold={density_threshold:.6f}")
            vertices_to_remove = densities < density_threshold
            mesh.remove_vertices_by_mask(vertices_to_remove)
    elif args.method == "ball_pivoting":
        normals_estimated = ensure_normals(pcd, o3d, args.normal_radius, args.normal_max_nn)
        radii = [args.ball_radius, args.ball_radius * 2.0, args.ball_radius * 4.0]
        print(f"[INFO] Running ball pivoting with radii={radii}")
        mesh = o3d.geometry.TriangleMesh.create_from_point_cloud_ball_pivoting(pcd, o3d.utility.DoubleVector(radii))
    elif args.method == "alpha_shape":
        print(f"[INFO] Running alpha shape: alpha={args.alpha}")
        mesh = o3d.geometry.TriangleMesh.create_from_point_cloud_alpha_shape(pcd, args.alpha)
    else:
        raise RuntimeError(f"Unsupported method: {args.method}")

    if mesh is None:
        print("[ERROR] Mesh reconstruction returned no mesh.", file=sys.stderr)
        return 4

    mesh.remove_duplicated_vertices()
    mesh.remove_duplicated_triangles()
    mesh.remove_degenerate_triangles()
    mesh.remove_non_manifold_edges()

    if len(mesh.triangles) > 0:
        mesh.compute_vertex_normals()
        mesh.compute_triangle_normals()

    print(f"[INFO] Saving mesh: {output_path}")
    ok = o3d.io.write_triangle_mesh(str(output_path), mesh, write_ascii=True)
    if not ok:
        print(f"[ERROR] Open3D failed to write mesh: {output_path}", file=sys.stderr)
        return 5

    elapsed = time.time() - start
    summary = {
        "Time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "Input": str(input_path),
        "Output": str(output_path),
        "Method": args.method,
        "Input points": input_points,
        "Normals estimated": normals_estimated,
        "Vertices": len(mesh.vertices),
        "Triangles": len(mesh.triangles),
        "Poisson depth": args.poisson_depth if args.method == "poisson" else "n/a",
        "Density quantile": args.density_quantile if args.method == "poisson" else "n/a",
        "Density threshold": f"{density_threshold:.6f}" if density_threshold is not None else "n/a",
        "Alpha": args.alpha if args.method == "alpha_shape" else "n/a",
        "Ball radius": args.ball_radius if args.method == "ball_pivoting" else "n/a",
        "Elapsed sec": f"{elapsed:.3f}",
    }

    print("\n========== Open3D Mesh Summary ==========")
    for key, value in summary.items():
        print(f"{key:24}: {value}")
    print("========================================\n")

    if len(mesh.vertices) == 0 or len(mesh.triangles) == 0:
        print("[WARN] Mesh was saved but has zero vertices or zero triangles.")
        print("[HINT] Check the cleaned point cloud first, then tune --voxel-size, --poisson-depth, --density-quantile, --alpha, or --ball-radius.")

    write_report(make_report_path(output_path, args.report), summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())

