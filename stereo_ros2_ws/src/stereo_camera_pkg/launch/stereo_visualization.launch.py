from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    pkg_share = FindPackageShare("stereo_camera_pkg")

    default_calibration_file = PathJoinSubstitution([
        pkg_share,
        "config",
        "stereo_calibration.yaml",
    ])

    default_rviz_config = PathJoinSubstitution([
        pkg_share,
        "rviz",
        "stereo_pointcloud.rviz",
    ])

    left_camera_index = LaunchConfiguration("left_camera_index")
    right_camera_index = LaunchConfiguration("right_camera_index")
    width = LaunchConfiguration("width")
    height = LaunchConfiguration("height")
    fps = LaunchConfiguration("fps")
    use_grab_retrieve = LaunchConfiguration("use_grab_retrieve")
    calibration_file = LaunchConfiguration("calibration_file")
    sync_slop = LaunchConfiguration("sync_slop")

    num_disparities = LaunchConfiguration("num_disparities")
    block_size = LaunchConfiguration("block_size")
    min_depth = LaunchConfiguration("min_depth")
    max_depth = LaunchConfiguration("max_depth")

    stride = LaunchConfiguration("stride")
    use_color = LaunchConfiguration("use_color")
    max_points = LaunchConfiguration("max_points")

    enable_rviz = LaunchConfiguration("enable_rviz")
    enable_debug_tf = LaunchConfiguration("enable_debug_tf")
    fixed_frame = LaunchConfiguration("fixed_frame")
    camera_frame = LaunchConfiguration("camera_frame")
    rviz_config = LaunchConfiguration("rviz_config")

    return LaunchDescription([
        DeclareLaunchArgument("left_camera_index", default_value="6"),
        DeclareLaunchArgument("right_camera_index", default_value="2"),
        DeclareLaunchArgument("width", default_value="640"),
        DeclareLaunchArgument("height", default_value="480"),
        DeclareLaunchArgument("fps", default_value="30.0"),
            DeclareLaunchArgument("use_grab_retrieve", default_value="true"),
        DeclareLaunchArgument("calibration_file", default_value=default_calibration_file),
        DeclareLaunchArgument("sync_slop", default_value="0.03"),

        DeclareLaunchArgument("num_disparities", default_value="96"),
        DeclareLaunchArgument("block_size", default_value="7"),
        DeclareLaunchArgument("min_depth", default_value="0.3"),
        DeclareLaunchArgument("max_depth", default_value="5.0"),

        DeclareLaunchArgument("stride", default_value="2"),
        DeclareLaunchArgument("use_color", default_value="true"),
        DeclareLaunchArgument("max_points", default_value="200000"),

        DeclareLaunchArgument("enable_rviz", default_value="true"),
        DeclareLaunchArgument("enable_debug_tf", default_value="true"),
        DeclareLaunchArgument("fixed_frame", default_value="map"),
        DeclareLaunchArgument("camera_frame", default_value="left_camera_optical_frame"),
        DeclareLaunchArgument("rviz_config", default_value=default_rviz_config),

        Node(
            package="stereo_camera_pkg",
            executable="stereo_capture_node",
            name="stereo_capture_node",
            output="screen",
            parameters=[{
                "left_camera_index": left_camera_index,
                "right_camera_index": right_camera_index,
                "width": width,
                "height": height,
                "fps": fps,
                "calibration_file": calibration_file,
            }],
        ),

        Node(
            package="stereo_camera_pkg",
            executable="stereo_rectify_node",
            name="stereo_rectify_node",
            output="screen",
            parameters=[{
                "calibration_file": calibration_file,
                "sync_slop": sync_slop,
            }],
        ),

        Node(
            package="stereo_camera_pkg",
            executable="stereo_disparity_node",
            name="stereo_disparity_node",
            output="screen",
            parameters=[{
                "calibration_file": calibration_file,
                "sync_slop": sync_slop,
                "num_disparities": num_disparities,
                "block_size": block_size,
                "min_depth": min_depth,
                "max_depth": max_depth,
            }],
        ),

        Node(
            package="stereo_camera_pkg",
            executable="stereo_pointcloud_node",
            name="stereo_pointcloud_node",
            output="screen",
            parameters=[{
                "calibration_file": calibration_file,
                "sync_slop": sync_slop,
                "stride": stride,
                "use_color": use_color,
                "max_points": max_points,
            }],
        ),

        Node(
            package="tf2_ros",
            executable="static_transform_publisher",
            name="debug_static_tf_map_to_left_camera",
            output="screen",
            condition=IfCondition(enable_debug_tf),
            arguments=[
                "0", "0", "0",
                "0", "0", "0",
                fixed_frame,
                camera_frame,
            ],
        ),

        Node(
            package="rviz2",
            executable="rviz2",
            name="rviz2",
            output="screen",
            condition=IfCondition(enable_rviz),
            arguments=["-d", rviz_config],
        ),
    ])
