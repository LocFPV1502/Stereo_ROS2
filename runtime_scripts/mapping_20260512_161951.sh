#!/usr/bin/env bash
set -Eeuo pipefail
cd "/home/loc_nguyen/Stereo_ROS2/stereo_ros2_ws"
source /opt/ros/humble/setup.bash
source install/setup.bash
echo '[INFO] Starting RTAB-Map mapping. DB=/home/loc_nguyen/.ros/rtabmap_room_small_imu.db'
ros2 launch stereo_camera_pkg stereo_rtabmap_mapping.launch.py \
  left_camera_index:=6 \
  right_camera_index:=2 \
  width:=640 \
  height:=480 \
  fps:=15.0 \
  use_grab_retrieve:=true \
  calibration_file:=/home/loc_nguyen/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg/config/stereo_calibration.yaml \
  database_path:=/home/loc_nguyen/.ros/rtabmap_room_small_imu.db \
  delete_db_on_start:=false \
  approx_sync:=true \
  queue_size:=30 \
  sync_queue_size:=30 \
  stereo_baseline:=0.121628 \
  use_imu:=true imu_topic:=/imu/data wait_imu_to_init:=true \
  rtabmap_viz:=true \
  rviz:=false \
  2>&1 | tee '/home/loc_nguyen/Stereo_ROS2/runtime_logs/mapping_20260512_161951.log'
