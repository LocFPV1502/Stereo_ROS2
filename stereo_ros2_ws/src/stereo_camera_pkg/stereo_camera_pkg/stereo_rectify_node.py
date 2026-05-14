#!/usr/bin/env python3

import os
import sys
import traceback
import concurrent.futures

import cv2
import yaml
import numpy as np

import rclpy
from rclpy.node import Node
from rclpy.executors import MultiThreadedExecutor

from sensor_msgs.msg import Image
from cv_bridge import CvBridge

import message_filters

from ament_index_python.packages import get_package_share_directory, PackageNotFoundError


class OpenCVYamlLoader(yaml.SafeLoader):
    pass


def opencv_matrix_constructor(loader, node):
    return loader.construct_mapping(node, deep=True)


OpenCVYamlLoader.add_constructor(
    "tag:yaml.org,2002:opencv-matrix",
    opencv_matrix_constructor,
)


class StereoRectifyNode(Node):
    def __init__(self):
        super().__init__("stereo_rectify_node")

        self.get_logger().info("Starting stereo_rectify_node (Multi-threaded Processing)...")

        self.declare_parameter("calibration_file", "config/stereo_calibration.yaml")
        self.declare_parameter("left_image_topic", "/stereo/left/image_raw")
        self.declare_parameter("right_image_topic", "/stereo/right/image_raw")
        self.declare_parameter("left_rect_topic", "/stereo/left/image_rect")
        self.declare_parameter("right_rect_topic", "/stereo/right/image_rect")
        self.declare_parameter("sync_queue_size", 10)
        self.declare_parameter("sync_slop", 0.03)

        self.calibration_file_param = self.get_parameter("calibration_file").value
        self.left_image_topic = self.get_parameter("left_image_topic").value
        self.right_image_topic = self.get_parameter("right_image_topic").value
        self.left_rect_topic = self.get_parameter("left_rect_topic").value
        self.right_rect_topic = self.get_parameter("right_rect_topic").value
        self.sync_queue_size = int(self.get_parameter("sync_queue_size").value)
        self.sync_slop = float(self.get_parameter("sync_slop").value)

        self.bridge = CvBridge()
        self.executor_pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)

        self._warned_left_size = False
        self._warned_right_size = False

        self.calibration_file = self._resolve_calibration_file(self.calibration_file_param)
        self.get_logger().info(f"Using calibration file: {self.calibration_file}")

        if not os.path.exists(self.calibration_file):
            self.get_logger().error(f"Calibration file does not exist: {self.calibration_file}")
            raise RuntimeError("Calibration file not found")

        self._load_calibration(self.calibration_file)
        self._create_rectification_maps()

        self.left_pub = self.create_publisher(Image, self.left_rect_topic, 10)
        self.right_pub = self.create_publisher(Image, self.right_rect_topic, 10)

        self.left_sub = message_filters.Subscriber(self, Image, self.left_image_topic)
        self.right_sub = message_filters.Subscriber(self, Image, self.right_image_topic)

        self.sync = message_filters.ApproximateTimeSynchronizer(
            [self.left_sub, self.right_sub],
            queue_size=self.sync_queue_size,
            slop=self.sync_slop,
        )
        self.sync.registerCallback(self.image_callback)

    def _resolve_calibration_file(self, path):
        path = os.path.expanduser(os.path.expandvars(str(path)))
        candidates = []
        if os.path.isabs(path):
            candidates.append(path)
        else:
            candidates.append(os.path.abspath(path))
            try:
                package_share = get_package_share_directory("stereo_camera_pkg")
                candidates.append(os.path.join(package_share, path))
            except PackageNotFoundError:
                pass
        for candidate in candidates:
            if os.path.exists(candidate):
                return candidate
        return candidates[0]

    def _load_yaml(self, path):
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        if text.startswith("%YAML:1.0"):
            text = "\n".join(text.splitlines()[1:])
        data = yaml.load(text, Loader=OpenCVYamlLoader)
        if data is None:
            raise ValueError("Calibration YAML is empty")
        return data

    def _matrix_from_yaml(self, data, field_name, expected_shape=None):
        if field_name not in data:
            raise KeyError(f"Missing required field: {field_name}")
        value = data[field_name]
        if isinstance(value, dict):
            if "data" not in value:
                raise ValueError(f"Field '{field_name}' is a dict but has no 'data' key")
            arr = np.asarray(value["data"], dtype=np.float64)
            rows = value.get("rows", None)
            cols = value.get("cols", None)
            if rows is not None and cols is not None:
                arr = arr.reshape((int(rows), int(cols)))
        else:
            arr = np.asarray(value, dtype=np.float64)

        if expected_shape is not None:
            if arr.shape != expected_shape:
                expected_size = int(np.prod(expected_shape))
                if arr.size == expected_size:
                    arr = arr.reshape(expected_shape)
                else:
                    raise ValueError(f"Field '{field_name}' has shape {arr.shape}, expected {expected_shape}")
        return arr

    def _distortion_from_yaml(self, data, field_name):
        arr = self._matrix_from_yaml(data, field_name)
        if arr.size < 4:
            raise ValueError(f"Field '{field_name}' should contain distortion coefficients, got size {arr.size}")
        return arr.reshape(-1, 1)

    def _load_calibration(self, calibration_file):
        try:
            data = self._load_yaml(calibration_file)
            self.image_width = int(data["image_width"])
            self.image_height = int(data["image_height"])

            self.left_camera_matrix = self._matrix_from_yaml(data, "left_camera_matrix", (3, 3))
            self.right_camera_matrix = self._matrix_from_yaml(data, "right_camera_matrix", (3, 3))
            self.left_distortion = self._distortion_from_yaml(data, "left_distortion")
            self.right_distortion = self._distortion_from_yaml(data, "right_distortion")

            self.R1 = self._matrix_from_yaml(data, "R1", (3, 3))
            self.R2 = self._matrix_from_yaml(data, "R2", (3, 3))
            self.P1 = self._matrix_from_yaml(data, "P1", (3, 4))
            self.P2 = self._matrix_from_yaml(data, "P2", (3, 4))

        except Exception as exc:
            self.get_logger().error(f"Failed to load calibration YAML: {exc}")
            raise

    def _create_rectification_maps(self):
        image_size = (self.image_width, self.image_height)
        self.left_map1, self.left_map2 = cv2.initUndistortRectifyMap(
            self.left_camera_matrix, self.left_distortion, self.R1, self.P1[:, :3], image_size, cv2.CV_16SC2
        )
        self.right_map1, self.right_map2 = cv2.initUndistortRectifyMap(
            self.right_camera_matrix, self.right_distortion, self.R2, self.P2[:, :3], image_size, cv2.CV_16SC2
        )

    def _process_single_image(self, msg, map1, map2, side):
        img = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        h, w = img.shape[:2]

        if w != self.image_width or h != self.image_height:
            warn_flag = self._warned_left_size if side == "left" else self._warned_right_size
            if not warn_flag:
                self.get_logger().warning(
                    f"{side.capitalize()} input image size is {w}x{h}, but calibration size is {self.image_width}x{self.image_height}."
                )
                if side == "left": self._warned_left_size = True
                if side == "right": self._warned_right_size = True

        rect = cv2.remap(img, map1, map2, interpolation=cv2.INTER_LINEAR)
        rect_msg = self.bridge.cv2_to_imgmsg(rect, encoding="bgr8")
        rect_msg.header = msg.header
        return rect_msg

    def image_callback(self, left_msg, right_msg):
        try:
            # XỬ LÝ ẢNH SONG SONG QUA THREAD POOL
            future_left = self.executor_pool.submit(
                self._process_single_image, left_msg, self.left_map1, self.left_map2, "left"
            )
            future_right = self.executor_pool.submit(
                self._process_single_image, right_msg, self.right_map1, self.right_map2, "right"
            )

            left_rect_msg = future_left.result()
            right_rect_msg = future_right.result()

            self.left_pub.publish(left_rect_msg)
            self.right_pub.publish(right_rect_msg)

        except Exception as exc:
            self.get_logger().warning(f"Failed to rectify stereo frame: {exc}")

    def destroy_node(self) -> bool:
        if hasattr(self, "executor_pool") and self.executor_pool is not None:
            self.executor_pool.shutdown(wait=False)
        return super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = None

    try:
        node = StereoRectifyNode()
        # THIẾT LẬP EXECUTOR ĐA LUỒNG CHO ROS2
        executor = MultiThreadedExecutor(num_threads=4)
        executor.add_node(node)
        executor.spin()

    except KeyboardInterrupt:
        pass
    except Exception as exc:
        if node is not None:
            node.get_logger().error(f"stereo_rectify_node stopped: {exc}")
        else:
            print(f"[stereo_rectify_node] ERROR: {exc}", file=sys.stderr)
            traceback.print_exc()
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
