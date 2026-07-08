# Stereo_ROS2 — Agent Guide

ROS 2 Humble stereo vision pipeline: capture → rectify → SGBM disparity → depth → PointCloud2. Optionally → RTAB-Map SLAM + IMU (MPU6050).

## Repository structure

```
Stereo_ROS2/
├── stereo_ros2_ws/src/
│   ├── stereo_camera_pkg/       # 4 Python nodes (capture, rectify, disparity, pointcloud)
│   └── imu_mpu6050_pkg/         # 1 Python node + Madgwick filter launch
├── scripts/run_stereo_product.sh    # PRODUCTION ENTRYPOINT — tmux orchestration
├── stereo_ros2_ws/run_poc_demo.sh   # One-shot PoC demo (mapping → export → Open3D mesh)
├── open3d_venv/                 # Python venv with Open3D for post-processing tools
├── exports/                     # Output PLY point clouds, meshes, reference images
├── reports/                     # Auto-generated processing reports (Markdown)
└── runtime_logs/                # Auto-generated runtime logs (from run_stereo_product.sh)
```

## 2 ROS 2 packages, 5 nodes total

| Package | Executable | Node name |
|---------|-----------|-----------|
| `stereo_camera_pkg` | `stereo_capture_node` | Opens 2 USB cameras via cv2.VideoCapture, publishes raw + CameraInfo |
| | `stereo_rectify_node` | cv2.remap with maps from calibration. Uses ThreadPoolExecutor(2) + MultiThreadedExecutor(4) |
| | `stereo_disparity_node` | cv2.StereoSGBM_create(mode=SGBM_3WAY). Computes depth = fx*baseline/disparity |
| | `stereo_pointcloud_node` | Back-projection: x=(u-cx)*z/fx. Publishes PointCloud2 with optional RGB |
| `imu_mpu6050_pkg` | `imu_serial_node` | Binary protocol parser (AA 55 sync, 20-byte packets). Threaded serial reader |

Launch files: `stereo_rectify`, `stereo_depth`, `stereo_pointcloud`, `stereo_visualization`, `stereo_rtabmap`, `stereo_rtabmap_mapping`, `stereo_rtabmap_localization`, `demo_poc_mapping`, `capture`, `imu`.

## Pipeline topics

```
/stereo/left/image_raw + camera_info      ← stereo_capture_node
/stereo/right/image_raw + camera_info     ← stereo_capture_node
/stereo/left/image_rect                    ← stereo_rectify_node
/stereo/right/image_rect                   ← stereo_rectify_node
/stereo/disparity (32FC1)                  ← stereo_disparity_node
/stereo/depth (32FC1)                      ← stereo_disparity_node
/stereo/disparity_vis (mono8)             ← stereo_disparity_node
/stereo/points (PointCloud2)              ← stereo_pointcloud_node
/imu/data_raw → /imu/data                 ← imu_serial_node → imu_filter_madgwick
```

## Commands

### Build
```bash
cd stereo_ros2_ws && colcon build
source install/setup.bash
```

### Run (production — tmux orchestration)
```bash
./scripts/run_stereo_product.sh run       # IMU + RTAB-Map mapping
./scripts/run_stereo_product.sh fresh     # Same, delete old DB
./scripts/run_stereo_product.sh localization  # Localization mode
./scripts/run_stereo_product.sh no-imu    # Mapping without IMU
./scripts/run_stereo_product.sh imu       # IMU only (current terminal)
./scripts/run_stereo_product.sh mapping-only  # Mapping only (current terminal)
./scripts/run_stereo_product.sh attach    # Attach tmux session
./scripts/run_stereo_product.sh check     # Verify paths + deps
./scripts/run_stereo_product.sh mesh      # Open3D clean → Poisson mesh
```

### Run (direct ROS 2 launch)
```bash
# Full pipeline to point cloud:
ros2 launch stereo_camera_pkg stereo_pointcloud.launch.py
# With RViz:
ros2 launch stereo_camera_pkg stereo_visualization.launch.py
# Just rectification:
ros2 launch stereo_camera_pkg stereo_rectify.launch.py
# Just capture:
ros2 launch stereo_camera_pkg capture.launch.py
```

### PoC demo (one-shot mapping → export → mesh)
```bash
cd stereo_ros2_ws && bash run_poc_demo.sh
```

