from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution

from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    left_camera_index = LaunchConfiguration("left_camera_index")
    right_camera_index = LaunchConfiguration("right_camera_index")
    width = LaunchConfiguration("width")
    height = LaunchConfiguration("height")
    fps = LaunchConfiguration("fps")
    calibration_file = LaunchConfiguration("calibration_file")
    sync_slop = LaunchConfiguration("sync_slop")

    num_disparities = LaunchConfiguration("num_disparities")
    block_size = LaunchConfiguration("block_size")
    min_depth = LaunchConfiguration("min_depth")
    max_depth = LaunchConfiguration("max_depth")

    stride = LaunchConfiguration("stride")
    use_color = LaunchConfiguration("use_color")
    max_points = LaunchConfiguration("max_points")

    default_calibration_file = PathJoinSubstitution(
        [
            FindPackageShare("stereo_camera_pkg"),
            "config",
            "stereo_calibration.yaml",
        ]
    )

    return LaunchDescription(
        [
            DeclareLaunchArgument("left_camera_index", default_value="6"),
            DeclareLaunchArgument("right_camera_index", default_value="2"),
            DeclareLaunchArgument("width", default_value="640"),
            DeclareLaunchArgument("height", default_value="480"),
            DeclareLaunchArgument("fps", default_value="30.0"),
            DeclareLaunchArgument("calibration_file", default_value=default_calibration_file),
            DeclareLaunchArgument("sync_slop", default_value="0.03"),

            DeclareLaunchArgument("num_disparities", default_value="96"),
            DeclareLaunchArgument("block_size", default_value="7"),
            DeclareLaunchArgument("min_depth", default_value="0.3"),
            DeclareLaunchArgument("max_depth", default_value="5.0"),

            DeclareLaunchArgument("stride", default_value="2"),
            DeclareLaunchArgument("use_color", default_value="true"),
            DeclareLaunchArgument("max_points", default_value="200000"),

            Node(
                package="stereo_camera_pkg",
                executable="stereo_capture_node",
                name="stereo_capture_node",
                output="screen",
                parameters=[
                    {
                        "left_camera_index": ParameterValue(left_camera_index, value_type=int),
                        "right_camera_index": ParameterValue(right_camera_index, value_type=int),
                        "width": ParameterValue(width, value_type=int),
                        "height": ParameterValue(height, value_type=int),
                        "fps": ParameterValue(fps, value_type=float),
                        "calibration_file": calibration_file,
                    }
                ],
            ),

            Node(
                package="stereo_camera_pkg",
                executable="stereo_rectify_node",
                name="stereo_rectify_node",
                output="screen",
                parameters=[
                    {
                        "calibration_file": calibration_file,
                        "sync_slop": ParameterValue(sync_slop, value_type=float),
                    }
                ],
            ),

            Node(
                package="stereo_camera_pkg",
                executable="stereo_disparity_node",
                name="stereo_disparity_node",
                output="screen",
                parameters=[
                    {
                        "num_disparities": ParameterValue(num_disparities, value_type=int),
                        "block_size": ParameterValue(block_size, value_type=int),
                        "min_depth": ParameterValue(min_depth, value_type=float),
                        "max_depth": ParameterValue(max_depth, value_type=float),
                        "sync_slop": ParameterValue(sync_slop, value_type=float),
                    }
                ],
            ),

            Node(
                package="stereo_camera_pkg",
                executable="stereo_pointcloud_node",
                name="stereo_pointcloud_node",
                output="screen",
                parameters=[
                    {
                        "calibration_file": calibration_file,
                        "depth_topic": "/stereo/depth",
                        "left_image_topic": "/stereo/left/image_rect",
                        "points_topic": "/stereo/points",
                        "sync_queue_size": 10,
                        "sync_slop": ParameterValue(sync_slop, value_type=float),
                        "min_depth": ParameterValue(min_depth, value_type=float),
                        "max_depth": ParameterValue(max_depth, value_type=float),
                        "stride": ParameterValue(stride, value_type=int),
                        "use_color": ParameterValue(use_color, value_type=bool),
                        "max_points": ParameterValue(max_points, value_type=int),
                    }
                ],
            ),
        ]
    )
