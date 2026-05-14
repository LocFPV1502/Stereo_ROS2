#!/usr/bin/env python3

import time

import cv2
import numpy as np

import rclpy
from rclpy.node import Node

from sensor_msgs.msg import Image
from cv_bridge import CvBridge


class DisparityDepthViewer(Node):
    def __init__(self):
        super().__init__("check_ros_disparity_depth")

        self.declare_parameter("disparity_topic", "/stereo/disparity")
        self.declare_parameter("depth_topic", "/stereo/depth")
        self.declare_parameter("disparity_vis_topic", "/stereo/disparity_vis")

        self.declare_parameter("min_depth", 0.3)
        self.declare_parameter("max_depth", 5.0)

        self.disparity_topic = str(self.get_parameter("disparity_topic").value)
        self.depth_topic = str(self.get_parameter("depth_topic").value)
        self.disparity_vis_topic = str(self.get_parameter("disparity_vis_topic").value)

        self.min_depth = float(self.get_parameter("min_depth").value)
        self.max_depth = float(self.get_parameter("max_depth").value)

        self.bridge = CvBridge()

        self.latest_disparity = None
        self.latest_depth = None
        self.latest_disparity_vis = None

        self.last_print_time = 0.0

        self.create_subscription(
            Image,
            self.disparity_topic,
            self.disparity_callback,
            10,
        )

        self.create_subscription(
            Image,
            self.depth_topic,
            self.depth_callback,
            10,
        )

        self.create_subscription(
            Image,
            self.disparity_vis_topic,
            self.disparity_vis_callback,
            10,
        )

        self.get_logger().info("Started disparity/depth debug viewer")
        self.get_logger().info(f"Subscribed disparity: {self.disparity_topic}")
        self.get_logger().info(f"Subscribed depth: {self.depth_topic}")
        self.get_logger().info(f"Subscribed disparity_vis: {self.disparity_vis_topic}")
        self.get_logger().info(
            f"Valid depth range: {self.min_depth:.3f} m -> {self.max_depth:.3f} m"
        )
        self.get_logger().info("Press q in OpenCV window to quit")

    def disparity_callback(self, msg):
        try:
            self.latest_disparity = self.bridge.imgmsg_to_cv2(
                msg,
                desired_encoding="passthrough",
            )
        except Exception as exc:
            self.get_logger().warning(f"Failed to read disparity image: {exc}")

    def depth_callback(self, msg):
        try:
            self.latest_depth = self.bridge.imgmsg_to_cv2(
                msg,
                desired_encoding="passthrough",
            )
        except Exception as exc:
            self.get_logger().warning(f"Failed to read depth image: {exc}")

    def disparity_vis_callback(self, msg):
        try:
            self.latest_disparity_vis = self.bridge.imgmsg_to_cv2(
                msg,
                desired_encoding="passthrough",
            )
        except Exception as exc:
            self.get_logger().warning(f"Failed to read disparity_vis image: {exc}")

    def make_disparity_vis_from_float(self, disparity):
        if disparity is None:
            return None

        disparity = disparity.astype(np.float32)

        valid = np.isfinite(disparity) & (disparity > 0.0)
        vis = np.zeros(disparity.shape, dtype=np.uint8)

        if not np.any(valid):
            return vis

        values = disparity[valid]

        vmin = float(np.percentile(values, 1.0))
        vmax = float(np.percentile(values, 99.0))

        if vmax <= vmin:
            vmin = float(np.min(values))
            vmax = float(np.max(values))

        if vmax <= vmin:
            vis[valid] = 255
            return vis

        clipped = np.clip(disparity, vmin, vmax)
        vis[valid] = ((clipped[valid] - vmin) * 255.0 / (vmax - vmin)).astype(np.uint8)

        return vis

    def make_depth_vis(self, depth):
        if depth is None:
            return None

        depth = depth.astype(np.float32)

        valid = (
            np.isfinite(depth)
            & (depth > 0.0)
            & (depth >= self.min_depth)
            & (depth <= self.max_depth)
        )

        vis = np.zeros(depth.shape, dtype=np.uint8)

        if not np.any(valid):
            return vis

        clipped = np.clip(depth, self.min_depth, self.max_depth)

        vis[valid] = (
            (self.max_depth - clipped[valid])
            * 255.0
            / (self.max_depth - self.min_depth)
        ).astype(np.uint8)

        return vis

    def print_depth_stats(self):
        if self.latest_depth is None:
            return

        now = time.time()
        if now - self.last_print_time < 1.0:
            return

        self.last_print_time = now

        depth = self.latest_depth.astype(np.float32)

        valid = (
            np.isfinite(depth)
            & (depth > 0.0)
            & (depth >= self.min_depth)
            & (depth <= self.max_depth)
        )

        if not np.any(valid):
            print("Depth valid: none")
            return

        values = depth[valid]

        print(
            "Depth valid: "
            f"min={np.min(values):.3f} m, "
            f"max={np.max(values):.3f} m, "
            f"mean={np.mean(values):.3f} m, "
            f"pixels={values.size}"
        )

    def show(self):
        if self.latest_disparity_vis is not None:
            disp_vis = self.latest_disparity_vis

            if disp_vis.dtype != np.uint8:
                disp_vis = self.make_disparity_vis_from_float(disp_vis)

            cv2.imshow("disparity_vis", disp_vis)

        elif self.latest_disparity is not None:
            disp_vis = self.make_disparity_vis_from_float(self.latest_disparity)
            cv2.imshow("disparity_vis_from_disparity", disp_vis)

        if self.latest_depth is not None:
            depth_vis = self.make_depth_vis(self.latest_depth)
            cv2.imshow("depth_normalized", depth_vis)
            self.print_depth_stats()


def main(args=None):
    rclpy.init(args=args)

    node = DisparityDepthViewer()

    try:
        while rclpy.ok():
            rclpy.spin_once(node, timeout_sec=0.03)
            node.show()

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break

    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        cv2.destroyAllWindows()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
