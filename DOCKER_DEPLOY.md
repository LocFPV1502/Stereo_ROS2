# Hướng Dẫn Triển Khai Stereo_ROS2 Trên Windows (x86)

## Tổng quan

Docker image chứa toàn bộ pipeline: ROS 2 Humble + RTAB-Map SLAM + Open3D.
Chạy trên Windows thông qua WSL2. Camera USB truy cập qua usbipd.

**Flow:** Scan camera → Mapping với RTAB-Map → Ctrl+C → Export pointcloud → Open3D clean → Poisson mesh.

---

## Yêu cầu phần cứng

| Thiết bị | Ghi chú |
|----------|---------|
| 2x Camera USB | Lenovo 510 FHD hoặc webcam stereo bất kỳ |
| Arduino + MPU6050 | Tùy chọn (nếu dùng IMU) |
| Windows 10/11 | Build 19041+ (hỗ trợ WSL2) |
| RAM | Tối thiểu 8GB, khuyến nghị 16GB |
| Ổ cứng | ~20GB trống (Docker image ~8GB) |

---

## Bước 1: Cài đặt WSL2

Mở **PowerShell với quyền Administrator**:

```powershell
# Cài WSL2 + Ubuntu 22.04
wsl --install -d Ubuntu-22.04

# Đặt WSL2 làm mặc định
wsl --set-default-version 2
```

Máy sẽ yêu cầu reboot. Sau reboot, Ubuntu sẽ tự mở — tạo username + password cho Linux.

**Kiểm tra (trong PowerShell):**
```powershell
wsl -l -v
# Phải hiện: Ubuntu-22.04  Running  2
```

---

## Bước 2: Cài đặt Docker Desktop

1. Tải **Docker Desktop for Windows**: https://www.docker.com/products/docker-desktop/
2. Cài đặt — chọn **"Use WSL 2 instead of Hyper-V"**
3. Sau cài, mở Docker Desktop → Settings (bánh răng góc phải trên):
   - **General**: Tích "Use WSL 2 based engine"
   - **Resources → WSL Integration**: Bật "Ubuntu-22.04"
   - Apply & Restart

**Kiểm tra (trong Ubuntu/WSL terminal):**
```bash
docker --version
docker run hello-world
# Phải hiện: Hello from Docker!
```

---

## Bước 3: Cài đặt X11 Server (hiển thị RTAB-Map GUI)

Do Docker chạy trong WSL2 không có màn hình, cần X11 server để hiển thị cửa sổ RTAB-Map.

1. Tải **VcXsrv**: https://sourceforge.net/projects/vcxsrv/
2. Cài đặt (Next → Next → Finish)
3. Chạy **XLaunch** từ Start Menu, cấu hình:
   - Page 1: Chọn **"Multiple windows"** → Display number: `0` → Next
   - Page 2: Chọn **"Start no client"** → Next
   - Page 3: **TÍCH "Disable access control"** → Next → Finish
4. Windows Firewall sẽ hỏi — cho phép cả **Private và Public networks**

**Xác nhận XLaunch đang chạy:** Icon X màu trắng xuất hiện ở system tray (góc phải dưới).

---

## Bước 4: Cài đặt USB Camera Passthrough (usbipd)

Windows không cho Docker truy cập USB trực tiếp → dùng usbipd để chuyển USB vào WSL2.

### 4.1 Cài usbipd-win

```powershell
# PowerShell (Admin)
winget install usbipd
```

### 4.2 Gắn camera

1. Cắm cả 2 camera USB vào máy
2. Mở **PowerShell (Admin)**:

```powershell
# Liệt kê tất cả USB devices đang cắm
usbipd list
```

Kết quả mẫu:
```
BUSID  VID:PID    DEVICE
2-1    17ef:4833  Lenovo 510 Camera
2-3    17ef:4833  Lenovo 510 Camera
2-7    5986:910f  Integrated Camera
```

3. Bind và attach từng camera:

