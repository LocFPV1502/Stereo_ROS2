#!/usr/bin/env python3
"""
Save one ROS2 sensor_msgs/PointCloud2 message to a PLY file.

Default use case:
  /usr/bin/python3 tools/save_pointcloud2_to_ply.py \
    --topic /rtabmap/cloud_map \
    --output /home/$USER/Stereo_ROS2/exports/raw_clouds/rtabmap_cloud_raw.ply \
    --timeout 30 \
    --max-points 2000000 \
    --ascii
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import time
from pathlib import Path
from typing import Dict, Iterable, Optional, Tuple

import numpy as np

try:
    import rclpy
    from rclpy.node import Node
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import PointCloud2, PointField
except Exception as exc:  # pragma: no cover - runtime environment check
    print("[ERROR] Cannot import ROS2 Python modules.", file=sys.stderr)
    print("        Make sure you are using /usr/bin/python3 and sourced ROS2 Humble:", file=sys.stderr)
    print("        source /opt/ros/humble/setup.bash", file=sys.stderr)
    print(f"        Import error: {exc}", file=sys.stderr)
    sys.exit(1)


POINTFIELD_TO_DTYPE = {
    PointField.INT8: ("i1", 1),
    PointField.UINT8: ("u1", 1),
    PointField.INT16: ("i2", 2),
    PointField.UINT16: ("u2", 2),
    PointField.INT32: ("i4", 4),
    PointField.UINT32: ("u4", 4),
    PointField.FLOAT32: ("f4", 4),
    PointField.FLOAT64: ("f8", 8),
}


def expand_path(path: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(path))).resolve()


def bool_text(value: bool) -> str:
    return "yes" if value else "no"


def field_map(msg: PointCloud2) -> Dict[str, PointField]:
    return {field.name: field for field in msg.fields}


def build_structured_dtype(msg: PointCloud2, names: Iterable[str]) -> np.dtype:
    """Build a NumPy dtype with PointCloud2 field offsets and point_step itemsize."""
    endian = ">" if msg.is_bigendian else "<"
    fields_by_name = field_map(msg)
    dtype_names = []
    dtype_formats = []
    dtype_offsets = []

    for name in names:
        field = fields_by_name.get(name)
        if field is None:
            continue
        if field.datatype not in POINTFIELD_TO_DTYPE:
            raise ValueError(f"Unsupported datatype for field '{name}': {field.datatype}")
        fmt, _ = POINTFIELD_TO_DTYPE[field.datatype]
        base_dtype = np.dtype(endian + fmt)
        if field.count and field.count > 1:
            dtype_format = (base_dtype, (field.count,))
        else:
            dtype_format = base_dtype
        dtype_names.append(name)
        dtype_formats.append(dtype_format)
        dtype_offsets.append(field.offset)

    if not dtype_names:
        raise ValueError("No requested fields are present in the PointCloud2 message.")

    return np.dtype(
        {
            "names": dtype_names,
            "formats": dtype_formats,
            "offsets": dtype_offsets,
            "itemsize": msg.point_step,
        }
    )


def extract_rgb_uint32(values: np.ndarray) -> np.ndarray:
    """Convert a PCL-style rgb/rgba field to uint32 packed RGB."""
    values = np.asarray(values)
    if values.dtype.kind == "f" and values.dtype.itemsize == 4:
        # PCL often stores packed RGB as FLOAT32. Preserve raw bits.
        vals = values.astype(np.float32, copy=False)
        return vals.view(np.uint32)
    if values.dtype.itemsize == 4:
        return values.astype(np.uint32, copy=False)
    return values.astype(np.uint32)


def pointcloud2_to_numpy(msg: PointCloud2, max_points: int) -> Tuple[np.ndarray, Optional[np.ndarray], int, int, int]:
    names = ["x", "y", "z"]
    fields = field_map(msg)
    rgb_name = None
    if "rgb" in fields:
        rgb_name = "rgb"
        names.append("rgb")
    elif "rgba" in fields:
        rgb_name = "rgba"
        names.append("rgba")

    missing = [name for name in ("x", "y", "z") if name not in fields]
    if missing:
        raise ValueError(f"PointCloud2 is missing required fields: {missing}")

    total_points = int(msg.width) * int(msg.height)
    if total_points <= 0 or len(msg.data) == 0:
        return np.empty((0, 3), dtype=np.float32), None, total_points, 0, 1

    dtype = build_structured_dtype(msg, names)
    arr = np.frombuffer(msg.data, dtype=dtype, count=total_points)

    x = np.asarray(arr["x"], dtype=np.float32)
    y = np.asarray(arr["y"], dtype=np.float32)
    z = np.asarray(arr["z"], dtype=np.float32)
    valid = np.isfinite(x) & np.isfinite(y) & np.isfinite(z)

    valid_count = int(np.count_nonzero(valid))
    if valid_count == 0:
        return np.empty((0, 3), dtype=np.float32), None, total_points, valid_count, 1

    xyz = np.column_stack((x[valid], y[valid], z[valid])).astype(np.float32, copy=False)

    rgb = None
    if rgb_name is not None:
        packed = extract_rgb_uint32(arr[rgb_name][valid])
        r = ((packed >> 16) & 0xFF).astype(np.uint8)
        g = ((packed >> 8) & 0xFF).astype(np.uint8)
        b = (packed & 0xFF).astype(np.uint8)
        rgb = np.column_stack((r, g, b)).astype(np.uint8, copy=False)

    stride = 1
    if max_points > 0 and xyz.shape[0] > max_points:
        stride = int(math.ceil(xyz.shape[0] / float(max_points)))
        xyz = xyz[::stride]
        if rgb is not None:
            rgb = rgb[::stride]
        if xyz.shape[0] > max_points:
            xyz = xyz[:max_points]
            if rgb is not None:
                rgb = rgb[:max_points]

    return xyz, rgb, total_points, valid_count, stride


def write_ply(path: Path, xyz: np.ndarray, rgb: Optional[np.ndarray], ascii_format: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    has_color = rgb is not None and len(rgb) == len(xyz)
    n = int(len(xyz))

    if ascii_format:
        with path.open("w", encoding="utf-8") as f:
            f.write("ply\n")
            f.write("format ascii 1.0\n")
            f.write("comment generated by save_pointcloud2_to_ply.py\n")
            f.write(f"element vertex {n}\n")
            f.write("property float x\n")
            f.write("property float y\n")
            f.write("property float z\n")
            if has_color:
                f.write("property uchar red\n")
                f.write("property uchar green\n")
                f.write("property uchar blue\n")
            f.write("end_header\n")
            if has_color:
                for (x, y, z), (r, g, b) in zip(xyz, rgb):
                    f.write(f"{x:.7f} {y:.7f} {z:.7f} {int(r)} {int(g)} {int(b)}\n")
            else:
                for x, y, z in xyz:
                    f.write(f"{x:.7f} {y:.7f} {z:.7f}\n")
        return

    with path.open("wb") as f:
        header_lines = [
            "ply",
            "format binary_little_endian 1.0",
            "comment generated by save_pointcloud2_to_ply.py",
            f"element vertex {n}",
            "property float x",
            "property float y",
            "property float z",
        ]
        if has_color:
            header_lines += ["property uchar red", "property uchar green", "property uchar blue"]
        header_lines.append("end_header")
        f.write(("\n".join(header_lines) + "\n").encode("ascii"))

        if has_color:
            out = np.empty(n, dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("red", "u1"), ("green", "u1"), ("blue", "u1")])
            out["x"] = xyz[:, 0]
            out["y"] = xyz[:, 1]
            out["z"] = xyz[:, 2]
            out["red"] = rgb[:, 0]
            out["green"] = rgb[:, 1]
            out["blue"] = rgb[:, 2]
        else:
            out = np.empty(n, dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4")])
            out["x"] = xyz[:, 0]
            out["y"] = xyz[:, 1]
            out["z"] = xyz[:, 2]
        f.write(out.tobytes())


def make_report_path(output_path: Path, explicit_report: str) -> Optional[Path]:
    if explicit_report.lower() in ("none", "false", "no", "0"):
        return None
    if explicit_report.lower() != "auto":
        return expand_path(explicit_report)
    reports_dir = Path.home() / "Stereo_ROS2" / "reports"
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    return reports_dir / f"{output_path.stem}_export_report_{timestamp}.md"


def write_report(report_path: Optional[Path], args: argparse.Namespace, msg: PointCloud2, total_points: int, valid_points: int, saved_points: int, stride: int, has_color: bool, elapsed_sec: float) -> None:
    if report_path is None:
        return
    report_path.parent.mkdir(parents=True, exist_ok=True)
    stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
    text = f"""# Stage 11 Export PointCloud2 Report

