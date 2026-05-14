#!/usr/bin/env bash
set -Eeuo pipefail
cd "/home/loc_nguyen/Stereo_ROS2/stereo_ros2_ws"
source /opt/ros/humble/setup.bash
source install/setup.bash
while true; do
  clear
  date
  echo '--- topics ---'
  ros2 topic list 2>/dev/null | grep -E '(/imu|/odom|/rtabmap|/stereo)' | sort || true
  echo
  echo '--- database ---'
  ls -lh '/home/loc_nguyen/.ros/rtabmap_room_small_imu.db' 2>/dev/null || echo 'DB not created yet: /home/loc_nguyen/.ros/rtabmap_room_small_imu.db'
  sleep 2
done
