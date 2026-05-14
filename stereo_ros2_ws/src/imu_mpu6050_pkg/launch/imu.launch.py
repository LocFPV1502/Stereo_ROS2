from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    pkg_share = FindPackageShare("imu_mpu6050_pkg")

    config_file = LaunchConfiguration("config_file")
    serial_port = LaunchConfiguration("serial_port")
    baud_rate = LaunchConfiguration("baud_rate")
    frame_id = LaunchConfiguration("frame_id")
    raw_topic = LaunchConfiguration("raw_topic")
    filtered_topic = LaunchConfiguration("filtered_topic")
    timestamp_mode = LaunchConfiguration("timestamp_mode")

    base_frame = LaunchConfiguration("base_frame")
    imu_x = LaunchConfiguration("imu_x")
    imu_y = LaunchConfiguration("imu_y")
    imu_z = LaunchConfiguration("imu_z")
    imu_roll = LaunchConfiguration("imu_roll")
    imu_pitch = LaunchConfiguration("imu_pitch")
    imu_yaw = LaunchConfiguration("imu_yaw")

    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "config_file",
                default_value=PathJoinSubstitution(
                    [pkg_share, "config", "imu_params.yaml"]
                ),
            ),
            DeclareLaunchArgument("serial_port", default_value="/dev/ttyUSB0"),
            DeclareLaunchArgument("baud_rate", default_value="500000"),
            DeclareLaunchArgument("frame_id", default_value="imu_link"),
            DeclareLaunchArgument("raw_topic", default_value="/imu/data_raw"),
            DeclareLaunchArgument("filtered_topic", default_value="/imu/data"),
            DeclareLaunchArgument(
                "timestamp_mode",
                default_value="host",
                description="host or device_sync",
            ),
            DeclareLaunchArgument("base_frame", default_value="base_link"),
            DeclareLaunchArgument("imu_x", default_value="0.0"),
            DeclareLaunchArgument("imu_y", default_value="0.0"),
            DeclareLaunchArgument("imu_z", default_value="0.0"),
            DeclareLaunchArgument("imu_roll", default_value="0.0"),
            DeclareLaunchArgument("imu_pitch", default_value="0.0"),
            DeclareLaunchArgument("imu_yaw", default_value="0.0"),

            Node(
                package="imu_mpu6050_pkg",
                executable="imu_serial_node",
                name="imu_serial_node",
                output="screen",
                parameters=[
                    config_file,
                    {
                        "serial_port": serial_port,
                        "baud_rate": ParameterValue(baud_rate, value_type=int),
                        "frame_id": frame_id,
                        "publish_topic": raw_topic,
                        "timestamp_mode": timestamp_mode,
                    },
                ],
            ),

            Node(
                package="imu_filter_madgwick",
                executable="imu_filter_madgwick_node",
                name="imu_filter_madgwick",
                output="screen",
                parameters=[
                    {
                        "use_mag": False,
                        "publish_tf": False,
                        "world_frame": "enu",
                    }
                ],
                remappings=[
                    ("imu/data_raw", raw_topic),
                    ("imu/data", filtered_topic),
                ],
            ),

            # ROS2 Humble static_transform_publisher old-style args:
            # x y z yaw pitch roll parent child
            # Defaults are all zero, so roll/pitch/yaw order does not matter until you tune it.
            Node(
                package="tf2_ros",
                executable="static_transform_publisher",
                name="static_tf_base_to_imu",
                output="screen",
                arguments=[
                    imu_x,
                    imu_y,
                    imu_z,
                    imu_yaw,
                    imu_pitch,
                    imu_roll,
                    base_frame,
                    frame_id,
                ],
            ),
        ]
    )
