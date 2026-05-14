from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration

from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    left_camera_index_arg = DeclareLaunchArgument(
        "left_camera_index",
        default_value="0",
        description="OpenCV index for the left camera",
    )

    right_camera_index_arg = DeclareLaunchArgument(
        "right_camera_index",
        default_value="1",
        description="OpenCV index for the right camera",
    )

    width_arg = DeclareLaunchArgument(
        "width",
        default_value="640",
        description="Requested camera frame width",
    )

    height_arg = DeclareLaunchArgument(
        "height",
        default_value="480",
        description="Requested camera frame height",
    )

    fps_arg = DeclareLaunchArgument(
        "fps",
        default_value="30",
        description="Requested camera FPS",
    )

    frame_id_left_arg = DeclareLaunchArgument(
        "frame_id_left",
        default_value="left_camera_optical_frame",
        description="Frame ID for left image and left CameraInfo",
    )

    frame_id_right_arg = DeclareLaunchArgument(
        "frame_id_right",
        default_value="right_camera_optical_frame",
        description="Frame ID for right image and right CameraInfo",
    )

    calibration_file_arg = DeclareLaunchArgument(
        "calibration_file",
        default_value="config/stereo_calibration.yaml",
        description="Path to stereo calibration YAML file",
    )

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
            }
        ],
    )

    return LaunchDescription(
        [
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