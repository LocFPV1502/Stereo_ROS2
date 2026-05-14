#!/bin/bash

# Thiết lập môi trường ROS2
source /opt/ros/humble/setup.bash
source ~/Stereo_ROS2/stereo_ros2_ws/install/setup.bash

# TẠO TIMESTAMP DUY NHẤT CHO MỖI LẦN CHẠY (VD: 20260501_110045)
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")

# Đường dẫn file
DB_PATH=~/.ros/rtabmap_poc_demo.db
EXPORT_DIR=~/Stereo_ROS2/exports

# Gắn timestamp vào tên file để mỗi lần chạy là một file mới hoàn toàn
RAW_CLOUD=$EXPORT_DIR/raw_clouds/poc_raw_${TIMESTAMP}.ply
CLEAN_CLOUD=$EXPORT_DIR/clean_clouds/poc_clean_${TIMESTAMP}.ply
MESH_FILE=$EXPORT_DIR/meshes/poc_mesh_${TIMESTAMP}.ply
IMAGE_FILE=$EXPORT_DIR/poc_2d_reference_${TIMESTAMP}.jpg

mkdir -p $EXPORT_DIR/raw_clouds $EXPORT_DIR/clean_clouds $EXPORT_DIR/meshes

# XÓA SẠCH DATABASE VÀ FILE EXPORT CŨ (Khởi tạo lại từ đầu)
rm -f $DB_PATH
rm -f ~/.ros/rtabmap_poc_demo_cloud.ply

echo -e "\n==================================================="
echo "1. BẮT ĐẦU CHẠY PURE VISUAL MAPPING (Phiên bản: $TIMESTAMP)"
echo "Hãy cầm Camera quét từ từ. Khi quét xong, nhấn [Ctrl + C] 1 lần để dừng."
echo "==================================================="
ros2 launch stereo_camera_pkg demo_poc_mapping.launch.py database_path:=$DB_PATH

echo -e "\n==================================================="
echo "2. ĐANG TRÍCH XUẤT POINT CLOUD MỚI TỪ DATABASE..."
echo "==================================================="
rtabmap-export --cloud $DB_PATH
DEFAULT_EXPORTED_CLOUD="${DB_PATH%.*}_cloud.ply"

if [ -f "$DEFAULT_EXPORTED_CLOUD" ]; then
    mv "$DEFAULT_EXPORTED_CLOUD" "$RAW_CLOUD"
    echo "-> Đã trích xuất Point Cloud phiên bản mới: $RAW_CLOUD"
else
    echo "-> Lỗi: Không thể trích xuất Point Cloud mới. Quá trình quét có thể đã bị lỗi."
    exit 1
fi

echo -e "\n==================================================="
echo "3. ĐANG TRÍCH XUẤT ẢNH 2D THỰC TẾ MỚI NHẤT..."
echo "==================================================="
/usr/bin/python3 -c "
import sqlite3, cv2, numpy as np
try:
    conn = sqlite3.connect('$DB_PATH')
    c = conn.cursor()
    c.execute('SELECT image FROM Data WHERE image IS NOT NULL ORDER BY id DESC LIMIT 1')
    row = c.fetchone()
    if row and row[0]:
        nparr = np.frombuffer(row[0], np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        cv2.imwrite('$IMAGE_FILE', img)
        print('-> Đã lưu ảnh 2D tham chiếu mới tại: $IMAGE_FILE')
except Exception as e:
    print('-> Lỗi lấy ảnh:', e)
"

echo -e "\n==================================================="
echo "4. ĐANG LỌC POINT CLOUD BẰNG OPEN3D (Chế độ an toàn)..."
echo "==================================================="
~/Stereo_ROS2/open3d_venv/bin/python ~/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg/tools/open3d_clean_pointcloud.py \
  --input $RAW_CLOUD \
  --output $CLEAN_CLOUD \
  --voxel-size 0.02 \
  --remove-outliers false \
  --estimate-normals true \
  --normal-radius 0.15 \
  --normal-max-nn 30

echo -e "\n==================================================="
echo "5. ĐANG TÁI TẠO BỀ MẶT MESH 3D MỚI..."
echo "==================================================="
~/Stereo_ROS2/open3d_venv/bin/python ~/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg/tools/open3d_mesh_reconstruct.py \
  --input $CLEAN_CLOUD \
  --output $MESH_FILE \
  --method poisson \
  --poisson-depth 8 \
  --density-quantile 0.03

echo -e "\n==================================================="
echo "6. HIỂN THỊ KẾT QUẢ TỔNG HỢP CHO KHÁCH HÀNG!"
echo "==================================================="
xdg-open $IMAGE_FILE &
~/Stereo_ROS2/open3d_venv/bin/python ~/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg/tools/open3d_viewer.py --file $CLEAN_CLOUD &
~/Stereo_ROS2/open3d_venv/bin/python ~/Stereo_ROS2/stereo_ros2_ws/src/stereo_camera_pkg/tools/open3d_viewer.py --file $MESH_FILE

echo "Đã hoàn tất Demo PoC!"
