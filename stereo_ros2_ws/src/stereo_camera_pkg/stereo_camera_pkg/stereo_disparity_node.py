#!/usr/bin/env python3

import os
import math
import yaml
import cv2
import numpy as np

import rclpy
from rclpy.node import Node

from sensor_msgs.msg import Image
from cv_bridge import CvBridge
from message_filters import Subscriber, ApproximateTimeSynchronizer

try:
    from ament_index_python.packages import get_package_share_directory
except Exception:
    get_package_share_directory = None


class OpenCVYAMLLoader(yaml.SafeLoader):
    pass


def _opencv_matrix_constructor(loader, node):
    return loader.construct_mapping(node, deep=True)


def _unknown_constructor(loader, tag_suffix, node):
    if isinstance(node, yaml.MappingNode):
        return loader.construct_mapping(node, deep=True)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    return loader.construct_scalar(node)


OpenCVYAMLLoader.add_constructor(
    "tag:yaml.org,2002:opencv-matrix",
    _opencv_matrix_constructor,
)
OpenCVYAMLLoader.add_multi_constructor("", _unknown_constructor)


def read_yaml_file(path):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    lines = text.splitlines()
    if lines and lines[0].startswith("%YAML"):
        text = "\n".join(lines[1:])

    data = yaml.load(text, Loader=OpenCVYAMLLoader)

    if data is None:
        raise ValueError("YAML file is empty or could not be parsed.")
    if not isinstance(data, dict):
        raise ValueError("YAML root must be a dictionary.")

    return data


def matrix_from_yaml(data, key, shape):
    if key not in data:
        raise KeyError(f"Missing required key '{key}' in calibration YAML.")

    value = data[key]

    if value is None:
        raise ValueError(f"Key '{key}' is empty in calibration YAML.")

    if isinstance(value, dict):
        if "data" not in value:
            raise ValueError(f"Matrix '{key}' is a dict but has no 'data' field.")

        arr = np.array(value["data"], dtype=np.float64)

        rows = int(value.get("rows", shape[0]))
        cols = int(value.get("cols", shape[1]))

        if arr.size != rows * cols:
            raise ValueError(
                f"Matrix '{key}' size mismatch: data has {arr.size} values, "
                f"but rows*cols = {rows * cols}."
            )

        arr = arr.reshape((rows, cols))
    else:
        arr = np.array(value, dtype=np.float64)

        if arr.ndim == 1:
            if arr.size != shape[0] * shape[1]:
                raise ValueError(
                    f"Matrix '{key}' size mismatch: expected {shape[0] * shape[1]} "
                    f"values, got {arr.size}."
                )
            arr = arr.reshape(shape)

    if arr.shape != shape:
        if arr.size == shape[0] * shape[1]:
            arr = arr.reshape(shape)
        else:
            raise ValueError(
                f"Matrix '{key}' has shape {arr.shape}, expected {shape}."
            )

    return arr


def read_first_number(data, keys, default=None):
    for key in keys:
        if key in data and data[key] is not None:
            return data[key]
    return default


