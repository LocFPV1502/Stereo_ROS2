#!/usr/bin/env python3

import cv2
import numpy as np

import rclpy
from rclpy.node import Node

from sensor_msgs.msg import Image
from cv_bridge import CvBridge

import message_filters


class CheckRosRectification(Node):
    def __init__(self):
        super().__init__("check_ros_rectification")

        self.declare_parameter("left_rect_topic", "/stereo/left/image_rect")
        self.declare_parameter("right_rect_topic", "/stereo/right/image_rect")
        self.declare_parameter("sync_queue_size", 10)
        self.declare_parameter("sync_slop", 0.03)

        self.left_rect_topic = self.get_parameter("left_rect_topic").value
        self.right_rect_topic = self.get_parameter("right_rect_topic").value
        self.sync_queue_size = int(self.get_parameter("sync_queue_size").value)
        self.sync_slop = float(self.get_parameter("sync_slop").value)

        self.bridge = CvBridge()
        self.should_exit = False

        self.left_sub = message_filters.Subscriber(
            self,
            Image,
            self.left_rect_topic,
        )
        self.right_sub = message_filters.Subscriber(
            self,
            Image,
            self.right_rect_topic,
        )

        self.sync = message_filters.ApproximateTimeSynchronizer(
            [self.left_sub, self.right_sub],
            queue_size=self.sync_queue_size,
            slop=self.sync_slop,
        )
        self.sync.registerCallback(self.callback)

        self.get_logger().info("ROS rectification debug tool started.")
        self.get_logger().info(
            f"Subscribed topics: left={self.left_rect_topic}, right={self.right_rect_topic}"
        )
        self.get_logger().info("Press q in the OpenCV window to quit.")

    def callback(self, left_msg, right_msg):
        try:
            left_img = self.bridge.imgmsg_to_cv2(
                left_msg,
                desired_encoding="bgr8",
            )
            right_img = self.bridge.imgmsg_to_cv2(
                right_msg,
                desired_encoding="bgr8",
            )

            if left_img.shape[:2] != right_img.shape[:2]:
                h = min(left_img.shape[0], right_img.shape[0])
                w = min(left_img.shape[1], right_img.shape[1])
                left_img = left_img[:h, :w]
                right_img = right_img[:h, :w]

            combined = np.hstack((left_img, right_img))

            height, width = combined.shape[:2]
            for y in range(0, height, 40):
                cv2.line(
                    combined,
                    (0, y),
                    (width - 1, y),
                    (0, 255, 0),
                    1,
                )

            cv2.imshow("ROS2 Stereo Rectification Check: left | right", combined)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                self.should_exit = True

        except Exception as exc:
            self.get_logger().warning(f"Failed to display rectified images: {exc}")


def main():
    rclpy.init()
    node = CheckRosRectification()

    try:
        while rclpy.ok() and not node.should_exit:
            rclpy.spin_once(node, timeout_sec=0.1)

    except KeyboardInterrupt:
        pass

    finally:
        node.destroy_node()
        cv2.destroyAllWindows()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
