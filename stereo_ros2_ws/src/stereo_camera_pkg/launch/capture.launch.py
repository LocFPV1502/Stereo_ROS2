# Copyright (c) 2024 ros2_control development team
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction, LogInfo
from launch.conditions import IfCondition, UnlessCondition
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution, TextSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare
from launch.substitutions import LaunchConfiguration
from launch_ros.parameter_descriptions import ParameterValue
from pathlib import Path
import yaml
import os


def load_hardware_config(context, *args, **kwargs):
    """Load hardware config and set camera indices as launch configurations."""
    hardware_config_file = LaunchConfiguration("hardware_config_file").perform(context)
    
    # Default values
    left_index = 0
    right_index = 2
    
    # Try to load from hardware config file
    if hardware_config_file and os.path.exists(hardware_config_file):
        try:
            with open(hardware_config_file, 'r') as f:
                config = yaml.safe_load(f)
                if config and 'camera' in config:
                    left_index = config['camera'].get('left_index', left_index)
                    right_index = config['camera'].get('right_index', right_index)
        except Exception as e:
            pass  # Keep defaults if loading fails
    
    # Set the launch configurations
    context.launch_configurations['left_camera_index'] = str(left_index)
    context.launch_configurations['right_camera_index'] = str(right_index)
    
    return [
        LogInfo(msg=f"Loaded camera indices from {hardware_config_file}: left={left_index}, right={right_index}")
    ]


def generate_launch_description():
    package_share = FindPackageShare("stereo_camera_pkg")

    # Đường dẫn mặc định tới file cấu hình phần cứng
    # Default path to hardware configuration file
    default_hardware_config = PathJoinSubstitution([
        package_share,
        "config",
        "hardware_config.yaml",
    ])

    # Load hardware config để lấy giá trị mặc định cho camera indices
    # Load hardware config to get default values for camera indices
    hardware_config_arg = DeclareLaunchArgument(
        "hardware_config_file",
        default_value=default_hardware_config,
        description="Đường dẫn tới file cấu hình phần cứng (hardware_config.yaml) | Path to hardware configuration file",
    )

    # Các launch argument cũ được giữ nguyên, default_value sẽ được override bởi OpaqueFunction
    # Legacy launch arguments preserved, default_value will be overridden by OpaqueFunction
    left_camera_index_arg = DeclareLaunchArgument(
        "left_camera_index",
        default_value="0",  # Will be overridden by load_hardware_config
        description="OpenCV index cho camera trái | OpenCV index for the left camera",
    )

    right_camera_index_arg = DeclareLaunchArgument(
        "right_camera_index",
        default_value="2",  # Will be overridden by load_hardware_config
        description="OpenCV index cho camera phải | OpenCV index for the right camera",
    )

    width_arg = DeclareLaunchArgument(
        "width",
        default_value="640",
        description="Độ rộng khung hình yêu cầu | Requested camera frame width",
    )

    height_arg = DeclareLaunchArgument(
        "height",
        default_value="480",
        description="Độ cao khung hình yêu cầu | Requested camera frame height",
    )

    fps_arg = DeclareLaunchArgument(
        "fps",
        default_value="30.0",
        description="FPS yêu cầu | Requested camera FPS",
    )

    frame_id_left_arg = DeclareLaunchArgument(
        "frame_id_left",
        default_value="left_camera_optical_frame",
        description="Frame ID cho ảnh trái và CameraInfo trái | Frame ID for left image and left CameraInfo",
    )

    frame_id_right_arg = DeclareLaunchArgument(
        "frame_id_right",
        default_value="right_camera_optical_frame",
        description="Frame ID cho ảnh phải và CameraInfo phải | Frame ID for right image and right CameraInfo",
    )

    calibration_file_arg = DeclareLaunchArgument(
        "calibration_file",
        default_value="config/stereo_calibration.yaml",
        description="Đường dẫn tới file hiệu chỉnh stereo | Path to stereo calibration YAML file",
    )

    # Opaque function to load hardware config and set camera indices
    load_hardware_config_opaque = OpaqueFunction(function=load_hardware_config)

    # Truyền tham số phần cứng từ hardware_config vào node
    # Pass hardware parameters from hardware_config to node
    stereo_capture_node = Node(
        package="stereo_camera_pkg",
        executable="stereo_capture_node",
        name="stereo_capture_node",
        output="screen",
        emulate_tty=True,
        parameters=[
            {
                "left_camera_index": ParameterValue(
                    LaunchConfiguration("left_camera_index"),
                    value_type=int,
                ),
                "right_camera_index": ParameterValue(
                    LaunchConfiguration("right_camera_index"),
                    value_type=int,
                ),
                "width": ParameterValue(
                    LaunchConfiguration("width"),
                    value_type=int,
                ),
                "height": ParameterValue(
                    LaunchConfiguration("height"),
                    value_type=int,
                ),
                "fps": ParameterValue(
                    LaunchConfiguration("fps"),
                    value_type=float,
                ),
                "frame_id_left": LaunchConfiguration("frame_id_left"),
                "frame_id_right": LaunchConfiguration("frame_id_right"),
                "calibration_file": LaunchConfiguration("calibration_file"),
                "use_grab_retrieve": True,
            }
        ],
    )

    return LaunchDescription(
        [
            hardware_config_arg,
            load_hardware_config_opaque,  # This must come before the args that use its values
            left_camera_index_arg,
            right_camera_index_arg,
            width_arg,
            height_arg,
            fps_arg,
            frame_id_left_arg,
            frame_id_right_arg,
            calibration_file_arg,
            stereo_capture_node,
        ]
    )