```powershell
# Với mỗi camera, thay <BUSID> bằng giá trị thực tế
usbipd bind --busid 2-1
usbipd attach --wsl --busid 2-1

usbipd bind --busid 2-3
usbipd attach --wsl --busid 2-3
```

**Lưu ý:** KHÔNG attach integrated camera (webcam laptop).

4. Kiểm tra trong WSL2:

```bash
# Mở Ubuntu/WSL terminal
ls /dev/video*
# Phải thấy: /dev/video0 /dev/video1 /dev/video2 /dev/video3 ...

v4l2-ctl --list-devices
# Phải thấy 2x Lenovo 510 Camera
```

Nếu không thấy camera, thử:
```powershell
# PowerShell (Admin) — gỡ và attach lại
usbipd detach --busid <BUSID>
usbipd attach --wsl --busid <BUSID>
```

---

## Bước 5: Lấy mã nguồn và Build Docker

### 5.1 Clone project vào WSL2

```bash
# Trong Ubuntu/WSL terminal
cd ~
git clone https://github.com/<your-repo>/Stereo_ROS2.git
cd Stereo_ROS2

# HOẶC copy từ ổ C:
cp -r /mnt/c/Users/<ten>/Downloads/Stereo_ROS2 ~/
cd ~/Stereo_ROS2
```

### 5.2 Set DISPLAY cho X11

```bash
# Thêm vào ~/.bashrc để tự động set mỗi lần mở terminal
echo 'export DISPLAY=$(grep -oP "nameserver \K[^ ]+" /etc/resolv.conf):0' >> ~/.bashrc
echo 'export LIBGL_ALWAYS_INDIRECT=1' >> ~/.bashrc
source ~/.bashrc

# Kiểm tra
echo $DISPLAY
# Kết quả mẫu: 172.x.x.x:0
```

### 5.3 Build Docker image

```bash
cd ~/Stereo_ROS2
docker compose build
```

Quá trình build ~15-20 phút (tùy mạng). Sẽ download:
- Base image ROS 2 Humble (~1.2GB)
- RTAB-Map packages
- Open3D (~450MB)

### 5.4 Kiểm tra image

```bash
# Kiểm tra môi trường trong container
docker compose run stereo check
```

Kết quả mong đợi:
```
========== Environment Check ==========
[INFO] ROS 2: humble
[INFO] OpenCV: 4.5.4
[INFO] Open3D: 0.19.0
[INFO] RTAB-Map: installed
[INFO] Calibration: FOUND
[INFO] Packages:
  stereo_camera_pkg
  imu_mpu6050_pkg
  rtabmap_ros
[INFO] Video devices:
  /dev/video0 /dev/video2 /dev/video4 /dev/video6  (tùy máy)
```

---

## Bước 6: Chạy Pipeline

### 6.1 Chạy đầy đủ (scan → map → mesh)

```bash
cd ~/Stereo_ROS2
docker compose up
```

Script sẽ:
1. **Tự động scan camera** — hiển thị tất cả camera tìm thấy
2. **Hỏi xác nhận LEFT/RIGHT** — nhập index camera trái, phải
3. **Mở RTAB-Map** — cửa sổ hiển thị map 3D
4. **Mapping** — di chuyển camera quanh phòng
5. **Ctrl+C** để dừng → tự động post-process

### 6.2 Chạy với IMU (Arduino MPU6050)

```bash
# Cần usbipd attach Arduino trước (tương tự camera)
USE_IMU=true SERIAL_PORT=/dev/ttyUSB0 docker compose up
```

### 6.3 Bỏ qua scan, dùng index cố định

```bash
LEFT_INDEX=6 RIGHT_INDEX=2 docker compose up
```

### 6.4 Chỉ scan camera

```bash
docker compose run stereo scan
```

### 6.5 Mở shell trong container để debug

```bash
docker compose run stereo bash
# Trong container:
ros2 topic list
ros2 topic echo /imu/data
```

---

## Bước 7: Lấy Kết Quả

Tất cả output được mount ra thư mục project bên ngoài container:

