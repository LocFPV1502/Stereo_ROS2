#!/usr/bin/env python3

import sys
import rclpy
from rclpy.node import Node
from tf2_ros import Buffer, TransformListener, TransformException


class TFFrameChecker(Node):
    def __init__(self):
        super().__init__("check_tf_frames")

        self.target_frame = self.declare_parameter(
            "target_frame",
            "map",
        ).get_parameter_value().string_value

        self.source_frame = self.declare_parameter(
            "source_frame",
            "left_camera_optical_frame",
        ).get_parameter_value().string_value

        self.timeout_sec = self.declare_parameter(
            "timeout_sec",
            5.0,
        ).get_parameter_value().double_value

        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)

    def wait_and_check(self):
        self.get_logger().info(
            f"Checking TF: {self.target_frame} -> {self.source_frame}"
        )

        start_time = self.get_clock().now()

        while rclpy.ok():
            rclpy.spin_once(self, timeout_sec=0.1)

            elapsed = (self.get_clock().now() - start_time).nanoseconds / 1e9
            if elapsed > self.timeout_sec:
                break

            try:
                transform = self.tf_buffer.lookup_transform(
                    self.target_frame,
                    self.source_frame,
                    rclpy.time.Time(),
                )

                t = transform.transform.translation
                q = transform.transform.rotation

                self.get_logger().info("Transform found.")
                self.get_logger().info(
                    f"Translation: x={t.x:.6f}, y={t.y:.6f}, z={t.z:.6f}"
                )
                self.get_logger().info(
                    f"Rotation quaternion: x={q.x:.6f}, y={q.y:.6f}, "
                    f"z={q.z:.6f}, w={q.w:.6f}"
                )
                return True

            except TransformException:
                pass

        self.get_logger().warning(
            f"Could not find TF {self.target_frame} -> {self.source_frame} "
            f"within {self.timeout_sec:.1f} seconds."
        )
        self.get_logger().warning(
            "Make sure stereo_visualization.launch.py is running with "
            "enable_debug_tf:=true."
        )
        return False


def main(args=None):
    rclpy.init(args=args)

    node = TFFrameChecker()
    ok = node.wait_and_check()

    node.destroy_node()
    rclpy.shutdown()

    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