### Debug / diagnostic tools
```bash
python3 tools/scan_cameras.py            # Detect working camera indices
python3 tools/calibrate_stereo.py ...    # Calibrate stereo pair
python3 tools/check_ros_rectification.py # Visualize rectification quality
python3 tools/check_ros_disparity_depth.py
python3 tools/check_ros_pointcloud.py
python3 tools/check_tf_frames.py
python3 tools/check_imu_stream.py
python3 tools/save_pointcloud2_to_ply.py
python3 tools/save_stereo_pairs.py       # Save image pairs from live stream
```

### Open3D post-processing tools (uses `open3d_venv/bin/python`)
```bash
./open3d_venv/bin/python tools/open3d_clean_pointcloud.py --input in.ply --output out.ply --voxel-size 0.03
./open3d_venv/bin/python tools/open3d_mesh_reconstruct.py --input in.ply --output mesh.ply --method poisson --poisson-depth 8
./open3d_venv/bin/python tools/open3d_viewer.py --file model.ply
```

## Critical configuration

### Camera indices (HARDCODED — machine-specific)
- **Left**: index `6`, **Right**: index `2` (default in all launch files)
- This is NOT typical 0/1. These depend on USB enumeration order.
- Run `python3 tools/scan_cameras.py` to detect actual indices.

### Calibration file: `config/stereo_calibration.yaml`
- Resolution: 640×480
- Approx focal length: ~473-508 px
- **Baseline: 0.121628 m** (~12.16 cm) — hardcoded in multiple places
- `P2[0,3]` = -61.79 (≈ -fx * baseline)
- Stereo RMS: 0.46 px

### SGBM parameters (in `stereo_disparity_node.py`)
- `num_disparities` **must be multiple of 16** (auto-fixed in sanitize function)
- `block_size` **must be odd, ≥3** (auto-fixed in sanitize function)
- Default: num_disparities=96, block_size=7 → ~15 FPS on 640×480
- Depth range: 0.3–5.0 m (clipped)

### Frame IDs
- Left: `left_camera_optical_frame`
- Right: `right_camera_optical_frame`
- IMU: `imu_link`
- Base: `base_link`
- Camera TF from base: roll=-90°, yaw=-90° (camera faces forward)
- Baseline TF: 0.121628 m on x-axis from left→right

## Architecture notes

- All nodes are **Python**, published as `ament_python` packages
- Stereo sync uses `message_filters.ApproximateTimeSynchronizer` (slop=0.03s default)
- Rectify node uses **concurrent.futures.ThreadPoolExecutor(2)** for parallel left/right remap
- IMU binary protocol: `AA 55` sync, payload = struct `<IhhhhhhB` (t_us + 6 axes + seq) + checksum
- RTAB-Map is integrated via `IncludeLaunchDescription` from `rtabmap_launch` — not built from source here
- No composition (`component_container`) — every node is a separate process
- No `image_transport` — raw Image messages only
- No Dockerfile, no systemd unit, no pre-commit hooks, no CI workflows

## Conventions

- Python nodes use `rclpy.spin(node)` (rectify node uses `MultiThreadedExecutor(4)`)
- Parameters are declared with `declare_parameter` and typed with `ParameterValue` in launch files
- Launch files expose most settings as `LaunchConfiguration` arguments
- YAML calibration supports both plain list and `!!opencv-matrix` dict format
- Logging goes to `runtime_logs/` (via tee in production scripts) AND stdout
- Point cloud stride=2 reduces resolution 4x (default 640×480 → ~76k points)
- No pytest tests exist beyond boilerplate copyright/flake8/pep257 stubs

## Gotchas

- Building without `colcon build --symlink-install` means Python changes require rebuild
- Open3D tools need `open3d_venv/bin/python`, NOT system python (system likely lacks Open3D)
- `use_grab_retrieve:=true` uses grab/retrieve pair for better frame sync — if cameras don't support it, set to `false` (falls back to `cap.read()`)
- IMU `timestamp_mode`: `host` (ROS time on receive) vs `device_sync` (uses MPU6050 micros with offset calibration). `host` is more reliable on USB-UART
- RTAB-Map `database_path` defaults to `~/.ros/rtabmap_stereo_mapping.db` — deletes on start unless `delete_db_on_start:=false`
- After `colcon build`, `install/setup.bash` is required by all scripts
