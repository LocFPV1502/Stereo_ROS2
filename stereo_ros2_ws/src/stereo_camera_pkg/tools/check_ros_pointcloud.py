#!/usr/bin/env python3

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import PointCloud2


class PointCloudChecker(Node):
    def __init__(self):
        super().__init__("check_ros_pointcloud")
        self.received = False

        self.declare_parameter("points_topic", "/stereo/points")
        self.points_topic = self.get_parameter("points_topic").value

        self.sub = self.create_subscription(
            PointCloud2,
            self.points_topic,
            self.callback,
            10,
        )

        self.get_logger().info(f"Waiting for PointCloud2 topic: {self.points_topic}")

    def callback(self, msg: PointCloud2):
        self.received = True

        stamp = msg.header.stamp
        estimated_points = msg.width * msg.height

        print("")
        print("========== PointCloud2 Metadata ==========")
        print(f"topic           : {self.points_topic}")
        print(f"frame_id        : {msg.header.frame_id}")
        print(f"timestamp       : {stamp.sec}.{stamp.nanosec:09d}")
        print(f"width           : {msg.width}")
        print(f"height          : {msg.height}")
        print(f"estimated points: {estimated_points}")
        print(f"point_step      : {msg.point_step}")
        print(f"row_step        : {msg.row_step}")
        print(f"is_dense        : {msg.is_dense}")
        print(f"is_bigendian    : {msg.is_bigendian}")
        print("fields:")
        for field in msg.fields:
            print(
                f"  - name={field.name}, offset={field.offset}, "
                f"datatype={field.datatype}, count={field.count}"
            )
        print(f"data bytes      : {len(msg.data)}")
        print("==========================================")
        print("")


def main():
    rclpy.init()

    node = PointCloudChecker()

    try:
        while rclpy.ok() and not node.received:
            rclpy.spin_once(node, timeout_sec=0.5)
    except KeyboardInterrupt:
        pass

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
