# Giai đoạn 11 - Export Point Cloud từ RTAB-Map, Clean và tạo Mesh 3D offline

## 1. Mục tiêu

Giai đoạn 11 tạo pipeline offline sau khi RTAB-Map stereo mapping đã chạy được:

```text
RTAB-Map / stereo point cloud
-> export .ply
-> clean point cloud bằng Open3D
-> reconstruct mesh đơn giản
-> kiểm tra artifact
-> xem lại bằng Open3D viewer
```

Phạm vi của giai đoạn này:

```text
[OK] Export point cloud từ /rtabmap/cloud_map hoặc /stereo/points
[OK] Lọc point cloud bằng Open3D
[OK] Tạo mesh bằng Poisson / Ball Pivoting / Alpha Shape
[OK] Tạo markdown report cho từng lần export / clean / mesh
[OK] Kiểm tra metadata artifact .ply/.pcd/.obj
[OK] Xem artifact bằng Open3D viewer
[NO] Chưa làm mesh realtime
[NO] Chưa làm navigation/autonomous drone
```

---

## 2. Cấu trúc thư mục kết quả

Tạo các thư mục:

```bash
mkdir -p ~/Stereo_ROS2/exports/raw_clouds
mkdir -p ~/Stereo_ROS2/exports/clean_clouds
mkdir -p ~/Stereo_ROS2/exports/meshes
mkdir -p ~/Stereo_ROS2/reports
```

---

## 3. Dependency

Cài pip và Open3D cho Python hệ thống:

```bash
sudo apt update
sudo apt install python3-pip -y

/usr/bin/python3 -m pip install --user open3d numpy
```

Lưu ý:

```text
- Tool save_pointcloud2_to_ply.py là ROS2 tool, cần source ROS2 và workspace.
- Các tool Open3D clean/mesh/viewer là offline tool, không cần rclpy.
- Nếu Open3D lỗi trong terminal ROS2, có thể mở terminal mới không source ROS2 để chạy clean/mesh/viewer.
- Không dùng Conda trong terminal ROS2.
```

---

## 4. Build workspace nếu setup.py đã được cập nhật

```bash
cd ~/Stereo_ROS2/stereo_ros2_ws
source /opt/ros/humble/setup.bash
/usr/bin/colcon build --symlink-install
source install/setup.bash
```

---

## 5. Terminal 1 - chạy IMU

```bash
cd ~/Stereo_ROS2/stereo_ros2_ws
source /opt/ros/humble/setup.bash
source install/setup.bash

ros2 launch imu_mpu6050_pkg imu.launch.py \
  serial_port:=/dev/ttyUSB0 \
  baud_rate:=500000 \
  timestamp_mode:=host
```

Kiểm tra nhanh:

```bash
ros2 topic hz /imu/data_raw
ros2 topic hz /imu/data
ros2 run tf2_ros tf2_echo base_link imu_link
```

---

## 6. Terminal 2 - chạy RTAB-Map mapping with IMU

```bash
cd ~/Stereo_ROS2/stereo_ros2_ws
source /opt/ros/humble/setup.bash
source install/setup.bash

ros2 launch stereo_camera_pkg stereo_rtabmap_mapping.launch.py \
  left_camera_index:=6 \
  right_camera_index:=2 \
  width:=640 \
  height:=480 \
  fps:=15.0 \
  use_grab_retrieve:=true \
  calibration_file:=/home/$USER/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg/config/stereo_calibration.yaml \
  database_path:=/home/$USER/.ros/rtabmap_stereo_imu_mapping.db \
  delete_db_on_start:=false \
  approx_sync:=true \
  queue_size:=30 \
  sync_queue_size:=30 \
  stereo_baseline:=0.121628 \
  use_imu:=true \
  imu_topic:=/imu/data \
  wait_imu_to_init:=true \
  rtabmap_viz:=true \
  rviz:=false
```

Gợi ý khi mapping:

```text
- Di chuyển camera chậm.
- Không xoay quá nhanh.
- Nhìn vào cảnh có nhiều texture: sách, hộp, cạnh bàn, poster, cửa.
- Tránh tường trắng, mặt bóng, vùng quá tối hoặc quá sáng.
- Sau khi map đủ, giữ terminal RTAB-Map chạy khi export /rtabmap/cloud_map.
```

---

## 7. Kiểm tra topic cloud

Mở terminal mới:

```bash
cd ~/Stereo_ROS2/stereo_ros2_ws
source /opt/ros/humble/setup.bash
source install/setup.bash

ros2 topic list | grep -E "cloud|map|rtabmap|points"
```

Ưu tiên export:

```text
/rtabmap/cloud_map
```

Nếu không có hoặc không publish, dùng fallback:

```text
/stereo/points
```

Kiểm tra hz:

```bash
ros2 topic hz /rtabmap/cloud_map
```

hoặc:

```bash
ros2 topic hz /stereo/points
```

---

## 8. Export PointCloud2 từ /rtabmap/cloud_map ra PLY

