#!/usr/bin/env python3

import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution, PythonExpression
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    package_name = "stereo_camera_pkg"

    left_camera_index = LaunchConfiguration("left_camera_index")
    right_camera_index = LaunchConfiguration("right_camera_index")
    width = LaunchConfiguration("width")
    height = LaunchConfiguration("height")
    fps = LaunchConfiguration("fps")
    use_grab_retrieve = LaunchConfiguration("use_grab_retrieve")
    calibration_file = LaunchConfiguration("calibration_file")
    sync_slop = LaunchConfiguration("sync_slop")

    base_frame = LaunchConfiguration("base_frame")
    camera_frame = LaunchConfiguration("camera_frame")
    right_camera_frame = LaunchConfiguration("right_camera_frame")

    camera_tf_x = LaunchConfiguration("camera_tf_x")
    camera_tf_y = LaunchConfiguration("camera_tf_y")
    camera_tf_z = LaunchConfiguration("camera_tf_z")
    camera_tf_roll = LaunchConfiguration("camera_tf_roll")
    camera_tf_pitch = LaunchConfiguration("camera_tf_pitch")
    camera_tf_yaw = LaunchConfiguration("camera_tf_yaw")
    stereo_baseline = LaunchConfiguration("stereo_baseline")

    database_path = LaunchConfiguration("database_path")
    delete_db_on_start = LaunchConfiguration("delete_db_on_start")
    rtabmap_viz = LaunchConfiguration("rtabmap_viz")
    rviz = LaunchConfiguration("rviz")
    approx_sync = LaunchConfiguration("approx_sync")
    queue_size = LaunchConfiguration("queue_size")
    sync_queue_size = LaunchConfiguration("sync_queue_size")

    vis_min_inliers = LaunchConfiguration("vis_min_inliers")
    vis_max_features = LaunchConfiguration("vis_max_features")
    kp_max_features = LaunchConfiguration("kp_max_features")
    rgbd_neighbor_link_refining = LaunchConfiguration("rgbd_neighbor_link_refining")
    rgbd_proximity_by_space = LaunchConfiguration("rgbd_proximity_by_space")
    rgbd_optimize_max_error = LaunchConfiguration("rgbd_optimize_max_error")
    reg_strategy = LaunchConfiguration("reg_strategy")
    grid_from_depth = LaunchConfiguration("grid_from_depth")

    use_imu = LaunchConfiguration("use_imu")
    imu_topic = LaunchConfiguration("imu_topic")
    wait_imu_to_init = LaunchConfiguration("wait_imu_to_init")

    default_calibration_file = PathJoinSubstitution(
        [FindPackageShare(package_name), "config", "stereo_calibration.yaml"]
    )

    rtabmap_args = [
        "--Vis/MinInliers ", vis_min_inliers,
        " --Vis/MaxFeatures ", vis_max_features,
        " --Kp/MaxFeatures ", kp_max_features,
        " --RGBD/NeighborLinkRefining ", rgbd_neighbor_link_refining,
        " --RGBD/ProximityBySpace ", rgbd_proximity_by_space,
        " --RGBD/OptimizeMaxError ", rgbd_optimize_max_error,
        " --Reg/Strategy ", reg_strategy,
        " --Grid/FromDepth ", grid_from_depth,
    ]

    stereo_capture_node = Node(
        package=package_name,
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
                "use_grab_retrieve": ParameterValue(use_grab_retrieve, value_type=bool),
                "calibration_file": calibration_file,
            }
        ],
    )

    stereo_rectify_node = Node(
        package=package_name,
        executable="stereo_rectify_node",
        name="stereo_rectify_node",
        output="screen",
        parameters=[
            {
                "calibration_file": calibration_file,
                "sync_slop": ParameterValue(sync_slop, value_type=float),
                "sync_queue_size": ParameterValue(sync_queue_size, value_type=int),
            }
        ],
    )

    base_to_camera_tf = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        name="base_to_left_camera_optical_tf",
        output="screen",
        arguments=[
            camera_tf_x,
            camera_tf_y,
            camera_tf_z,
            camera_tf_yaw,
            camera_tf_pitch,
            camera_tf_roll,
            base_frame,
            camera_frame,
        ],
    )

    left_to_right_camera_tf = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        name="left_to_right_camera_optical_tf",
        output="screen",
        arguments=[
            stereo_baseline,
            "0.0",
            "0.0",
            "0.0",
            "0.0",
            "0.0",
            camera_frame,
            right_camera_frame,
        ],
    )

    rtabmap_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            PathJoinSubstitution(
                [FindPackageShare("rtabmap_launch"), "launch", "rtabmap.launch.py"]
            )
        ),
        launch_arguments={
            "stereo": "true",
            "frame_id": base_frame,
            "map_frame_id": "map",
            "odom_frame_id": "odom",
            "odom_topic": "odom",
            "left_image_topic": "/stereo/left/image_rect",
            "right_image_topic": "/stereo/right/image_rect",
            "left_camera_info_topic": "/stereo/left/camera_info",
            "right_camera_info_topic": "/stereo/right/camera_info",
            "database_path": database_path,
            "delete_db_on_start": delete_db_on_start,
            "rtabmap_viz": rtabmap_viz,
            "rviz": rviz,
            "approx_sync": approx_sync,
            "approx_sync_max_interval": sync_slop,
            "queue_size": queue_size,
            "sync_queue_size": sync_queue_size,
            "visual_odometry": "true",

            # IMU support:
            # use_imu:=false -> imu_topic is empty, wait_imu_to_init is false
            # use_imu:=true  -> imu_topic=/imu/data, wait_imu_to_init follows argument
            "imu_topic": PythonExpression([
                "'", imu_topic, "' if '", use_imu, "' == 'true' else ''"
            ]),
            "wait_imu_to_init": PythonExpression([
                "'", wait_imu_to_init, "' if '", use_imu, "' == 'true' else 'false'"
            ]),

            "rtabmap_args": rtabmap_args,
        }.items(),
    )

    return LaunchDescription(
        [
            DeclareLaunchArgument("left_camera_index", default_value="6"),
            DeclareLaunchArgument("right_camera_index", default_value="2"),
            DeclareLaunchArgument("width", default_value="640"),
            DeclareLaunchArgument("height", default_value="480"),
            DeclareLaunchArgument("fps", default_value="15.0"),
            DeclareLaunchArgument("use_grab_retrieve", default_value="true"),
            DeclareLaunchArgument("calibration_file", default_value=default_calibration_file),
            DeclareLaunchArgument("sync_slop", default_value="0.05"),

            DeclareLaunchArgument("base_frame", default_value="base_link"),
            DeclareLaunchArgument("camera_frame", default_value="left_camera_optical_frame"),
            DeclareLaunchArgument("right_camera_frame", default_value="right_camera_optical_frame"),

            DeclareLaunchArgument("camera_tf_x", default_value="0.0"),
            DeclareLaunchArgument("camera_tf_y", default_value="0.0"),
            DeclareLaunchArgument("camera_tf_z", default_value="0.0"),
            DeclareLaunchArgument("camera_tf_roll", default_value="-1.57079632679"),
            DeclareLaunchArgument("camera_tf_pitch", default_value="0.0"),
            DeclareLaunchArgument("camera_tf_yaw", default_value="-1.57079632679"),
            DeclareLaunchArgument("stereo_baseline", default_value="0.121628"),

            DeclareLaunchArgument(
                "database_path",
                default_value=os.path.join(
                    os.path.expanduser("~"), ".ros", "rtabmap_stereo_mapping.db"
                ),
            ),
            DeclareLaunchArgument("delete_db_on_start", default_value="true"),
            DeclareLaunchArgument("rtabmap_viz", default_value="true"),
            DeclareLaunchArgument("rviz", default_value="false"),
            DeclareLaunchArgument("approx_sync", default_value="true"),
            DeclareLaunchArgument("queue_size", default_value="30"),
            DeclareLaunchArgument("sync_queue_size", default_value="30"),

            DeclareLaunchArgument("vis_min_inliers", default_value="15"),
            DeclareLaunchArgument("vis_max_features", default_value="1000"),
            DeclareLaunchArgument("kp_max_features", default_value="1000"),
            DeclareLaunchArgument("rgbd_neighbor_link_refining", default_value="true"),
            DeclareLaunchArgument("rgbd_proximity_by_space", default_value="true"),
            DeclareLaunchArgument("rgbd_optimize_max_error", default_value="3.0"),
            DeclareLaunchArgument("reg_strategy", default_value="0"),
            DeclareLaunchArgument("grid_from_depth", default_value="false"),

            DeclareLaunchArgument("use_imu", default_value="false"),
            DeclareLaunchArgument("imu_topic", default_value="/imu/data"),
            DeclareLaunchArgument("wait_imu_to_init", default_value="true"),

            stereo_capture_node,
            stereo_rectify_node,
            base_to_camera_tf,
            left_to_right_camera_tf,
            rtabmap_launch,
        ]
    )
