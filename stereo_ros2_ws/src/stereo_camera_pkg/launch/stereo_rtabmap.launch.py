#!/usr/bin/env python3

import os

from ament_index_python.packages import get_package_share_directory

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution, PythonExpression
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    pkg_share = get_package_share_directory('stereo_camera_pkg')

    default_calibration_file = os.path.join(
        pkg_share,
        'config',
        'stereo_calibration.yaml'
    )

    # Camera args
    left_camera_index = LaunchConfiguration('left_camera_index')
    right_camera_index = LaunchConfiguration('right_camera_index')
    width = LaunchConfiguration('width')
    height = LaunchConfiguration('height')
    fps = LaunchConfiguration('fps')
    calibration_file = LaunchConfiguration('calibration_file')
    sync_slop = LaunchConfiguration('sync_slop')

    # Frame / TF args
    base_frame = LaunchConfiguration('base_frame')
    camera_frame = LaunchConfiguration('camera_frame')
    enable_camera_tf = LaunchConfiguration('enable_camera_tf')

    camera_tf_x = LaunchConfiguration('camera_tf_x')
    camera_tf_y = LaunchConfiguration('camera_tf_y')
    camera_tf_z = LaunchConfiguration('camera_tf_z')
    camera_tf_roll = LaunchConfiguration('camera_tf_roll')
    camera_tf_pitch = LaunchConfiguration('camera_tf_pitch')
    camera_tf_yaw = LaunchConfiguration('camera_tf_yaw')

    # RTAB-Map args
    rtabmap_viz = LaunchConfiguration('rtabmap_viz')
    rviz = LaunchConfiguration('rviz')
    delete_db_on_start = LaunchConfiguration('delete_db_on_start')
    approx_sync = LaunchConfiguration('approx_sync')
    queue_size = LaunchConfiguration('queue_size')
    sync_queue_size = LaunchConfiguration('sync_queue_size')
    database_path = LaunchConfiguration('database_path')

    rtabmap_args = PythonExpression([
        "'--delete_db_on_start' if '",
        delete_db_on_start,
        "'.lower() == 'true' else ''"
    ])

    stereo_capture_node = Node(
        package='stereo_camera_pkg',
        executable='stereo_capture_node',
        name='stereo_capture_node',
        output='screen',
        parameters=[{
            'left_camera_index': left_camera_index,
            'right_camera_index': right_camera_index,
            'width': width,
            'height': height,
            'fps': fps,
            'calibration_file': calibration_file,
        }]
    )

    stereo_rectify_node = Node(
        package='stereo_camera_pkg',
        executable='stereo_rectify_node',
        name='stereo_rectify_node',
        output='screen',
        parameters=[{
            'calibration_file': calibration_file,
            'sync_slop': sync_slop,
        }]
    )

    # TF tạm:
    # base_link -> left_camera_optical_frame
    camera_static_tf_node = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        name='base_to_left_camera_optical_tf',
        output='screen',
        condition=IfCondition(enable_camera_tf),
        arguments=[
            '--x', camera_tf_x,
            '--y', camera_tf_y,
            '--z', camera_tf_z,
            '--roll', camera_tf_roll,
            '--pitch', camera_tf_pitch,
            '--yaw', camera_tf_yaw,
            '--frame-id', base_frame,
            '--child-frame-id', camera_frame,
        ]
    )

    rtabmap_launch_file = PathJoinSubstitution([
        FindPackageShare('rtabmap_launch'),
        'launch',
        'rtabmap.launch.py'
    ])

    rtabmap = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(rtabmap_launch_file),
        launch_arguments={
            # Mode
            'stereo': 'true',

            # Frame IDs: tuyệt đối KHÔNG có dấu "/" ở đầu
            'frame_id': base_frame,
            'map_frame_id': 'map',
            'odom_frame_id': 'odom',

            # Stereo input topics
            'left_image_topic': '/stereo/left/image_rect',
            'right_image_topic': '/stereo/right/image_rect',
            'left_camera_info_topic': '/stereo/left/camera_info',
            'right_camera_info_topic': '/stereo/right/camera_info',

            # Odom topic.
            # Dùng "odom" để tránh bị nhầm thành frame "/odom".
            # Trong namespace root, topic này vẫn tương ứng /odom.
            'odom_topic': 'odom',

            # Sync
            'approx_sync': approx_sync,
            'queue_size': queue_size,
            'sync_queue_size': sync_queue_size,
            'topic_queue_size': queue_size,

            # Visualization
            'rtabmap_viz': rtabmap_viz,
            'rviz': rviz,

            # Database
            'database_path': database_path,
            'rtabmap_args': rtabmap_args,
        }.items()
    )

    return LaunchDescription([
        DeclareLaunchArgument('left_camera_index', default_value='6'),
        DeclareLaunchArgument('right_camera_index', default_value='2'),
        DeclareLaunchArgument('width', default_value='640'),
        DeclareLaunchArgument('height', default_value='480'),
        DeclareLaunchArgument('fps', default_value='30.0'),
        DeclareLaunchArgument('calibration_file', default_value=default_calibration_file),
        DeclareLaunchArgument('sync_slop', default_value='0.03'),

        DeclareLaunchArgument('base_frame', default_value='base_link'),
        DeclareLaunchArgument('camera_frame', default_value='left_camera_optical_frame'),
        DeclareLaunchArgument('enable_camera_tf', default_value='true'),

        DeclareLaunchArgument('camera_tf_x', default_value='0.0'),
        DeclareLaunchArgument('camera_tf_y', default_value='0.0'),
        DeclareLaunchArgument('camera_tf_z', default_value='0.0'),
        DeclareLaunchArgument('camera_tf_roll', default_value='-1.57079632679'),
        DeclareLaunchArgument('camera_tf_pitch', default_value='0.0'),
        DeclareLaunchArgument('camera_tf_yaw', default_value='-1.57079632679'),

        DeclareLaunchArgument('rtabmap_viz', default_value='true'),
        DeclareLaunchArgument('rviz', default_value='false'),
        DeclareLaunchArgument('delete_db_on_start', default_value='true'),
        DeclareLaunchArgument('approx_sync', default_value='true'),
        DeclareLaunchArgument('queue_size', default_value='10'),
        DeclareLaunchArgument('sync_queue_size', default_value='10'),
        DeclareLaunchArgument('database_path', default_value='~/.ros/rtabmap_stereo.db'),

        stereo_capture_node,
        stereo_rectify_node,
        camera_static_tf_node,
        rtabmap,
    ])
