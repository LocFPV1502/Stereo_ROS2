# stereo_camera_pkg

ROS 2 Humble stereo vision pipeline package.

## Configuration

### File cấu hình / Configuration files

| File | Mô tả / Description |
|------|---------------------|
| `config/hardware_config.yaml` | **Cấu hình phần cứng chính** — camera indices, IMU port/baudrate, GPU settings. Chỉnh file này để chuyển đổi giữa các platform (Jetson, RPi, QCS8550, PC). |
| `config/stereo_calibration.yaml` | Tham số hiệu chỉnh stereo (intrinsics, extrinsics, rectification maps). Sinh ra bởi `tools/calibrate_stereo.py`. |
| `config/params.yaml` | Tham chiếu tham số trung tâm cho tất cả nodes. Dùng để override khi cần. |
| `config/ekf_params.yaml` | Tham số EKF (robot_localization) cho fusion IMU + visual odometry. |

### hardware_config.yaml

File cấu hình phần cứng chính, bao gồm:

```yaml
camera:
  type: webcam                    # webcam | realsense | zed | custom
  left_index: 0                   # OpenCV index camera trái
  right_index: 2                  # OpenCV index camera phải
  downscale_factor: 1.0           # 0.5 / 0.75 / 1.0
  use_gpu: false
  qcs8550_gpu_mode: false

imu:
  type: mpu6050                   # mpu6050 | pixhawk
  port: /dev/ttyUSB0
  baudrate: 115200
```

**Cách sử dụng / Usage:**

```bash
# Dùng giá trị mặc định từ hardware_config.yaml
ros2 launch stereo_camera_pkg stereo_pointcloud.launch.py

# Override camera indices
ros2 launch stereo_camera_pkg stereo_pointcloud.launch.py \
  left_camera_index:=6 right_camera_index:=2

# Override IMU config
ros2 launch stereo_camera_pkg stereo_rtabmap_mapping.launch.py \
  use_imu:=true imu_topic:=/imu/data
```

### Camera indices

Mặc định: `left_index=0`, `right_index=2` (trong `hardware_config.yaml`).
Trên máy hiện tại, camera được enumerate là index `6` và `2`.

```bash
# Quét camera indices khả dụng
python3 tools/scan_cameras.py
```

### Calibration

```bash
# Chạy calibration
python3 tools/calibrate_stereo.py --left 6 --right 2 --output config/stereo_calibration.yaml
```

## Launch files

| Launch file | Mô tả / Description |
|-------------|---------------------|
| `capture.launch.py` | Chỉ capture 2 camera |
| `stereo_rectify.launch.py` | Capture + rectify |
| `stereo_depth.launch.py` | Capture + rectify + disparity |
| `stereo_pointcloud.launch.py` | Full pipeline → PointCloud2 |
| `stereo_visualization.launch.py` | Full pipeline + RViz2 |
| `stereo_rtabmap.launch.py` | Capture + rectify + RTAB-Map |
| `stereo_rtabmap_mapping.launch.py` | RTAB-Map mapping mode (IMU support) |
| `stereo_rtabmap_localization.launch.py` | RTAB-Map localization mode |
| `demo_poc_mapping.launch.py` | PoC demo: IMU + Stereo + RTAB-Map |

## Build

```bash
cd stereo_ros2_ws && colcon build --symlink-install
source install/setup.bash
```
