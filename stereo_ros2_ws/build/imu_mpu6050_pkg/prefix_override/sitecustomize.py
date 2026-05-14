import sys
if sys.prefix == '/usr':
    sys.real_prefix = sys.prefix
    sys.prefix = sys.exec_prefix = '/home/loc_nguyen/Stereo_ROS2/stereo_ros2_ws/install/imu_mpu6050_pkg'
