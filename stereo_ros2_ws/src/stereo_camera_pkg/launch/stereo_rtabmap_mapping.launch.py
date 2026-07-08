#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Launch file cho RTAB-Map mapping mode (có IMU support)
# Launch file for RTAB-Map mapping mode (with IMU support)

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
    package_share = FindPackageShare(package_name)

    # Đường dẫn mặc định tới file cấu hình phần cứng
    # Default path to hardware configuration file
    default_hardware_config = PathJoinSubstitution([
        package_share,
        "config",
        "hardware_config.yaml",
    ])

    left_camera_index = LaunchConfiguration("left_camera_index")
    right_camera_index = LaunchConfiguration("right_camera_index")
    width = LaunchConfiguration("width")
    height = LaunchConfiguration("height")
    fps = LaunchConfiguration("fps")
    use_grab_retrieve = LaunchConfiguration("use_grab_retrieve")
    pixel_format = LaunchConfiguration("pixel_format")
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
        "-d",  # --delete_db_on_start
        " --Vis/MinInliers ", vis_min_inliers,
        " --Vis/MaxFeatures ", vis_max_features,
        " --Kp/MaxFeatures ", kp_max_features,
        " --RGBD/NeighborLinkRefining ", rgbd_neighbor_link_refining,
        " --RGBD/ProximityBySpace ", rgbd_proximity_by_space,
        " --RGBD/OptimizeMaxError ", rgbd_optimize_max_error,
        " --Reg/Strategy ", reg_strategy,
        " --Grid/FromDepth ", grid_from_depth,
        " --cloud_output_voxelized 0.03",  # voxelize display cloud → smooth viz
        " --Grid/RangeMax 4.0",            # ignore background >4m
        " --Stereo/MaxDisparity 512",      # allow closer objects (disp up to 512)
        " --Mem/RehearsalSimilarity 0.20", # stricter loop closure detection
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
                "pixel_format": pixel_format,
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
            # use_imu:=false -> imu_topic=/imu/unused (dummy, never empty so remap doesn't crash), wait_imu_to_init=false
            # use_imu:=true  -> imu_topic=/imu/data, wait_imu_to_init follows argument
            "imu_topic": PythonExpression([
                "'", imu_topic, "' if '", use_imu, "' == 'true' else '/imu/unused'"
            ]),
            "wait_imu_to_init": PythonExpression([
                "'", wait_imu_to_init, "' if '", use_imu, "' == 'true' else 'false'"
            ]),

            "rtabmap_args": rtabmap_args,
        }.items(),
    )

    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "hardware_config_file",
                default_value=default_hardware_config,
                description="Đường dẫn tới file cấu hình phần cứng | Path to hardware configuration file",
            ),

            DeclareLaunchArgument(
                "left_camera_index",
                default_value="0",
                description="OpenCV index camera trái | Left camera OpenCV index",
            ),
            DeclareLaunchArgument(
                "right_camera_index",
                default_value="4",
                description="OpenCV index camera phải | Right camera OpenCV index",
            ),
            DeclareLaunchArgument("width", default_value="640", description="Độ rộng | Width"),
            DeclareLaunchArgument("height", default_value="480", description="Độ cao | Height"),
            DeclareLaunchArgument("fps", default_value="15.0", description="FPS"),
            DeclareLaunchArgument(
                "use_grab_retrieve",
                default_value="true",
                description="Dùng grab/retrieve | Use grab/retrieve",
            ),
            DeclareLaunchArgument(
                "pixel_format",
                default_value="GREY",
                description="Pixel format: GREY, YUYV, MJPG | Pixel format: GREY, YUYV, MJPG",
            ),
            DeclareLaunchArgument(
                "calibration_file",
                default_value=default_calibration_file,
                description="File hiệu chỉnh | Calibration file",
            ),
            DeclareLaunchArgument(
                "sync_slop",
                default_value="0.12",
                description="Sync slop (giây) | Sync slop (seconds)",
            ),

            DeclareLaunchArgument("base_frame", default_value="base_link", description="Base frame"),
            DeclareLaunchArgument(
                "camera_frame",
                default_value="left_camera_optical_frame",
                description="Camera frame trái | Left camera frame",
            ),
            DeclareLaunchArgument(
                "right_camera_frame",
                default_value="right_camera_optical_frame",
                description="Camera frame phải | Right camera frame",
            ),

            DeclareLaunchArgument("camera_tf_x", default_value="0.0", description="Camera TF X"),
            DeclareLaunchArgument("camera_tf_y", default_value="0.0", description="Camera TF Y"),
            DeclareLaunchArgument("camera_tf_z", default_value="0.0", description="Camera TF Z"),
            DeclareLaunchArgument("camera_tf_roll", default_value="-1.57079632679", description="Camera TF roll"),
            DeclareLaunchArgument("camera_tf_pitch", default_value="0.0", description="Camera TF pitch"),
            DeclareLaunchArgument("camera_tf_yaw", default_value="-1.57079632679", description="Camera TF yaw"),
            DeclareLaunchArgument(
                "stereo_baseline",
                default_value="0.121628",
                description="Khoảng cách baseline stereo (m) | Stereo baseline distance (m)",
            ),

            DeclareLaunchArgument(
                "database_path",
                default_value=os.path.join(
                    os.path.expanduser("~"), ".ros", "rtabmap_stereo_mapping.db"
                ),
                description="Đường dẫn DB | Database path",
            ),
            DeclareLaunchArgument(
                "delete_db_on_start",
                default_value="true",
                description="Xóa DB khi khởi động | Delete DB on start",
            ),
            DeclareLaunchArgument("rtabmap_viz", default_value="true", description="Bật RTAB-Map viz | Enable RTAB-Map viz"),
            DeclareLaunchArgument("rviz", default_value="false", description="Bật RViz | Enable RViz"),
            DeclareLaunchArgument("approx_sync", default_value="true", description="Approx sync"),
            DeclareLaunchArgument("queue_size", default_value="30", description="Queue size"),
            DeclareLaunchArgument("sync_queue_size", default_value="30", description="Sync queue size"),

            DeclareLaunchArgument("vis_min_inliers", default_value="15", description="Vis min inliers"),
            DeclareLaunchArgument("vis_max_features", default_value="1000", description="Vis max features"),
            DeclareLaunchArgument("kp_max_features", default_value="1000", description="KP max features"),
            DeclareLaunchArgument("rgbd_neighbor_link_refining", default_value="true", description="Neighbor link refining"),
            DeclareLaunchArgument("rgbd_proximity_by_space", default_value="true", description="Proximity by space"),
            DeclareLaunchArgument("rgbd_optimize_max_error", default_value="3.0", description="Optimize max error"),
            DeclareLaunchArgument("reg_strategy", default_value="0", description="Registration strategy"),
            DeclareLaunchArgument("grid_from_depth", default_value="false", description="Grid from depth"),

            DeclareLaunchArgument("use_imu", default_value="false", description="Dùng IMU | Use IMU"),
            DeclareLaunchArgument("imu_topic", default_value="/imu/data", description="Chủ đề IMU | IMU topic"),
            DeclareLaunchArgument("wait_imu_to_init", default_value="true", description="Chờ IMU init | Wait for IMU init"),

            stereo_capture_node,
            stereo_rectify_node,
            base_to_camera_tf,
            left_to_right_camera_tf,
            rtabmap_launch,
        ]
    )
