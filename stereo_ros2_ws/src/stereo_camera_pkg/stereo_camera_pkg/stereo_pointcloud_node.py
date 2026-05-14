#!/usr/bin/env python3

import os
import sys
import time
import struct
from typing import Optional, Tuple

import cv2
import yaml
import numpy as np

import rclpy
from rclpy.node import Node

from cv_bridge import CvBridge
from sensor_msgs.msg import Image, PointCloud2, PointField

import message_filters


class StereoPointCloudNode(Node):
    def __init__(self):
        super().__init__("stereo_pointcloud_node")

        # Parameters
        self.declare_parameter("calibration_file", "config/stereo_calibration.yaml")
        self.declare_parameter("depth_topic", "/stereo/depth")
        self.declare_parameter("left_image_topic", "/stereo/left/image_rect")
        self.declare_parameter("points_topic", "/stereo/points")

        self.declare_parameter("sync_queue_size", 10)
        self.declare_parameter("sync_slop", 0.03)

        self.declare_parameter("min_depth", 0.3)
        self.declare_parameter("max_depth", 5.0)
        self.declare_parameter("stride", 2)
        self.declare_parameter("use_color", True)
        self.declare_parameter("max_points", 200000)

        self.calibration_file = self.get_parameter("calibration_file").value
        self.depth_topic = self.get_parameter("depth_topic").value
        self.left_image_topic = self.get_parameter("left_image_topic").value
        self.points_topic = self.get_parameter("points_topic").value

        self.sync_queue_size = int(self.get_parameter("sync_queue_size").value)
        self.sync_slop = float(self.get_parameter("sync_slop").value)

        self.min_depth = float(self.get_parameter("min_depth").value)
        self.max_depth = float(self.get_parameter("max_depth").value)
        self.stride = int(self.get_parameter("stride").value)
        self.use_color = bool(self.get_parameter("use_color").value)
        self.max_points = int(self.get_parameter("max_points").value)

        if self.stride < 1:
            self.get_logger().warn("stride < 1 is invalid. Forcing stride=1.")
            self.stride = 1

        if self.max_points < 0:
            self.get_logger().warn("max_points < 0 is invalid. Forcing max_points=0.")
            self.max_points = 0

        self.bridge = CvBridge()

        self.image_width: Optional[int] = None
        self.image_height: Optional[int] = None

        self.fx: Optional[float] = None
        self.fy: Optional[float] = None
        self.cx: Optional[float] = None
        self.cy: Optional[float] = None
        self.q_matrix: Optional[np.ndarray] = None

        self.last_size_warn_time = 0.0
        self.last_empty_warn_time = 0.0
        self.last_log_time = time.time()
        self.frame_count = 0
        self.total_points = 0

        self.get_logger().info("stereo_pointcloud_node started")
        self.get_logger().info(f"Calibration file parameter: {self.calibration_file}")

        resolved_calib = self._resolve_calibration_path(self.calibration_file)
        self.get_logger().info(f"Using calibration file: {resolved_calib}")

        self._load_calibration(resolved_calib)

        self.points_pub = self.create_publisher(PointCloud2, self.points_topic, 10)

        self.depth_sub = message_filters.Subscriber(self, Image, self.depth_topic)
        self.left_sub = message_filters.Subscriber(self, Image, self.left_image_topic)

        self.sync = message_filters.ApproximateTimeSynchronizer(
            [self.depth_sub, self.left_sub],
            queue_size=self.sync_queue_size,
            slop=self.sync_slop,
        )
        self.sync.registerCallback(self.synced_callback)

        self.get_logger().info(f"Loaded calibration successfully")
        self.get_logger().info(
            f"Camera intrinsics from P1: fx={self.fx:.6f}, fy={self.fy:.6f}, "
            f"cx={self.cx:.6f}, cy={self.cy:.6f}"
        )
        self.get_logger().info(
            f"Calibration image size: width={self.image_width}, height={self.image_height}"
        )
        self.get_logger().info(f"Depth range: [{self.min_depth:.3f}, {self.max_depth:.3f}] m")
        self.get_logger().info(f"stride: {self.stride}")
        self.get_logger().info(f"use_color: {self.use_color}")
        self.get_logger().info(f"max_points: {self.max_points}")
        self.get_logger().info(
            f"Subscribed topics: depth={self.depth_topic}, left_image={self.left_image_topic}"
        )
        self.get_logger().info(f"Publishing PointCloud2 topic: {self.points_topic}")

    def _resolve_calibration_path(self, path: str) -> str:
        if os.path.isabs(path):
            return path

        candidates = [
            os.path.abspath(path),
            os.path.abspath(os.path.join(os.getcwd(), path)),
        ]

        try:
            from ament_index_python.packages import get_package_share_directory

            share_dir = get_package_share_directory("stereo_camera_pkg")
            candidates.append(os.path.join(share_dir, path))
            candidates.append(os.path.join(share_dir, os.path.basename(path)))
            candidates.append(os.path.join(share_dir, "config", os.path.basename(path)))
        except Exception:
            pass

        for candidate in candidates:
            if os.path.exists(candidate):
                return candidate

        return path

    def _matrix_from_yaml(self, data, key: str, rows: int, cols: int) -> Optional[np.ndarray]:
        if key not in data:
            return None

        value = data[key]

        # Supports:
        # P1: [ ... ]
        # P1:
        #   data: [ ... ]
        #   rows: 3
        #   cols: 4
        if isinstance(value, dict):
            if "data" not in value:
                raise ValueError(f"YAML key '{key}' is a dict but has no 'data' field")
            value = value["data"]

        arr = np.array(value, dtype=np.float64)

        if arr.size != rows * cols:
            raise ValueError(
                f"YAML key '{key}' has {arr.size} values, expected {rows * cols}"
            )

        return arr.reshape(rows, cols)

    def _load_calibration(self, calibration_file: str) -> None:
        if not os.path.exists(calibration_file):
            self.get_logger().error(f"Calibration file does not exist: {calibration_file}")
            raise FileNotFoundError(calibration_file)

        with open(calibration_file, "r") as f:
            data = yaml.safe_load(f)

        if data is None:
            raise ValueError(f"Calibration YAML is empty: {calibration_file}")

        if "image_width" not in data or "image_height" not in data:
            self.get_logger().warn(
                "YAML does not contain image_width/image_height. "
                "Size checking will be limited."
            )
        else:
            self.image_width = int(data["image_width"])
            self.image_height = int(data["image_height"])

        p1 = self._matrix_from_yaml(data, "P1", 3, 4)
        if p1 is None:
            self.get_logger().error("Calibration YAML is missing required key: P1")
            raise KeyError("Missing P1 in calibration YAML")

        q = self._matrix_from_yaml(data, "Q", 4, 4)
        if q is None:
            self.get_logger().warn("Calibration YAML is missing Q. Continuing because P1 is enough for XYZ from depth.")
        else:
            self.q_matrix = q

        self.fx = float(p1[0, 0])
        self.fy = float(p1[1, 1])
        self.cx = float(p1[0, 2])
        self.cy = float(p1[1, 2])

        if self.fx == 0.0 or self.fy == 0.0:
            raise ValueError(f"Invalid P1 intrinsics: fx={self.fx}, fy={self.fy}")

    def _warn_throttled(self, msg: str, attr_name: str, period_sec: float = 3.0) -> None:
        now = time.time()
        last = getattr(self, attr_name, 0.0)
        if now - last >= period_sec:
            self.get_logger().warn(msg)
            setattr(self, attr_name, now)

    def _convert_left_image(self, image_msg: Image) -> Optional[np.ndarray]:
        try:
            img = self.bridge.imgmsg_to_cv2(image_msg, desired_encoding="bgr8")
            return img
        except Exception as e_bgr:
            try:
                img = self.bridge.imgmsg_to_cv2(image_msg, desired_encoding="passthrough")
            except Exception as e_pass:
                self.get_logger().error(
                    f"Failed to convert left image. bgr8 error={e_bgr}; passthrough error={e_pass}"
                )
                return None

            if img is None:
                return None

            if len(img.shape) == 2:
                return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)

            if len(img.shape) == 3 and img.shape[2] == 4:
                return img[:, :, :3].copy()

            if len(img.shape) == 3 and img.shape[2] == 3:
                return img

            self.get_logger().error(f"Unsupported left image shape: {img.shape}")
            return None

    def synced_callback(self, depth_msg: Image, left_msg: Image) -> None:
        try:
            depth = self.bridge.imgmsg_to_cv2(depth_msg, desired_encoding="32FC1")
        except Exception as e:
            self.get_logger().error(f"Failed to convert depth image as 32FC1: {e}")
            return

        if depth is None:
            return

        depth = np.asarray(depth, dtype=np.float32)

        if len(depth.shape) != 2:
            self.get_logger().warn(f"Depth image is not single-channel. Shape={depth.shape}")
            return

        h, w = depth.shape

        if self.image_width is not None and self.image_height is not None:
            if w != self.image_width or h != self.image_height:
                self._warn_throttled(
                    f"Depth size {w}x{h} does not match calibration size "
                    f"{self.image_width}x{self.image_height}",
                    "last_size_warn_time",
                )

        color = None
        if self.use_color:
            color = self._convert_left_image(left_msg)
            if color is None:
                return

            if color.shape[0] != h or color.shape[1] != w:
                self._warn_throttled(
                    f"Left image size {color.shape[1]}x{color.shape[0]} does not match "
                    f"depth size {w}x{h}. Dropping frame to avoid wrong colors.",
                    "last_size_warn_time",
                )
                return

        cloud_msg = self._create_cloud(depth_msg.header, depth, color)
        self.points_pub.publish(cloud_msg)

        self.frame_count += 1
        self.total_points += int(cloud_msg.width * cloud_msg.height)

        now = time.time()
        if now - self.last_log_time >= 5.0:
            avg_points = self.total_points / max(self.frame_count, 1)
            fps = self.frame_count / max(now - self.last_log_time, 1e-6)
            self.get_logger().info(
                f"Published /stereo/points: avg_points={avg_points:.1f}, "
                f"recent_callback_rate={fps:.2f} Hz"
            )
            self.last_log_time = now
            self.frame_count = 0
            self.total_points = 0

    def _create_cloud(self, header, depth: np.ndarray, color_bgr: Optional[np.ndarray]) -> PointCloud2:
        h, w = depth.shape
        stride = self.stride

        sampled_depth = depth[0:h:stride, 0:w:stride]

        sampled_h, sampled_w = sampled_depth.shape
        vv, uu = np.indices((sampled_h, sampled_w), dtype=np.float32)
        uu = uu * float(stride)
        vv = vv * float(stride)

        valid = (
            np.isfinite(sampled_depth)
            & (sampled_depth > 0.0)
            & (sampled_depth >= self.min_depth)
            & (sampled_depth <= self.max_depth)
        )

        if not np.any(valid):
            self._warn_throttled(
                "No valid depth points. Publishing empty PointCloud2.",
                "last_empty_warn_time",
            )
            return self._empty_cloud(header, use_color=self.use_color)

        z = sampled_depth[valid].astype(np.float32)
        u = uu[valid].astype(np.float32)
        v = vv[valid].astype(np.float32)

        x = ((u - float(self.cx)) * z / float(self.fx)).astype(np.float32)
        y = ((v - float(self.cy)) * z / float(self.fy)).astype(np.float32)

        finite_xyz = np.isfinite(x) & np.isfinite(y) & np.isfinite(z)

        x = x[finite_xyz]
        y = y[finite_xyz]
        z = z[finite_xyz]

        if x.size == 0:
            self._warn_throttled(
                "All XYZ values are invalid after filtering. Publishing empty PointCloud2.",
                "last_empty_warn_time",
            )
            return self._empty_cloud(header, use_color=self.use_color)

        rgb_uint = None
        if self.use_color and color_bgr is not None:
            sampled_color = color_bgr[0:h:stride, 0:w:stride, :3]
            colors = sampled_color[valid][finite_xyz]

            b = colors[:, 0].astype(np.uint32)
            g = colors[:, 1].astype(np.uint32)
            r = colors[:, 2].astype(np.uint32)

            rgb_uint = ((r << 16) | (g << 8) | b).astype(np.uint32)

        n = x.size

        if self.max_points > 0 and n > self.max_points:
            indices = np.linspace(0, n - 1, self.max_points, dtype=np.int64)
            x = x[indices]
            y = y[indices]
            z = z[indices]
            if rgb_uint is not None:
                rgb_uint = rgb_uint[indices]
            n = self.max_points

        if self.use_color and rgb_uint is not None:
            cloud_arr = np.empty(
                n,
                dtype=[
                    ("x", np.float32),
                    ("y", np.float32),
                    ("z", np.float32),
                    ("rgb", np.uint32),
                ],
            )
            cloud_arr["x"] = x
            cloud_arr["y"] = y
            cloud_arr["z"] = z
            cloud_arr["rgb"] = rgb_uint

            fields = [
                PointField(name="x", offset=0, datatype=PointField.FLOAT32, count=1),
                PointField(name="y", offset=4, datatype=PointField.FLOAT32, count=1),
                PointField(name="z", offset=8, datatype=PointField.FLOAT32, count=1),
                PointField(name="rgb", offset=12, datatype=PointField.UINT32, count=1),
            ]
            point_step = 16
        else:
            cloud_arr = np.empty(
                n,
                dtype=[
                    ("x", np.float32),
                    ("y", np.float32),
                    ("z", np.float32),
                ],
            )
            cloud_arr["x"] = x
            cloud_arr["y"] = y
            cloud_arr["z"] = z

            fields = [
                PointField(name="x", offset=0, datatype=PointField.FLOAT32, count=1),
                PointField(name="y", offset=4, datatype=PointField.FLOAT32, count=1),
                PointField(name="z", offset=8, datatype=PointField.FLOAT32, count=1),
            ]
            point_step = 12

        cloud_msg = PointCloud2()
        cloud_msg.header = header
        cloud_msg.height = 1
        cloud_msg.width = int(n)
        cloud_msg.fields = fields
        cloud_msg.is_bigendian = False
        cloud_msg.point_step = point_step
        cloud_msg.row_step = point_step * int(n)
        cloud_msg.data = cloud_arr.tobytes()
        cloud_msg.is_dense = False

        return cloud_msg

    def _empty_cloud(self, header, use_color: bool) -> PointCloud2:
        cloud_msg = PointCloud2()
        cloud_msg.header = header
        cloud_msg.height = 1
        cloud_msg.width = 0
        cloud_msg.is_bigendian = False
        cloud_msg.is_dense = False

        if use_color:
            cloud_msg.fields = [
                PointField(name="x", offset=0, datatype=PointField.FLOAT32, count=1),
                PointField(name="y", offset=4, datatype=PointField.FLOAT32, count=1),
                PointField(name="z", offset=8, datatype=PointField.FLOAT32, count=1),
                PointField(name="rgb", offset=12, datatype=PointField.UINT32, count=1),
            ]
            cloud_msg.point_step = 16
        else:
            cloud_msg.fields = [
                PointField(name="x", offset=0, datatype=PointField.FLOAT32, count=1),
                PointField(name="y", offset=4, datatype=PointField.FLOAT32, count=1),
                PointField(name="z", offset=8, datatype=PointField.FLOAT32, count=1),
            ]
            cloud_msg.point_step = 12

        cloud_msg.row_step = 0
        cloud_msg.data = b""

        return cloud_msg


def main(args=None):
    rclpy.init(args=args)

    node = None
    try:
        node = StereoPointCloudNode()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f"[stereo_pointcloud_node] Fatal error: {e}", file=sys.stderr)
        raise
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
