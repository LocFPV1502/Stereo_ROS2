from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, DeclareLaunchArgument
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
import os
from ament_index_python.packages import get_package_share_directory

def generate_launch_description():
    stereo_pkg_dir = get_package_share_directory('stereo_camera_pkg')
    imu_pkg_dir = get_package_share_directory('imu_mpu6050_pkg')

    database_path = LaunchConfiguration('database_path')

    declare_db_path = DeclareLaunchArgument(
        'database_path',
        default_value=os.path.expanduser('~/.ros/rtabmap_poc_demo.db'),
        description='Đường dẫn lưu Database'
    )

    # 1. Khởi chạy IMU (không cần terminal riêng)
    imu_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(imu_pkg_dir, 'launch', 'imu.launch.py')),
        launch_arguments={
            'serial_port': '/dev/ttyUSB0',
            'baud_rate': '500000',
            'timestamp_mode': 'host'
        }.items()
    )

    # 2. Khởi chạy Stereo Camera + RTAB-Map
    stereo_mapping_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(stereo_pkg_dir, 'launch', 'stereo_rtabmap_mapping.launch.py')),
        launch_arguments={
            'database_path': database_path,
            'delete_db_on_start': 'true',
            'use_imu': 'true',
            'imu_topic': '/imu/data',
            'rtabmap_viz': 'true',
            'rviz': 'false',
            'fps': '15.0'
            # Đã gỡ bỏ EKF, RTAB-Map sẽ tự động phát TF Odom -> Base_link
        }.items()
    )

    return LaunchDescription([
        declare_db_path,
        imu_launch,
        stereo_mapping_launch
    ])