```
~/Stereo_ROS2/
├── exports/
│   ├── raw_clouds/test_raw_*.ply       ← Point cloud thô
│   ├── clean_clouds/test_clean_*.ply   ← Đã clean (Open3D)
│   └── meshes/test_mesh_*.ply          ← Mesh Poisson
├── reports/*.md                         ← Báo cáo xử lý
├── runtime_logs/*.log                   ← Log runtime
└── db/                                  ← RTAB-Map database
```

Mở mesh bằng MeshLab hoặc CloudCompare trên Windows.

---

## Khắc Phục Sự Cố

### Docker build lỗi "hash mismatch" khi tải Open3D

Do mạng chậm → tải lại:
```bash
docker compose build --no-cache
```

### Không thấy /dev/video* trong container

1. Kiểm tra camera đã attach vào WSL chưa:
   ```bash
   # Trong WSL2 terminal
   ls /dev/video*
   ```
2. Nếu không có, trong PowerShell Admin:
   ```powershell
   usbipd list          # tìm BUSID
   usbipd attach --wsl --busid <BUSID>
   ```
3. Nếu báo "device already attached":
   ```powershell
   usbipd detach --busid <BUSID>
   usbipd attach --wsl --busid <BUSID>
   ```

### Không hiện cửa sổ RTAB-Map (X11 không hoạt động)

1. Kiểm tra XLaunch đang chạy (icon X ở system tray)
2. Nếu không → chạy lại XLaunch
3. Kiểm tra DISPLAY:
   ```bash
   echo $DISPLAY
   ```
4. Nếu sai → set lại:
   ```bash
   export DISPLAY=$(grep -oP 'nameserver \K[^ ]+' /etc/resolv.conf):0
   ```
5. Test X11:
   ```bash
   sudo apt install -y x11-apps
   xeyes
   # Phải hiện cửa sổ có 2 con mắt
   ```

### Camera bị ngược trái/phải

Chạy script test để scan lại:
```bash
docker compose run stereo scan
```
Script sẽ tự scan và gợi ý. Nhập đúng LEFT=..., RIGHT=... sau khi xác nhận.

Nếu muốn kiểm tra thủ công:
```bash
# Trong container bash
python3 /home/ros/stereo_ros2_ws/src/stereo_camera_pkg/tools/scan_cameras.py
# Che từng ống kính → xem cửa sổ nào tối → đó là camera đó
```

### RTAB-Map odometry fail (Registration failed)

1. **Hướng camera vào bề mặt có texture** (tường, poster, bàn ghế)
2. **Di chuyển chậm và đều**
3. Giảm FPS nếu lag:
   ```bash
   FPS=10 docker compose up
   ```

### Xóa hoàn toàn để làm lại

```bash
# Dừng container
docker compose down

# Xóa image cũ
docker rmi stereo_ros2:latest

# Xóa database cũ
rm -rf ~/Stereo_ROS2/db/

# Build lại
docker compose build
```

---

## Tùy Chỉnh Tham Số

Đặt qua biến môi trường khi chạy `docker compose up`:

| Biến | Mặc định | Mô tả |
|------|----------|-------|
| `LEFT_INDEX` | auto-scan | Camera trái |
| `RIGHT_INDEX` | auto-scan | Camera phải |
| `USE_IMU` | `false` | Bật IMU Arduino |
| `SERIAL_PORT` | `/dev/ttyUSB0` | Cổng serial IMU |
| `BAUD_RATE` | `500000` | Baud rate IMU |
| `FPS` | `15` | Tốc độ capture |
| `STEREO_BASELINE` | `0.121628` | Khoảng cách 2 camera (m) |
| `VOXEL_SIZE` | `0.03` | Kích thước voxel downsample |
| `POISSON_DEPTH` | `8` | Độ sâu Poisson mesh |

Ví dụ:
```bash
FPS=10 STEREO_BASELINE=0.15 VOXEL_SIZE=0.02 docker compose up
```