```bash
cd ~/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg
source /opt/ros/humble/setup.bash
source ~/Stereo_ROS2/stereo_ros2_ws/install/setup.bash

/usr/bin/python3 tools/save_pointcloud2_to_ply.py \
  --topic /rtabmap/cloud_map \
  --output /home/$USER/Stereo_ROS2/exports/raw_clouds/rtabmap_cloud_raw.ply \
  --timeout 30 \
  --max-points 2000000 \
  --ascii
```

Tool sẽ in:

```text
topic
frame_id
timestamp
input points
valid finite points
saved points
output path
```

Tool cũng tự tạo report markdown trong:

```text
~/Stereo_ROS2/reports
```

---

## 9. Fallback: export /stereo/points nếu /rtabmap/cloud_map chưa có

```bash
cd ~/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg
source /opt/ros/humble/setup.bash
source ~/Stereo_ROS2/stereo_ros2_ws/install/setup.bash

/usr/bin/python3 tools/save_pointcloud2_to_ply.py \
  --topic /stereo/points \
  --output /home/$USER/Stereo_ROS2/exports/raw_clouds/stereo_points_raw.ply \
  --timeout 30 \
  --max-points 500000 \
  --ascii
```

---

## 10. Export thủ công bằng rtabmap-databaseViewer

Nếu muốn export trực tiếp từ database:

```bash
rtabmap-databaseViewer /home/$USER/.ros/rtabmap_stereo_imu_mapping.db
```

Trong GUI:

```text
File / Export 3D clouds
```

Tuỳ phiên bản RTAB-Map, tên menu có thể hơi khác. Nếu có tool `rtabmap-export`, có thể kiểm tra:

```bash
which rtabmap-export
rtabmap-export --help
```

---

## 11. Clean point cloud bằng Open3D

```bash
cd ~/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg

/usr/bin/python3 tools/open3d_clean_pointcloud.py \
  --input /home/$USER/Stereo_ROS2/exports/raw_clouds/rtabmap_cloud_raw.ply \
  --output /home/$USER/Stereo_ROS2/exports/clean_clouds/rtabmap_cloud_clean.ply \
  --voxel-size 0.02 \
  --remove-outliers true \
  --nb-neighbors 20 \
  --std-ratio 2.0 \
  --estimate-normals true \
  --normal-radius 0.1 \
  --normal-max-nn 30
```

Nếu đang dùng fallback `/stereo/points`:

```bash
/usr/bin/python3 tools/open3d_clean_pointcloud.py \
  --input /home/$USER/Stereo_ROS2/exports/raw_clouds/stereo_points_raw.ply \
  --output /home/$USER/Stereo_ROS2/exports/clean_clouds/stereo_points_clean.ply \
  --voxel-size 0.02 \
  --remove-outliers true \
  --nb-neighbors 20 \
  --std-ratio 2.0 \
  --estimate-normals true \
  --normal-radius 0.1 \
  --normal-max-nn 30
```

---

## 12. Tạo mesh bằng Poisson

```bash
cd ~/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg

/usr/bin/python3 tools/open3d_mesh_reconstruct.py \
  --input /home/$USER/Stereo_ROS2/exports/clean_clouds/rtabmap_cloud_clean.ply \
  --output /home/$USER/Stereo_ROS2/exports/meshes/rtabmap_mesh_poisson.ply \
  --method poisson \
  --poisson-depth 8 \
  --density-quantile 0.02
```

Kết quả kỳ vọng:

```text
Input points: > 0
Vertices: > 0
Triangles: > 0
Output path: ~/Stereo_ROS2/exports/meshes/rtabmap_mesh_poisson.ply
```

---

## 13. Thử Ball Pivoting

```bash
cd ~/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg

/usr/bin/python3 tools/open3d_mesh_reconstruct.py \
  --input /home/$USER/Stereo_ROS2/exports/clean_clouds/rtabmap_cloud_clean.ply \
  --output /home/$USER/Stereo_ROS2/exports/meshes/rtabmap_mesh_ball_pivoting.ply \
  --method ball_pivoting \
  --ball-radius 0.03
```

Nếu mesh quá thủng:

```text
- giảm --ball-radius xuống 0.01 hoặc 0.02
- hoặc tăng nếu point cloud thưa
```

---

## 14. Thử Alpha Shape

```bash
cd ~/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg

/usr/bin/python3 tools/open3d_mesh_reconstruct.py \
  --input /home/$USER/Stereo_ROS2/exports/clean_clouds/rtabmap_cloud_clean.ply \
  --output /home/$USER/Stereo_ROS2/exports/meshes/rtabmap_mesh_alpha_shape.ply \
  --method alpha_shape \
  --alpha 0.05
```

Nếu mesh rỗng hoặc quá ít tam giác:

```text
- tăng --alpha lên 0.08 hoặc 0.10
```

Nếu mesh quá dày hoặc dính nhiều vùng không mong muốn:

```text
- giảm --alpha xuống 0.02 hoặc 0.03
```

---

## 15. Kiểm tra artifact

Kiểm tra raw cloud:

```bash
cd ~/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg

/usr/bin/python3 tools/check_3d_artifact.py \
  --file /home/$USER/Stereo_ROS2/exports/raw_clouds/rtabmap_cloud_raw.ply
```

Kiểm tra clean cloud:

```bash
/usr/bin/python3 tools/check_3d_artifact.py \
  --file /home/$USER/Stereo_ROS2/exports/clean_clouds/rtabmap_cloud_clean.ply
```

Kiểm tra mesh:

```bash
/usr/bin/python3 tools/check_3d_artifact.py \
  --file /home/$USER/Stereo_ROS2/exports/meshes/rtabmap_mesh_poisson.ply
```

---

## 16. Xem point cloud hoặc mesh bằng Open3D

Xem raw cloud:

```bash
cd ~/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg

/usr/bin/python3 tools/open3d_viewer.py \
  --file /home/$USER/Stereo_ROS2/exports/raw_clouds/rtabmap_cloud_raw.ply
```

Xem clean cloud:

```bash
/usr/bin/python3 tools/open3d_viewer.py \
  --file /home/$USER/Stereo_ROS2/exports/clean_clouds/rtabmap_cloud_clean.ply
```

Xem mesh:

```bash
/usr/bin/python3 tools/open3d_viewer.py \
  --file /home/$USER/Stereo_ROS2/exports/meshes/rtabmap_mesh_poisson.ply
```

---

## 17. Tuning gợi ý

### voxel-size

```text
0.01 -> giữ nhiều chi tiết hơn, file nặng hơn, nhiều nhiễu hơn
0.02 -> điểm bắt đầu hợp lý
0.03 -> nhẹ hơn, mượt hơn
0.05 -> rất nhẹ nhưng mất chi tiết
```

### poisson-depth

```text
7  -> mesh nhẹ hơn, ít chi tiết hơn
8  -> mặc định hợp lý
9  -> chi tiết hơn, nặng hơn
10 -> rất nặng, chỉ dùng nếu point cloud sạch và máy đủ mạnh
```

### density-quantile

```text
0.01 -> giữ nhiều vertex hơn
0.02 -> mặc định hợp lý
0.05 -> lọc mạnh hơn, có thể mất chi tiết
```

### outlier removal

Nếu clean cloud vẫn nhiễu:

```bash
--nb-neighbors 30 --std-ratio 1.5
```

Nếu mất quá nhiều điểm:

```bash
--nb-neighbors 20 --std-ratio 2.5
```

---

## 18. Lỗi thường gặp

### Không có dữ liệu trên /rtabmap/cloud_map

Kiểm tra:

```bash
ros2 topic list | grep -E "rtabmap|cloud|points"
ros2 topic hz /rtabmap/cloud_map
```

Nếu không có, export fallback:

```text
/stereo/points
```

### Point cloud rỗng

Nguyên nhân có thể:

```text
- RTAB-Map chưa tạo map đủ lâu
- Camera nhìn cảnh ít texture
- stereo odometry mất tracking
- topic không publish
- point cloud toàn NaN/Inf
```

### Mesh rỗng hoặc rất xấu

Làm theo thứ tự:

```text
1. Mở raw cloud bằng open3d_viewer.py
2. Kiểm tra raw cloud có hình dạng không
3. Clean lại với voxel-size nhỏ hơn
4. Thử poisson-depth 7 hoặc 8
5. Giảm density-quantile về 0.01
6. Nếu point cloud quá thưa, quay lại mapping/export tốt hơn
```

---

## 19. Lưu ý chất lượng

```text
- Mesh từ webcam stereo thường nhiễu hơn RGB-D/depth camera chuyên dụng.
- Cần cảnh nhiều texture để stereo matching và RTAB-Map ổn định.
- Di chuyển chậm sẽ tạo map sạch hơn.
- Ánh sáng đều giúp giảm nhiễu.
- Mesh đẹp phụ thuộc trực tiếp vào point cloud/map sạch.
- Giai đoạn này chỉ cần chứng minh pipeline export -> clean -> mesh hoạt động.
```

---

## 20. Checklist hoàn thành Giai đoạn 11

```text
[ ] Có thư mục ~/Stereo_ROS2/exports/raw_clouds
[ ] Có thư mục ~/Stereo_ROS2/exports/clean_clouds
[ ] Có thư mục ~/Stereo_ROS2/exports/meshes
[ ] Có thư mục ~/Stereo_ROS2/reports
[ ] Export được ít nhất một file point cloud .ply
[ ] Clean được point cloud bằng Open3D
[ ] Tạo được mesh .ply bằng ít nhất một method
[ ] check_3d_artifact.py đọc được metadata file
[ ] open3d_viewer.py mở được point cloud hoặc mesh
[ ] Có report markdown trong ~/Stereo_ROS2/reports
[ ] Có docs/stage11_export_mesh_workflow.md
```

Kết luận khi đạt checklist:

```text
Giai đoạn 11 hoàn thành ở mức prototype: pipeline export -> clean -> mesh đã hoạt động.
```