class StereoDisparityNode(Node):
    def __init__(self):
        super().__init__("stereo_disparity_node")

        self.get_logger().info("Starting stereo_disparity_node")

        self.declare_parameter("calibration_file", "config/stereo_calibration.yaml")

        self.declare_parameter("left_rect_topic", "/stereo/left/image_rect")
        self.declare_parameter("right_rect_topic", "/stereo/right/image_rect")
        self.declare_parameter("disparity_topic", "/stereo/disparity")
        self.declare_parameter("depth_topic", "/stereo/depth")
        self.declare_parameter("disparity_vis_topic", "/stereo/disparity_vis")

        self.declare_parameter("sync_queue_size", 10)
        self.declare_parameter("sync_slop", 0.03)

        self.declare_parameter("min_disparity", 0)
        self.declare_parameter("num_disparities", 96)
        self.declare_parameter("block_size", 7)

        self.declare_parameter("min_depth", 0.3)
        self.declare_parameter("max_depth", 5.0)

        self.declare_parameter("uniqueness_ratio", 10)
        self.declare_parameter("speckle_window_size", 100)
        self.declare_parameter("speckle_range", 2)
        self.declare_parameter("disp12_max_diff", 1)

        self.declare_parameter("publish_disparity_vis", True)

        calibration_file_param = self.get_parameter("calibration_file").value
        self.calibration_file = self.resolve_calibration_path(str(calibration_file_param))

        self.left_rect_topic = str(self.get_parameter("left_rect_topic").value)
        self.right_rect_topic = str(self.get_parameter("right_rect_topic").value)
        self.disparity_topic = str(self.get_parameter("disparity_topic").value)
        self.depth_topic = str(self.get_parameter("depth_topic").value)
        self.disparity_vis_topic = str(self.get_parameter("disparity_vis_topic").value)

        self.sync_queue_size = int(self.get_parameter("sync_queue_size").value)
        self.sync_slop = float(self.get_parameter("sync_slop").value)

        self.min_disparity = int(self.get_parameter("min_disparity").value)
        self.num_disparities = int(self.get_parameter("num_disparities").value)
        self.block_size = int(self.get_parameter("block_size").value)

        self.min_depth = float(self.get_parameter("min_depth").value)
        self.max_depth = float(self.get_parameter("max_depth").value)

        self.uniqueness_ratio = int(self.get_parameter("uniqueness_ratio").value)
        self.speckle_window_size = int(self.get_parameter("speckle_window_size").value)
        self.speckle_range = int(self.get_parameter("speckle_range").value)
        self.disp12_max_diff = int(self.get_parameter("disp12_max_diff").value)

        self.publish_disparity_vis = self.as_bool(
            self.get_parameter("publish_disparity_vis").value
        )

        if not os.path.exists(self.calibration_file):
            self.get_logger().error(
                f"Calibration file does not exist: {self.calibration_file}"
            )
            raise FileNotFoundError(self.calibration_file)

        self.get_logger().info(f"Using calibration file: {self.calibration_file}")

        self.load_calibration(self.calibration_file)
        self.sanitize_sgbm_parameters()
        self.create_matcher()

        self.bridge = CvBridge()
        self.frame_counter = 0

        self.disparity_pub = self.create_publisher(Image, self.disparity_topic, 10)
        self.depth_pub = self.create_publisher(Image, self.depth_topic, 10)

        self.disparity_vis_pub = None
        if self.publish_disparity_vis:
            self.disparity_vis_pub = self.create_publisher(
                Image,
                self.disparity_vis_topic,
                10,
            )

        self.left_sub = Subscriber(self, Image, self.left_rect_topic)
        self.right_sub = Subscriber(self, Image, self.right_rect_topic)

        self.sync = ApproximateTimeSynchronizer(
            [self.left_sub, self.right_sub],
            queue_size=self.sync_queue_size,
            slop=self.sync_slop,
        )
        self.sync.registerCallback(self.image_callback)

        self.log_startup_info()

    def resolve_calibration_path(self, path):
        path = os.path.expanduser(os.path.expandvars(path))
        candidates = []

        if os.path.isabs(path):
            candidates.append(path)
        else:
            candidates.append(os.path.abspath(path))

            if get_package_share_directory is not None:
                try:
                    package_share = get_package_share_directory("stereo_camera_pkg")
                    candidates.append(os.path.join(package_share, path))
                except Exception:
                    pass

        for candidate in candidates:
            if os.path.exists(candidate):
                return candidate

        return candidates[0]

    def as_bool(self, value):
        if isinstance(value, bool):
            return value

        text = str(value).strip().lower()
        return text in ["1", "true", "yes", "y", "on"]

    def load_calibration(self, path):
        data = read_yaml_file(path)

        try:
            self.P1 = matrix_from_yaml(data, "P1", (3, 4))
            self.P2 = matrix_from_yaml(data, "P2", (3, 4))
            self.Q = matrix_from_yaml(data, "Q", (4, 4))
        except Exception as exc:
            self.get_logger().error(
                "Calibration YAML must contain valid P1, P2 and Q matrices."
            )
            raise exc

        self.image_width = read_first_number(
            data,
            ["image_width", "width", "camera_width"],
            default=0,
        )
        self.image_height = read_first_number(
            data,
            ["image_height", "height", "camera_height"],
            default=0,
        )

        self.image_width = int(self.image_width) if self.image_width else 0
        self.image_height = int(self.image_height) if self.image_height else 0

        self.fx = float(self.P1[0, 0])
        if not np.isfinite(self.fx) or self.fx <= 0.0:
            raise ValueError(f"Invalid focal length fx from P1[0,0]: {self.fx}")

        baseline_value = read_first_number(
            data,
            ["baseline", "stereo_baseline", "camera_baseline"],
            default=None,
        )

        if baseline_value is not None:
            self.baseline = abs(float(baseline_value))
        else:
            p2_fx = float(self.P2[0, 0])
            p2_tx = float(self.P2[0, 3])

            if abs(p2_fx) < 1e-12:
                raise ValueError(
                    "YAML has no baseline and P2[0,0] is zero, "
                    "so baseline cannot be computed."
                )

            self.baseline = abs(p2_tx / p2_fx)
            self.get_logger().warning(
                "No 'baseline' key found in YAML. "
                f"Computed baseline from P2 as abs(P2[0,3] / P2[0,0]) = {self.baseline:.6f} m"
            )

        if not np.isfinite(self.baseline) or self.baseline <= 0.0:
            raise ValueError(f"Invalid baseline: {self.baseline}")

        self.get_logger().info("Calibration loaded successfully")
        self.get_logger().info(
            f"Calibration image size: {self.image_width}x{self.image_height}"
        )
        self.get_logger().info(f"fx: {self.fx:.6f}")
        self.get_logger().info(f"baseline: {self.baseline:.6f} m")

    def sanitize_sgbm_parameters(self):
        if self.num_disparities <= 0:
            self.get_logger().warning(
                f"num_disparities={self.num_disparities} is invalid. Using 16."
            )
            self.num_disparities = 16

        if self.num_disparities % 16 != 0:
            fixed = int(math.ceil(self.num_disparities / 16.0) * 16)
            self.get_logger().warning(
                f"num_disparities must be divisible by 16. "
                f"Changed {self.num_disparities} -> {fixed}."
            )
            self.num_disparities = fixed

        if self.block_size < 3:
            self.get_logger().warning(
                f"block_size={self.block_size} is too small. Using 3."
            )
            self.block_size = 3

        if self.block_size % 2 == 0:
            fixed = self.block_size + 1
            self.get_logger().warning(
                f"block_size must be odd. Changed {self.block_size} -> {fixed}."
            )
            self.block_size = fixed

        if self.min_depth < 0.0:
            self.get_logger().warning(
                f"min_depth={self.min_depth} is invalid. Using 0.0."
            )
            self.min_depth = 0.0

        if self.max_depth <= self.min_depth:
            fixed = self.min_depth + 1.0
            self.get_logger().warning(
                f"max_depth={self.max_depth} must be greater than min_depth={self.min_depth}. "
                f"Changed max_depth -> {fixed}."
            )
            self.max_depth = fixed

    def create_matcher(self):
        channels = 1
        p1_sgbm = 8 * channels * self.block_size * self.block_size
        p2_sgbm = 32 * channels * self.block_size * self.block_size

        self.matcher = cv2.StereoSGBM_create(
            minDisparity=self.min_disparity,
            numDisparities=self.num_disparities,
            blockSize=self.block_size,
            P1=p1_sgbm,
            P2=p2_sgbm,
            disp12MaxDiff=self.disp12_max_diff,
            uniquenessRatio=self.uniqueness_ratio,
            speckleWindowSize=self.speckle_window_size,
            speckleRange=self.speckle_range,
            preFilterCap=63,
            mode=cv2.STEREO_SGBM_MODE_SGBM_3WAY,
        )

    def log_startup_info(self):
        self.get_logger().info(
            f"Depth range: min_depth={self.min_depth:.3f} m, "
            f"max_depth={self.max_depth:.3f} m"
        )

        self.get_logger().info(
            "StereoSGBM parameters: "
            f"min_disparity={self.min_disparity}, "
            f"num_disparities={self.num_disparities}, "
            f"block_size={self.block_size}, "
            f"uniqueness_ratio={self.uniqueness_ratio}, "
            f"speckle_window_size={self.speckle_window_size}, "
            f"speckle_range={self.speckle_range}, "
            f"disp12_max_diff={self.disp12_max_diff}"
        )

        self.get_logger().info(
            f"Subscribed topics: {self.left_rect_topic}, {self.right_rect_topic}"
        )

        pub_topics = [self.disparity_topic, self.depth_topic]
        if self.publish_disparity_vis:
            pub_topics.append(self.disparity_vis_topic)

        self.get_logger().info(f"Published topics: {', '.join(pub_topics)}")

    def image_callback(self, left_msg, right_msg):
        self.frame_counter += 1

        try:
            left_cv = self.bridge.imgmsg_to_cv2(
                left_msg,
                desired_encoding="passthrough",
            )
            right_cv = self.bridge.imgmsg_to_cv2(
                right_msg,
                desired_encoding="passthrough",
            )

            left_gray = self.to_gray_uint8(left_cv)
            right_gray = self.to_gray_uint8(right_cv)

            if left_gray.shape != right_gray.shape:
                self.get_logger().warning(
                    f"Left/right rectified image size mismatch: "
                    f"left={left_gray.shape}, right={right_gray.shape}"
                )
                return

            h, w = left_gray.shape[:2]

            if self.image_width > 0 and self.image_height > 0:
                if w != self.image_width or h != self.image_height:
                    if self.frame_counter % 60 == 1:
                        self.get_logger().warning(
                            f"Input image size {w}x{h} does not match calibration "
                            f"size {self.image_width}x{self.image_height}."
                        )

            raw_disparity = self.matcher.compute(left_gray, right_gray)
            disparity = raw_disparity.astype(np.float32) / 16.0

            depth = self.compute_depth(disparity)

            disparity_msg = self.bridge.cv2_to_imgmsg(disparity, encoding="32FC1")
            disparity_msg.header = left_msg.header
            self.disparity_pub.publish(disparity_msg)

            depth_msg = self.bridge.cv2_to_imgmsg(depth, encoding="32FC1")
            depth_msg.header = left_msg.header
            self.depth_pub.publish(depth_msg)

            if self.publish_disparity_vis and self.disparity_vis_pub is not None:
                disparity_vis = self.make_disparity_vis(disparity)
                disparity_vis_msg = self.bridge.cv2_to_imgmsg(
                    disparity_vis,
                    encoding="mono8",
                )
                disparity_vis_msg.header = left_msg.header
                self.disparity_vis_pub.publish(disparity_vis_msg)

        except Exception as exc:
            self.get_logger().warning(f"Failed to process stereo frame: {exc}")

    def to_gray_uint8(self, image):
        if image is None:
            raise ValueError("Input image is None.")

        if image.ndim == 2:
            gray = image
        elif image.ndim == 3:
            channels = image.shape[2]

            if channels == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            elif channels == 4:
                gray = cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
            else:
                gray = image[:, :, 0]
        else:
            raise ValueError(f"Unsupported image shape: {image.shape}")

        if gray.dtype != np.uint8:
            gray = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)
            gray = gray.astype(np.uint8)

        return gray

    def compute_depth(self, disparity):
        depth = np.zeros_like(disparity, dtype=np.float32)

        valid_disparity = np.isfinite(disparity) & (
            disparity > float(self.min_disparity)
        )

        if not np.any(valid_disparity):
            if self.frame_counter % 60 == 1:
                self.get_logger().warning(
                    "No valid disparity in current frame. Published zero depth map."
                )
            return depth

        with np.errstate(divide="ignore", invalid="ignore"):
            depth_candidate = (self.fx * self.baseline) / disparity

        valid_depth = (
            valid_disparity
            & np.isfinite(depth_candidate)
            & (depth_candidate >= self.min_depth)
            & (depth_candidate <= self.max_depth)
        )

        depth[valid_depth] = depth_candidate[valid_depth].astype(np.float32)

        return depth

    def make_disparity_vis(self, disparity):
        vis = np.zeros(disparity.shape, dtype=np.uint8)

        valid = np.isfinite(disparity) & (disparity > float(self.min_disparity))

        if not np.any(valid):
            return vis

        values = disparity[valid]

        vmin = float(np.percentile(values, 1.0))
        vmax = float(np.percentile(values, 99.0))

        if not np.isfinite(vmin) or not np.isfinite(vmax) or vmax <= vmin:
            vmin = float(np.min(values))
            vmax = float(np.max(values))

        if vmax <= vmin:
            vis[valid] = 255
            return vis

        clipped = np.clip(disparity, vmin, vmax)
        vis[valid] = ((clipped[valid] - vmin) * 255.0 / (vmax - vmin)).astype(np.uint8)

        return vis


def main(args=None):
    rclpy.init(args=args)

    node = None

    try:
        node = StereoDisparityNode()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        if node is not None:
            node.get_logger().error(f"stereo_disparity_node stopped due to error: {exc}")
        else:
            print(f"stereo_disparity_node failed to start: {exc}")
    finally:
        if node is not None:
            node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
