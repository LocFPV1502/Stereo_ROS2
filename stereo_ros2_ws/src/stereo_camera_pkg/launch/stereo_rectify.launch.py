#!/usr/bin/env python3

import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration

from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    package_name = "stereo_camera_pkg"

    default_calibration_file = os.path.join(
        get_package_share_directory(package_name),
        "config",
        "stereo_calibration.yaml",
    )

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
            DeclareLaunchArgument(
                "left_camera_index",
                default_value="6",
                description="Left camera OpenCV index",
            ),
            DeclareLaunchArgument(
                "right_camera_index",
                default_value="2",
                description="Right camera OpenCV index",
            ),
            DeclareLaunchArgument(
                "width",
                default_value="640",
                description="Camera capture width",
            ),
            DeclareLaunchArgument(
                "height",
                default_value="480",
                description="Camera capture height",
            ),
            DeclareLaunchArgument(
                "fps",
                default_value="30.0",
                description="Camera capture FPS",
            ),
            DeclareLaunchArgument(
                "calibration_file",
                default_value=default_calibration_file,
                description="Path to stereo calibration YAML file",
            ),
            DeclareLaunchArgument(
                "sync_slop",
                default_value="0.03",
                description="ApproximateTimeSynchronizer slop in seconds",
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
