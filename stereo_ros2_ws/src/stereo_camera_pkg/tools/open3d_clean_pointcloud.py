#!/usr/bin/env python3
"""Clean a point cloud offline with Open3D."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path


def expand_path(path: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(path))).resolve()


def str_to_bool(value: str | bool) -> bool:
    if isinstance(value, bool):
        return value
    value = value.strip().lower()
    if value in ("true", "1", "yes", "y", "on"):
        return True
    if value in ("false", "0", "no", "n", "off"):
        return False
    raise argparse.ArgumentTypeError(f"Invalid boolean value: {value}")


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
    return reports_dir / f"{output_path.stem}_clean_report_{timestamp}.md"


def write_report(report_path: Path | None, summary: dict) -> None:
    if report_path is None:
        return
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Stage 11 Open3D Clean Point Cloud Report", ""]
    for key, value in summary.items():
        lines.append(f"- {key}: `{value}`")
    lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[INFO] Report written: {report_path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Clean a PLY/PCD point cloud with Open3D.")
    parser.add_argument("--input", required=True, help="Input .ply or .pcd point cloud.")
    parser.add_argument("--output", required=True, help="Output cleaned .ply path.")
    parser.add_argument("--voxel-size", type=float, default=0.02, help="Voxel downsample size in meters. Use 0 to disable.")
    parser.add_argument("--remove-outliers", type=str_to_bool, default=True, help="Enable statistical outlier removal.")
    parser.add_argument("--nb-neighbors", type=int, default=20, help="Neighbors for statistical outlier removal.")
    parser.add_argument("--std-ratio", type=float, default=2.0, help="Std ratio for statistical outlier removal.")
    parser.add_argument("--estimate-normals", type=str_to_bool, default=True, help="Estimate normals before saving.")
    parser.add_argument("--normal-radius", type=float, default=0.1, help="Normal estimation search radius.")
    parser.add_argument("--normal-max-nn", type=int, default=30, help="Normal estimation max neighbors.")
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
    original_points = len(pcd.points)
    print(f"[INFO] Initial points: {original_points}")

    if original_points == 0:
        print("[ERROR] Input point cloud is empty or could not be parsed as a point cloud.", file=sys.stderr)
        return 3

    after_voxel = original_points
    if args.voxel_size > 0:
        print(f"[INFO] Voxel downsample: voxel_size={args.voxel_size}")
        pcd = pcd.voxel_down_sample(voxel_size=args.voxel_size)
        after_voxel = len(pcd.points)
        print(f"[INFO] After voxel downsample: {after_voxel}")

    after_outliers = len(pcd.points)
    if args.remove_outliers:
        if len(pcd.points) < max(3, args.nb_neighbors):
            print("[WARN] Not enough points for statistical outlier removal. Skipping.")
        else:
            print(f"[INFO] Statistical outlier removal: nb_neighbors={args.nb_neighbors}, std_ratio={args.std_ratio}")
            pcd, indices = pcd.remove_statistical_outlier(nb_neighbors=args.nb_neighbors, std_ratio=args.std_ratio)
            after_outliers = len(pcd.points)
            print(f"[INFO] After outlier removal: {after_outliers} (kept {len(indices)})")

    normals_estimated = False
    if args.estimate_normals:
        if len(pcd.points) < 3:
            print("[WARN] Not enough points to estimate normals. Skipping.")
        else:
            print(f"[INFO] Estimating normals: radius={args.normal_radius}, max_nn={args.normal_max_nn}")
            pcd.estimate_normals(
                search_param=o3d.geometry.KDTreeSearchParamHybrid(radius=args.normal_radius, max_nn=args.normal_max_nn)
            )
            pcd.normalize_normals()
            normals_estimated = True

    print(f"[INFO] Saving cleaned point cloud: {output_path}")
    ok = o3d.io.write_point_cloud(str(output_path), pcd, write_ascii=True)
    if not ok:
        print(f"[ERROR] Open3D failed to write: {output_path}", file=sys.stderr)
        return 4

    elapsed = time.time() - start
    summary = {
        "Time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "Input": str(input_path),
        "Output": str(output_path),
        "Original points": original_points,
        "After voxel": after_voxel,
        "After outlier removal": after_outliers,
        "Final points": len(pcd.points),
        "Voxel size": args.voxel_size,
        "Remove outliers": args.remove_outliers,
        "Normals estimated": normals_estimated,
        "Elapsed sec": f"{elapsed:.3f}",
    }

    print("\n========== Open3D Clean Summary ==========")
    for key, value in summary.items():
        print(f"{key:24}: {value}")
    print("=========================================\n")

    write_report(make_report_path(output_path, args.report), summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())

