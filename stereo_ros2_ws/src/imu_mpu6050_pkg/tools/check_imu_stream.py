#!/usr/bin/env python3

import math
import time

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Imu


class ImuStats:
    def __init__(self, name):
        self.name = name
        self.count = 0
        self.first_time = None
        self.last_time = None
        self.last_msg = None

    def update(self, msg):
        now = time.monotonic()
        if self.first_time is None:
            self.first_time = now
        self.last_time = now
        self.count += 1
        self.last_msg = msg

    def hz(self):
        if self.first_time is None or self.last_time is None:
            return 0.0
        dt = self.last_time - self.first_time
        if dt <= 0.0:
            return 0.0
        return max(0.0, (self.count - 1) / dt)


class CheckImuStream(Node):
    def __init__(self):
        super().__init__("check_imu_stream")

        self.raw_topic = "/imu/data_raw"
        self.filtered_topic = "/imu/data"

        self.raw_stats = ImuStats("raw")
        self.filtered_stats = ImuStats("filtered")

        self.create_subscription(Imu, self.raw_topic, self.raw_cb, 50)
        self.create_subscription(Imu, self.filtered_topic, self.filtered_cb, 50)

        self.timer = self.create_timer(1.0, self.print_stats)

        self.get_logger().info(f"Subscribing: {self.raw_topic}")
        self.get_logger().info(f"Subscribing: {self.filtered_topic}")

    def raw_cb(self, msg):
        self.raw_stats.update(msg)

    def filtered_cb(self, msg):
        self.filtered_stats.update(msg)

    @staticmethod
    def vec_norm3(v):
        return math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)

    @staticmethod
    def quat_norm(q):
        return math.sqrt(q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w)

    def describe_imu(self, stats, check_orientation):
        msg = stats.last_msg
        if msg is None:
            return f"{stats.name}: no messages yet"

        acc_norm = self.vec_norm3(msg.linear_acceleration)
        gyro_norm = self.vec_norm3(msg.angular_velocity)

        warnings = []

        if abs(acc_norm - 9.80665) > 3.0:
            warnings.append(
                "acc_norm far from 9.81; if IMU is still, check scale/axis/noise"
            )

        if check_orientation:
            qn = self.quat_norm(msg.orientation)
            if not math.isfinite(qn) or qn < 0.5 or qn > 1.5:
                warnings.append("orientation quaternion invalid or not normalized")
            quat_text = f", quat_norm={qn:.3f}"
        else:
            quat_text = ""

        warn_text = ""
        if warnings:
            warn_text = " | WARN: " + "; ".join(warnings)

        return (
            f"{stats.name}: hz={stats.hz():.1f}, count={stats.count}, "
            f"acc_norm={acc_norm:.3f} m/s^2, gyro_norm={gyro_norm:.4f} rad/s"
            f"{quat_text}{warn_text}"
        )

    def print_stats(self):
        print("========== IMU stream ==========")
        print(self.describe_imu(self.raw_stats, check_orientation=False))
        print(self.describe_imu(self.filtered_stats, check_orientation=True))
        print("================================")


def main():
    rclpy.init()
    node = CheckImuStream()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
