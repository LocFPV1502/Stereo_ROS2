from glob import glob
import os

from setuptools import find_packages, setup

package_name = "stereo_camera_pkg"

setup(
    name=package_name,
    version="0.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        (os.path.join("share", package_name, "launch"), glob(os.path.join("launch", "*.launch.py"))),
        (os.path.join("share", package_name, "config"), glob(os.path.join("config", "*.yaml"))),
        (os.path.join("share", package_name, "rviz"), glob(os.path.join("rviz", "*.rviz"))),
        (os.path.join("share", package_name, "docs"), glob(os.path.join("docs", "*.md"))),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="loc_nguyen",
    maintainer_email="loc_nguyen@example.com",
    description="Stereo camera ROS2 mapping prototype package.",
    license="TODO: License declaration",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "stereo_capture_node = stereo_camera_pkg.stereo_capture_node:main",
            "stereo_rectify_node = stereo_camera_pkg.stereo_rectify_node:main",
            "stereo_disparity_node = stereo_camera_pkg.stereo_disparity_node:main",
            "stereo_pointcloud_node = stereo_camera_pkg.stereo_pointcloud_node:main",
        ],
    },
)

