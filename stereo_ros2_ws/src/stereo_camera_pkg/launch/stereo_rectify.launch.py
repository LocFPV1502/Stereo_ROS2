#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Launch file cho pipeline rectify (capture + rectify)
# Launch file for rectify pipeline (capture + rectify)

import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution

from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    package_name = "stereo_camera_pkg"
    package_share = FindPackageShare(package_name)

    # Đường dẫn mặc định tới file cấu hình phần cứng
    # Default path to hardware configuration file
    default_hardware_config = PathJoinSubstitution([
        package_share,
        "config",
        "hardware_config.yaml",
    ])

    # Đường dẫn mặc định tới file hiệu chỉnh
    # Default path to calibration file
    default_calibration_file = os.path.join(
        get_package_share_directory(package_name),
        "config",
        "stereo_calibration.yaml",
    )

    # Launch argument cho file cấu hình phần cứng
    # Launch argument for hardware configuration file
    hardware_config_arg = DeclareLaunchArgument(
        "hardware_config_file",
        default_value=default_hardware_config,
        description="Đường dẫn tới file cấu hình phần cứng | Path to hardware configuration file",
    )

    # Các launch argument cũ được giữ nguyên
    # Legacy launch arguments preserved
    left_camera_index = LaunchConfiguration("left_camera_index")
    right_camera_index = LaunchConfiguration("right_camera_index")
    width = LaunchConfiguration("width")
    height = LaunchConfiguration("height")
    fps = LaunchConfiguration("fps")
    use_grab_retrieve = LaunchConfiguration("use_grab_retrieve")
    calibration_file = LaunchConfiguration("calibration_file")
    sync_slop = LaunchConfiguration("sync_slop")

    return LaunchDescription(
        [
            hardware_config_arg,

            DeclareLaunchArgument(
                "left_camera_index",
                default_value="0",
                description="OpenCV index camera trái | Left camera OpenCV index",
            ),
            DeclareLaunchArgument(
                "right_camera_index",
                default_value="2",
                description="OpenCV index camera phải | Right camera OpenCV index",
            ),
            DeclareLaunchArgument(
                "width",
                default_value="640",
                description="Độ rộng khung hình | Camera capture width",
            ),
            DeclareLaunchArgument(
                "height",
                default_value="480",
                description="Độ cao khung hình | Camera capture height",
            ),
            DeclareLaunchArgument(
                "fps",
                default_value="30.0",
                description="FPS | Camera capture FPS",
            ),
            DeclareLaunchArgument(
                "calibration_file",
                default_value=default_calibration_file,
                description="Đường dẫn file hiệu chỉnh | Path to stereo calibration YAML file",
            ),
            DeclareLaunchArgument(
                "sync_slop",
                default_value="0.03",
                description="ApproximateTimeSynchronizer slop (giây) | ApproximateTimeSynchronizer slop in seconds",
            ),
            DeclareLaunchArgument(
                "use_grab_retrieve",
                default_value="true",
                description="Dùng grab/retrieve để đồng bộ frame | Use grab/retrieve for frame sync",
            ),

            Node(
                package=package_name,
                executable="stereo_capture_node",
                name="stereo_capture_node",
                output="screen",
                parameters=[
                    {
                        "left_camera_index": ParameterValue(
                            left_camera_index,
                            value_type=int,
                        ),
                        "right_camera_index": ParameterValue(
                            right_camera_index,
                            value_type=int,
                        ),
                        "width": ParameterValue(
                            width,
                            value_type=int,
                        ),
                        "height": ParameterValue(
                            height,
                            value_type=int,
                        ),
                        "fps": ParameterValue(
                            fps,
                            value_type=float,
                        ),
                        "calibration_file": calibration_file,
                    }
                ],
            ),

            Node(
                package=package_name,
                executable="stereo_rectify_node",
                name="stereo_rectify_node",
                output="screen",
                parameters=[
                    {
                        "calibration_file": calibration_file,
                        "sync_slop": ParameterValue(
                            sync_slop,
                            value_type=float,
                        ),
                    }
                ],
            ),
        ]
    )
