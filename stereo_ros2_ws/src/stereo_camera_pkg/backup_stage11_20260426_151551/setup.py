import os
from glob import glob
from setuptools import setup

package_name = 'stereo_camera_pkg'

setup(
    name=package_name,
    version='0.0.0',
    packages=[package_name],
    data_files=[
        
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
        (os.path.join('share', package_name, 'rviz'), glob('rviz/*.rviz')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='loc_nguyen',
    maintainer_email='loc_nguyen@example.com',
    description='Stereo camera ROS2 prototype',
    license='TODO',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'stereo_capture_node = stereo_camera_pkg.stereo_capture_node:main',
            'stereo_rectify_node = stereo_camera_pkg.stereo_rectify_node:main',
            'stereo_disparity_node = stereo_camera_pkg.stereo_disparity_node:main',
            'stereo_pointcloud_node = stereo_camera_pkg.stereo_pointcloud_node:main',
        ],
    },
)