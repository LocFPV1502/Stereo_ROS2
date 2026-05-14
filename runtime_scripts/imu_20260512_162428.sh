#!/usr/bin/env bash
set -Eeuo pipefail
cd "/home/loc_nguyen/Stereo_ROS2/stereo_ros2_ws"
source /opt/ros/humble/setup.bash
source install/setup.bash
echo '[INFO] Starting IMU on /dev/ttyUSB0 @ 500000'
ros2 launch imu_mpu6050_pkg imu.launch.py \
  serial_port:=/dev/ttyUSB0 \
  baud_rate:=500000 \
  timestamp_mode:=host \
  2>&1 | tee '/home/loc_nguyen/Stereo_ROS2/runtime_logs/imu_20260512_162428.log'
