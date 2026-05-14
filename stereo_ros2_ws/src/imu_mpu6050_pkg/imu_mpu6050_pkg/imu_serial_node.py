#!/usr/bin/env python3

import math
import struct
import threading
import time
from typing import Optional

import serial

import rclpy
from rclpy.node import Node
from rclpy.time import Time
from sensor_msgs.msg import Imu


class ImuSerialNode(Node):
    SYNC = b"\xAA\x55"
    PAYLOAD_FORMAT = "<IhhhhhhB"  # t_us, ax, ay, az, gx, gy, gz, seq
    PAYLOAD_LEN = struct.calcsize(PAYLOAD_FORMAT)  # 17 bytes
    CHECKSUM_LEN = 1
    PACKET_LEN = 2 + PAYLOAD_LEN + CHECKSUM_LEN  # 20 bytes

    UINT32_WRAP_US = 2**32

    def __init__(self):
        super().__init__("imu_serial_node")

        self.declare_parameter("serial_port", "/dev/ttyUSB0")
        self.declare_parameter("baud_rate", 500000)
        self.declare_parameter("frame_id", "imu_link")
        self.declare_parameter("publish_topic", "/imu/data_raw")
        self.declare_parameter("accel_scale_lsb_per_g", 8192.0)
        self.declare_parameter("gyro_scale_lsb_per_dps", 65.5)
        self.declare_parameter("gravity", 9.80665)
        self.declare_parameter("timestamp_mode", "host")
        self.declare_parameter("log_interval_sec", 2.0)
        self.declare_parameter("covariance_angular_velocity", 0.0004)
        self.declare_parameter("covariance_linear_acceleration", 0.04)

        self.serial_port = self.get_parameter("serial_port").value
        self.baud_rate = int(self.get_parameter("baud_rate").value)
        self.frame_id = self.get_parameter("frame_id").value
        self.publish_topic = self.get_parameter("publish_topic").value
        self.accel_scale_lsb_per_g = float(self.get_parameter("accel_scale_lsb_per_g").value)
        self.gyro_scale_lsb_per_dps = float(self.get_parameter("gyro_scale_lsb_per_dps").value)
        self.gravity = float(self.get_parameter("gravity").value)
        self.timestamp_mode = self.get_parameter("timestamp_mode").value
        self.log_interval_sec = float(self.get_parameter("log_interval_sec").value)
        self.covariance_angular_velocity = float(self.get_parameter("covariance_angular_velocity").value)
        self.covariance_linear_acceleration = float(self.get_parameter("covariance_linear_acceleration").value)

        if self.timestamp_mode not in ("host", "device_sync"):
            self.get_logger().warn(
                f"Invalid timestamp_mode='{self.timestamp_mode}', falling back to 'host'."
            )
            self.timestamp_mode = "host"

        self.pub = self.create_publisher(Imu, self.publish_topic, 50)

        self.buffer = bytearray()
        self.stop_event = threading.Event()

        self.packets_ok = 0
        self.packets_bad_checksum = 0
        self.packets_lost_seq = 0
        self.packets_parse_error = 0

        self.last_seq: Optional[int] = None

        self.last_t_us32: Optional[int] = None
        self.device_wrap_base_us = 0
        self.last_unwrapped_device_us: Optional[int] = None
        self.device_time_offset_ns: Optional[int] = None

        self.last_latency_ms: Optional[float] = None
        self.last_device_us: Optional[int] = None

        self.last_log_time = time.monotonic()
        self.last_log_packets_ok = 0

        self.serial_obj = serial.Serial(
            port=self.serial_port,
            baudrate=self.baud_rate,
            timeout=0.02,
            write_timeout=0.0,
        )
        self.serial_obj.reset_input_buffer()

        self.get_logger().info(
            f"imu_serial_node started: port={self.serial_port}, baud={self.baud_rate}, "
            f"topic={self.publish_topic}, frame_id={self.frame_id}, "
            f"timestamp_mode={self.timestamp_mode}"
        )
        self.get_logger().info(
            "Expected packet: AA 55 + payload(17 bytes) + checksum(1 byte), total 20 bytes."
        )

        self.reader_thread = threading.Thread(target=self._serial_loop, daemon=True)
        self.reader_thread.start()

    def _serial_loop(self):
        while rclpy.ok() and not self.stop_event.is_set():
            try:
                n = self.serial_obj.in_waiting
                data = self.serial_obj.read(n if n > 0 else 1)
                if data:
                    self.buffer.extend(data)
                    self._parse_buffer()
            except serial.SerialException as exc:
                self.packets_parse_error += 1
                self.get_logger().error(f"Serial error: {exc}")
                time.sleep(0.5)
            except Exception as exc:
                self.packets_parse_error += 1
                self.get_logger().warn(f"Serial parse loop error: {exc}")
                time.sleep(0.01)

    def _parse_buffer(self):
        while True:
            sync_index = self.buffer.find(self.SYNC)

            if sync_index < 0:
                # Keep one byte in case it is 0xAA, discard old noise.
                if len(self.buffer) > 1:
                    del self.buffer[:-1]
                return

            if sync_index > 0:
                del self.buffer[:sync_index]

            if len(self.buffer) < self.PACKET_LEN:
                return

            payload = bytes(self.buffer[2 : 2 + self.PAYLOAD_LEN])
            received_checksum = self.buffer[2 + self.PAYLOAD_LEN]
            computed_checksum = sum(payload) & 0xFF

            if received_checksum != computed_checksum:
                self.packets_bad_checksum += 1
                # Drop only the first byte to allow resync on overlapping noise.
                del self.buffer[0]
                continue

            try:
                t_us, ax, ay, az, gx, gy, gz, seq = struct.unpack(
                    self.PAYLOAD_FORMAT, payload
                )
                del self.buffer[: self.PACKET_LEN]
                self._handle_packet(t_us, ax, ay, az, gx, gy, gz, seq)
            except Exception as exc:
                self.packets_parse_error += 1
                self.get_logger().warn(f"Packet decode error: {exc}")
                del self.buffer[: self.PACKET_LEN]

    def _unwrap_device_time_us(self, t_us32: int) -> int:
        if self.last_t_us32 is not None:
            # Normal micros() wraparound: previous near UINT32 max, new small.
            if t_us32 < self.last_t_us32 and (self.last_t_us32 - t_us32) > 0x80000000:
                self.device_wrap_base_us += self.UINT32_WRAP_US

        unwrapped = self.device_wrap_base_us + int(t_us32)

        # Arduino reset or corrupted timestamp can jump backwards without real wrap.
        if (
            self.last_unwrapped_device_us is not None
            and unwrapped + 100000 < self.last_unwrapped_device_us
        ):
            self.get_logger().warn(
                "Device timestamp jumped backwards. Resetting device_sync offset."
            )
            self.device_wrap_base_us = 0
            self.device_time_offset_ns = None
            unwrapped = int(t_us32)

        self.last_t_us32 = int(t_us32)
        self.last_unwrapped_device_us = unwrapped
        self.last_device_us = unwrapped
        return unwrapped

    def _make_stamp(self, unwrapped_device_us: int):
        host_now = self.get_clock().now()

        if self.timestamp_mode != "device_sync":
            self.last_latency_ms = 0.0
            return host_now.to_msg()

        try:
            device_ns = int(unwrapped_device_us) * 1000

            if self.device_time_offset_ns is None:
                self.device_time_offset_ns = host_now.nanoseconds - device_ns
                self.get_logger().info(
                    "device_sync initialized: "
                    f"host_now_ns={host_now.nanoseconds}, "
                    f"device_us={unwrapped_device_us}, "
                    f"offset_ns={self.device_time_offset_ns}"
                )

            stamp_ns = self.device_time_offset_ns + device_ns

            if stamp_ns <= 0:
                raise ValueError("computed ROS timestamp is <= 0")

            self.last_latency_ms = (host_now.nanoseconds - stamp_ns) / 1e6
            return Time(nanoseconds=int(stamp_ns)).to_msg()

        except Exception as exc:
            self.packets_parse_error += 1
            self.last_latency_ms = None
            self.get_logger().warn(
                f"device_sync timestamp failed, falling back to host stamp: {exc}"
            )
            return host_now.to_msg()

    def _handle_packet(self, t_us, ax, ay, az, gx, gy, gz, seq):
        unwrapped_us = self._unwrap_device_time_us(t_us)

        if self.last_seq is not None:
            expected = (self.last_seq + 1) & 0xFF
            if seq != expected:
                missed = (seq - expected) & 0xFF
                self.packets_lost_seq += missed

        self.last_seq = int(seq)

        ax_m_s2 = float(ax) / self.accel_scale_lsb_per_g * self.gravity
        ay_m_s2 = float(ay) / self.accel_scale_lsb_per_g * self.gravity
        az_m_s2 = float(az) / self.accel_scale_lsb_per_g * self.gravity

        gx_rad_s = float(gx) / self.gyro_scale_lsb_per_dps * math.pi / 180.0
        gy_rad_s = float(gy) / self.gyro_scale_lsb_per_dps * math.pi / 180.0
        gz_rad_s = float(gz) / self.gyro_scale_lsb_per_dps * math.pi / 180.0

        msg = Imu()
        msg.header.stamp = self._make_stamp(unwrapped_us)
        msg.header.frame_id = self.frame_id

        # Raw IMU has no orientation estimate.
        msg.orientation_covariance = [
            -1.0, 0.0, 0.0,
            0.0, 0.0, 0.0,
            0.0, 0.0, 0.0,
        ]

        msg.angular_velocity.x = gx_rad_s
        msg.angular_velocity.y = gy_rad_s
        msg.angular_velocity.z = gz_rad_s
        msg.angular_velocity_covariance = [
            self.covariance_angular_velocity, 0.0, 0.0,
            0.0, self.covariance_angular_velocity, 0.0,
            0.0, 0.0, self.covariance_angular_velocity,
        ]

        msg.linear_acceleration.x = ax_m_s2
        msg.linear_acceleration.y = ay_m_s2
        msg.linear_acceleration.z = az_m_s2
        msg.linear_acceleration_covariance = [
            self.covariance_linear_acceleration, 0.0, 0.0,
            0.0, self.covariance_linear_acceleration, 0.0,
            0.0, 0.0, self.covariance_linear_acceleration,
        ]

        self.pub.publish(msg)
        self.packets_ok += 1

        self._maybe_log_stats()

    def _maybe_log_stats(self):
        now = time.monotonic()
        dt = now - self.last_log_time

        if dt < self.log_interval_sec:
            return

        ok_delta = self.packets_ok - self.last_log_packets_ok
        hz = ok_delta / dt if dt > 0.0 else 0.0

        latency_text = "n/a"
        if self.last_latency_ms is not None:
            latency_text = f"{self.last_latency_ms:.3f} ms"

        self.get_logger().info(
            "IMU stats: "
            f"hz={hz:.1f}, "
            f"ok={self.packets_ok}, "
            f"bad_checksum={self.packets_bad_checksum}, "
            f"lost_seq={self.packets_lost_seq}, "
            f"parse_error={self.packets_parse_error}, "
            f"last_seq={self.last_seq}, "
            f"device_us={self.last_device_us}, "
            f"latency={latency_text}"
        )

        self.last_log_time = now
        self.last_log_packets_ok = self.packets_ok

    def destroy_node(self):
        self.stop_event.set()

        try:
            if hasattr(self, "reader_thread") and self.reader_thread.is_alive():
                self.reader_thread.join(timeout=1.0)
        except Exception:
            pass

        try:
            if hasattr(self, "serial_obj") and self.serial_obj.is_open:
                self.serial_obj.close()
        except Exception:
            pass

        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = None

    try:
        node = ImuSerialNode()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