- Time: {time.strftime('%Y-%m-%d %H:%M:%S')}
- Topic: `{args.topic}`
- Frame ID: `{msg.header.frame_id}`
- ROS timestamp: `{stamp:.9f}`
- Input points: `{total_points}`
- Valid finite XYZ points: `{valid_points}`
- Saved points: `{saved_points}`
- Downsample stride: `{stride}`
- Has RGB/RGBA color: `{bool_text(has_color)}`
- Output: `{expand_path(args.output)}`
- ASCII PLY: `{bool_text(args.ascii)}`
- Elapsed save time: `{elapsed_sec:.3f} s`
"""
    report_path.write_text(text, encoding="utf-8")
    print(f"[INFO] Report written: {report_path}")


class PointCloudSaver(Node):
    def __init__(self, args: argparse.Namespace) -> None:
        super().__init__("save_pointcloud2_to_ply")
        self.args = args
        self.done = False
        self.error: Optional[str] = None
        self.received = False
        self.subscription = self.create_subscription(
            PointCloud2,
            args.topic,
            self.callback,
            qos_profile_sensor_data,
        )
        self.get_logger().info(f"Waiting for PointCloud2 topic: {args.topic}")

    def callback(self, msg: PointCloud2) -> None:
        if self.done:
            return
        self.received = True
        start = time.time()
        output_path = expand_path(self.args.output)
        try:
            xyz, rgb, total_points, valid_points, stride = pointcloud2_to_numpy(msg, int(self.args.max_points))
            if len(xyz) == 0:
                self.error = "Received PointCloud2 message, but it has no valid finite XYZ points."
                self.done = True
                return

            write_ply(output_path, xyz, rgb, bool(self.args.ascii))
            elapsed = time.time() - start
            stamp_float = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
            has_color = rgb is not None

            print("\n========== PointCloud2 Export Summary ==========")
            print(f"topic                : {self.args.topic}")
            print(f"frame_id             : {msg.header.frame_id}")
            print(f"timestamp            : {stamp_float:.9f}")
            print(f"input points         : {total_points}")
            print(f"valid finite points  : {valid_points}")
            print(f"saved points         : {len(xyz)}")
            print(f"downsample stride    : {stride}")
            print(f"color exported       : {has_color}")
            print(f"output path          : {output_path}")
            print(f"format               : {'ascii' if self.args.ascii else 'binary_little_endian'}")
            print(f"elapsed              : {elapsed:.3f} s")
            print("===============================================\n")

            report_path = make_report_path(output_path, self.args.report)
            write_report(report_path, self.args, msg, total_points, valid_points, len(xyz), stride, has_color, elapsed)
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.done = True


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Save a ROS2 PointCloud2 message to PLY.")
    parser.add_argument("--topic", default="/rtabmap/cloud_map", help="PointCloud2 topic to subscribe.")
    parser.add_argument("--output", default="/home/$USER/Stereo_ROS2/exports/raw_clouds/rtabmap_cloud_raw.ply", help="Output .ply path.")
    parser.add_argument("--timeout", type=float, default=30.0, help="Seconds to wait for one message. Use <=0 to wait forever.")
    parser.add_argument("--max-points", type=int, default=2_000_000, help="Maximum points to write. Use <=0 for no limit.")
    parser.add_argument("--ascii", action="store_true", help="Write ASCII PLY instead of binary little endian PLY.")
    parser.add_argument("--report", default="auto", help="Markdown report path, 'auto', or 'none'. Default: auto.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_path = expand_path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    rclpy.init()
    node = PointCloudSaver(args)
    deadline = None if args.timeout <= 0 else time.time() + args.timeout

    try:
        while rclpy.ok() and not node.done:
            rclpy.spin_once(node, timeout_sec=0.1)
            if deadline is not None and time.time() > deadline:
                node.error = f"Timeout after {args.timeout:.1f}s. No PointCloud2 message received on topic '{args.topic}'."
                node.done = True
                break
    except KeyboardInterrupt:
        node.error = "Interrupted by user."
    finally:
        error = node.error
        node.destroy_node()
        rclpy.shutdown()

    if error:
        print(f"[ERROR] {error}", file=sys.stderr)
        print("[HINT] Check the topic exists and is publishing:", file=sys.stderr)
        print("       ros2 topic list | grep -E 'cloud|points|rtabmap'", file=sys.stderr)
        print(f"       ros2 topic hz {args.topic}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

