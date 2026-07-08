#!/usr/bin/env python3

import os
import math
from typing import Any, List, Optional

import cv2
import yaml

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile

from cv_bridge import CvBridge
from sensor_msgs.msg import Image, CameraInfo

try:
    from ament_index_python.packages import get_package_share_directory, PackageNotFoundError
except ImportError:
    get_package_share_directory = None
    PackageNotFoundError = Exception


def _matrix_data(value: Any) -> List[float]:
    if value is None:
        return []
    if isinstance(value, dict):
        return list(value.get("data", []))
    if isinstance(value, list):
        # Flatten nested lists (handles both [1,2,3] and [[1,2,3]] formats)
        flattened = []
        for item in value:
            if isinstance(item, list):
                flattened.extend(item)
            else:
                flattened.append(item)
        return flattened
    return []
    if isinstance(value, dict):
        return list(value.get("data", []))
    if isinstance(value, list):
        return list(value)
    return []


def _first_matrix(data: dict, keys: List[str]) -> List[float]:
    for key in keys:
        value = data.get(key)
        arr = _matrix_data(value)
        if arr:
            return arr
    return []


def _read_yaml_no_opencv_tag(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    text = text.replace("%YAML:1.0", "")
    text = text.replace("%YAML 1.0", "")
    text = text.replace("!!opencv-matrix", "")

    data = yaml.safe_load(text)
    if data is None:
        return {}
    return data


class StereoCaptureNode(Node):
    def __init__(self) -> None:
        super().__init__("stereo_capture_node")

        self.declare_parameter("left_camera_index", 0)
        self.declare_parameter("right_camera_index", 2)
        self.declare_parameter("width", 640)
        self.declare_parameter("height", 480)
        self.declare_parameter("fps", 30.0)
        self.declare_parameter("frame_id_left", "left_camera_optical_frame")
        self.declare_parameter("frame_id_right", "right_camera_optical_frame")
        self.declare_parameter("calibration_file", "")
        self.declare_parameter("use_grab_retrieve", True)
        self.declare_parameter("pixel_format", "GREY")

        self.left_camera_index = int(self.get_parameter("left_camera_index").value)
        self.right_camera_index = int(self.get_parameter("right_camera_index").value)
        self.width = int(self.get_parameter("width").value)
        self.height = int(self.get_parameter("height").value)
        self.fps = float(self.get_parameter("fps").value)
        self.frame_id_left = str(self.get_parameter("frame_id_left").value)
        self.frame_id_right = str(self.get_parameter("frame_id_right").value)
        self.calibration_file = str(self.get_parameter("calibration_file").value)
        self.use_grab_retrieve = bool(self.get_parameter("use_grab_retrieve").value)
        self.pixel_format = str(self.get_parameter("pixel_format").value)

        qos = QoSProfile(depth=10)

        self.left_image_pub = self.create_publisher(Image, "/stereo/left/image_raw", qos)
        self.right_image_pub = self.create_publisher(Image, "/stereo/right/image_raw", qos)
        self.left_info_pub = self.create_publisher(CameraInfo, "/stereo/left/camera_info", qos)
        self.right_info_pub = self.create_publisher(CameraInfo, "/stereo/right/camera_info", qos)

        self.bridge = CvBridge()

        self.left_cap = cv2.VideoCapture(self.left_camera_index, cv2.CAP_V4L2)
        self.right_cap = cv2.VideoCapture(self.right_camera_index, cv2.CAP_V4L2)

        if not self.left_cap.isOpened():
            self.get_logger().error(f"Cannot open left camera index={self.left_camera_index}")
            raise RuntimeError("Cannot open left camera")

        if not self.right_cap.isOpened():
            self.get_logger().error(f"Cannot open right camera index={self.right_camera_index}")
            raise RuntimeError("Cannot open right camera")

        self._configure_camera(self.left_cap, "left")
        self._configure_camera(self.right_cap, "right")

        self.left_camera_info = self._make_default_camera_info(self.frame_id_left)
        self.right_camera_info = self._make_default_camera_info(self.frame_id_right)
        self._load_calibration_if_available()

        period = 1.0 / max(self.fps, 1.0)
        self.timer = self.create_timer(period, self.timer_callback)

        self.failed_frame_count = 0

        self.get_logger().info("Stereo capture node started.")
        self.get_logger().info(
            f"Left camera index={self.left_camera_index}, right camera index={self.right_camera_index}"
        )
        self.get_logger().info(f"Requested capture size={self.width}x{self.height}, fps={self.fps}")
        self.get_logger().info(
            f"Frame IDs: left='{self.frame_id_left}', right='{self.frame_id_right}'"
        )
        self.get_logger().info(
            f"use_grab_retrieve={self.use_grab_retrieve} "
            f"({'grab/retrieve sync mode' if self.use_grab_retrieve else 'cap.read() mode'})"
        )

    def _configure_camera(self, cap: cv2.VideoCapture, name: str) -> None:
        fourcc = cv2.VideoWriter_fourcc(*self.pixel_format)
        cap.set(cv2.CAP_PROP_FOURCC, fourcc)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, float(self.width))
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, float(self.height))
        cap.set(cv2.CAP_PROP_FPS, float(self.fps))

        actual_width = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
        actual_height = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        actual_fps = cap.get(cv2.CAP_PROP_FPS)

        self.get_logger().info(
            f"{name} camera configured: "
            f"actual_width={actual_width:.0f}, actual_height={actual_height:.0f}, "
            f"actual_fps={actual_fps:.2f}, pixel_format={self.pixel_format}"
        )

    def _make_default_camera_info(self, frame_id: str) -> CameraInfo:
        msg = CameraInfo()
        msg.width = self.width
        msg.height = self.height
        msg.header.frame_id = frame_id
        msg.distortion_model = "plumb_bob"

        fx = float(self.width)
        fy = float(self.width)
        cx = float(self.width) / 2.0
        cy = float(self.height) / 2.0

        msg.k = [fx, 0.0, cx, 0.0, fy, cy, 0.0, 0.0, 1.0]
        msg.d = [0.0, 0.0, 0.0, 0.0, 0.0]
        msg.r = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
        msg.p = [fx, 0.0, cx, 0.0, 0.0, fy, cy, 0.0, 0.0, 0.0, 1.0, 0.0]
        return msg

    def _fill_camera_info(
        self,
        frame_id: str,
        width: int,
        height: int,
        k: List[float],
        d: List[float],
        r: List[float],
        p: List[float],
    ) -> CameraInfo:
        fallback = self._make_default_camera_info(frame_id)

        msg = CameraInfo()
        msg.header.frame_id = frame_id
        msg.width = width
        msg.height = height
        msg.distortion_model = "plumb_bob"
        msg.k = [float(x) for x in k] if len(k) == 9 else fallback.k
        msg.d = [float(x) for x in d] if len(d) > 0 else fallback.d
        msg.r = [float(x) for x in r] if len(r) == 9 else fallback.r
        msg.p = [float(x) for x in p] if len(p) == 12 else fallback.p
        return msg

    def _baseline_from_yaml(self, data: dict, right_p: List[float]) -> float:
        baseline = data.get("baseline", None)

        if baseline is not None:
            try:
                baseline = abs(float(baseline))
                if baseline > 0.0 and math.isfinite(baseline):
                    return baseline
            except Exception:
                pass

        t_vec = _first_matrix(data, ["T", "translation", "stereo_translation"])
        if len(t_vec) >= 1:
            try:
                baseline = abs(float(t_vec[0]))
                if baseline > 0.0 and math.isfinite(baseline):
                    return baseline
            except Exception:
                pass

        if len(right_p) == 12:
            fx = float(right_p[0])
            tx = float(right_p[3])
            if abs(fx) > 1e-9 and abs(tx) > 1e-9:
                baseline = abs(tx / fx)
                if baseline > 0.0 and math.isfinite(baseline):
                    return baseline

        return 0.121628

    def _resolve_calibration_file(self, path: str) -> str:
        path = os.path.expanduser(os.path.expandvars(str(path)))
        candidates = []
        if os.path.isabs(path):
            candidates.append(path)
        else:
            candidates.append(os.path.abspath(path))
            if get_package_share_directory:
                try:
                    package_share = get_package_share_directory("stereo_camera_pkg")
                    candidates.append(os.path.join(package_share, path))
                except PackageNotFoundError:
                    pass
        for candidate in candidates:
            if os.path.exists(candidate):
                return candidate
        return candidates[0]

    def _load_calibration_if_available(self) -> None:
        if not self.calibration_file:
            self.get_logger().warn("No calibration_file parameter provided. Using default CameraInfo.")
            return

        calib_path = self._resolve_calibration_file(self.calibration_file)

        if not os.path.exists(calib_path):
            self.get_logger().warn(
                f"Calibration file not found: {calib_path}. Using default CameraInfo."
            )
            return

        try:
            data = _read_yaml_no_opencv_tag(calib_path)

            calib_width = int(data.get("image_width", self.width))
            calib_height = int(data.get("image_height", self.height))

            left_k = _first_matrix(data, ["left_camera_matrix", "camera_matrix_left", "K1", "left_K"])
            right_k = _first_matrix(data, ["right_camera_matrix", "camera_matrix_right", "K2", "right_K"])

            left_d = _first_matrix(data, ["left_distortion", "distortion_left", "D1", "left_D"])
            right_d = _first_matrix(data, ["right_distortion", "distortion_right", "D2", "right_D"])

            left_r = _first_matrix(data, ["R1", "left_rectification_matrix", "left_R"])
            right_r = _first_matrix(data, ["R2", "right_rectification_matrix", "right_R"])

            left_p = _first_matrix(data, ["P1", "left_projection_matrix", "projection_matrix_left", "left_P"])
            right_p = _first_matrix(data, ["P2", "right_projection_matrix", "projection_matrix_right", "right_P"])

            if len(left_p) != 12 and len(left_k) == 9:
                left_p = [
                    float(left_k[0]), 0.0, float(left_k[2]), 0.0,
                    0.0, float(left_k[4]), float(left_k[5]), 0.0,
                    0.0, 0.0, 1.0, 0.0,
                ]

            if len(right_p) != 12 and len(right_k) == 9:
                right_p = [
                    float(right_k[0]), 0.0, float(right_k[2]), 0.0,
                    0.0, float(right_k[4]), float(right_k[5]), 0.0,
                    0.0, 0.0, 1.0, 0.0,
                ]

            baseline = self._baseline_from_yaml(data, right_p)

            if len(right_p) == 12:
                fx = float(right_p[0])
                current_tx = float(right_p[3])

                if abs(current_tx) < 1e-9:
                    right_p[3] = -fx * baseline
                    self.get_logger().warn(
                        "Right CameraInfo P[0,3] was zero. "
                        f"Fixed it using baseline={baseline:.6f} m: P[0,3]={right_p[3]:.6f}"
                    )
                elif current_tx > 0.0:
                    right_p[3] = -abs(current_tx)
                    self.get_logger().warn(
                        f"Right CameraInfo P[0,3] was positive. Fixed sign: P[0,3]={right_p[3]:.6f}"
                    )

            self.left_camera_info = self._fill_camera_info(
                self.frame_id_left,
                calib_width,
                calib_height,
                left_k,
                left_d,
                left_r,
                left_p,
            )
            self.right_camera_info = self._fill_camera_info(
                self.frame_id_right,
                calib_width,
                calib_height,
                right_k,
                right_d,
                right_r,
                right_p,
            )

            if len(self.right_camera_info.p) == 12:
                fx = float(self.right_camera_info.p[0])
                tx = float(self.right_camera_info.p[3])
                computed_baseline = -tx / fx if abs(fx) > 1e-9 else 0.0
                self.get_logger().info(
                    f"Right CameraInfo baseline check: fx={fx:.6f}, "
                    f"P[0,3]={tx:.6f}, baseline=-Tx/fx={computed_baseline:.6f} m"
                )

            self.get_logger().info("Loaded stereo calibration successfully")
            self.get_logger().info(f"Calibration image size: {calib_width}x{calib_height}")

        except Exception as exc:
            self.get_logger().error(f"Failed to load calibration file '{calib_path}': {exc}")
            self.get_logger().warn("Using default CameraInfo fallback.")

    def _read_stereo_pair(self):
        if self.use_grab_retrieve:
            left_grab_ok = self.left_cap.grab()
            right_grab_ok = self.right_cap.grab()

            if not left_grab_ok or not right_grab_ok:
                return False, None, None, f"grab failed: left={left_grab_ok}, right={right_grab_ok}"

            left_ok, left_frame = self.left_cap.retrieve()
            right_ok, right_frame = self.right_cap.retrieve()

            if not left_ok or not right_ok:
                return False, None, None, f"retrieve failed: left={left_ok}, right={right_ok}"

            return True, left_frame, right_frame, ""

        left_ok, left_frame = self.left_cap.read()
        right_ok, right_frame = self.right_cap.read()

        if not left_ok or not right_ok:
            return False, None, None, f"read failed: left={left_ok}, right={right_ok}"

        return True, left_frame, right_frame, ""

    def timer_callback(self) -> None:
        ok, left_frame, right_frame, error_msg = self._read_stereo_pair()

        if not ok:
            self.failed_frame_count += 1
            if self.failed_frame_count % 30 == 1:
                self.get_logger().warn(
                    f"Failed to capture stereo frame pair ({error_msg}). "
                    f"use_grab_retrieve={self.use_grab_retrieve}"
                )
            return

        stamp = self.get_clock().now().to_msg()

        left_msg = self.bridge.cv2_to_imgmsg(left_frame, encoding="bgr8")
        right_msg = self.bridge.cv2_to_imgmsg(right_frame, encoding="bgr8")

        left_msg.header.stamp = stamp
        right_msg.header.stamp = stamp
        left_msg.header.frame_id = self.frame_id_left
        right_msg.header.frame_id = self.frame_id_right

        self.left_camera_info.header.stamp = stamp
        self.right_camera_info.header.stamp = stamp
        self.left_camera_info.header.frame_id = self.frame_id_left
        self.right_camera_info.header.frame_id = self.frame_id_right

        self.left_image_pub.publish(left_msg)
        self.right_image_pub.publish(right_msg)
        self.left_info_pub.publish(self.left_camera_info)
        self.right_info_pub.publish(self.right_camera_info)

    def destroy_node(self) -> bool:
        if hasattr(self, "left_cap") and self.left_cap is not None:
            self.left_cap.release()
        if hasattr(self, "right_cap") and self.right_cap is not None:
            self.right_cap.release()
        return super().destroy_node()


def main(args: Optional[List[str]] = None) -> None:
    rclpy.init(args=args)
    node = None

    try:
        node = StereoCaptureNode()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
