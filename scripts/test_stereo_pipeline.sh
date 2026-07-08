#!/usr/bin/env bash
set -Eeuo pipefail

# ============================================================
# Stereo Pipeline Test Script
#   Phase 1: Auto-scan camera indices (headless, portable)
#   Phase 2: RTAB-Map mapping + RViz debug (NO IMU)
#   Phase 3: Ctrl+C → post-process: export cloud → clean → mesh
# ============================================================

PROJECT_DIR="${PROJECT_DIR:-$HOME/Stereo_ROS2}"
WS="${WS:-$PROJECT_DIR/stereo_ros2_ws}"
PKG_TOOLS="${PKG_TOOLS:-$WS/src/stereo_camera_pkg/tools}"
O3D_PY="${O3D_PY:-$PROJECT_DIR/open3d_venv/bin/python}"

EXPORT_DIR="${EXPORT_DIR:-$PROJECT_DIR/exports}"
RAW_DIR="${RAW_DIR:-$EXPORT_DIR/raw_clouds}"
CLEAN_DIR="${CLEAN_DIR:-$EXPORT_DIR/clean_clouds}"
MESH_DIR="${MESH_DIR:-$EXPORT_DIR/meshes}"
REPORT_DIR="${REPORT_DIR:-$PROJECT_DIR/reports}"
LOG_DIR="${LOG_DIR:-$PROJECT_DIR/runtime_logs}"

DB_PATH="${DB_PATH:-$HOME/.ros/rtabmap_stereo_test.db}"

TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
RAW_CLOUD="${RAW_CLOUD:-$RAW_DIR/test_raw_${TIMESTAMP}.ply}"
CLEAN_CLOUD="${CLEAN_CLOUD:-$CLEAN_DIR/test_clean_${TIMESTAMP}.ply}"
MESH_FILE="${MESH_FILE:-$MESH_DIR/test_mesh_${TIMESTAMP}.ply}"

# Open3D params
VOXEL_SIZE="${VOXEL_SIZE:-0.03}"
POISSON_DEPTH="${POISSON_DEPTH:-8}"
DENSITY_QUANTILE="${DENSITY_QUANTILE:-0.03}"

# RTAB-Map params
WIDTH="${WIDTH:-640}"
HEIGHT="${HEIGHT:-480}"
FPS="${FPS:-25.0}"
STEREO_BASELINE="${STEREO_BASELINE:-0.121628}"
CALIBRATION_FILE="${CALIBRATION_FILE:-$PKG_TOOLS/../config/stereo_calibration.yaml}"
RTABMAP_VIZ="${RTABMAP_VIZ:-true}"
RVIZ="${RVIZ:-false}"
APPROX_SYNC="${APPROX_SYNC:-true}"
QUEUE_SIZE="${QUEUE_SIZE:-50}"
SYNC_QUEUE_SIZE="${SYNC_QUEUE_SIZE:-50}"
SYNC_SLOP="${SYNC_SLOP:-0.12}"

# RTAB-Map quality tuning (CPU mạnh → ưu tiên accuracy)
VIS_MIN_INLIERS="${VIS_MIN_INLIERS:-8}"
VIS_MAX_FEATURES="${VIS_MAX_FEATURES:-1600}"
KP_MAX_FEATURES="${KP_MAX_FEATURES:-2000}"
RGBD_NEIGHBOR_LINK_REFINING="${RGBD_NEIGHBOR_LINK_REFINING:-true}"
RGBD_PROXIMITY_BY_SPACE="${RGBD_PROXIMITY_BY_SPACE:-true}"
RGBD_OPTIMIZE_MAX_ERROR="${RGBD_OPTIMIZE_MAX_ERROR:-1.0}"
REG_STRATEGY="${REG_STRATEGY:-1}"
GRID_FROM_DEPTH="${GRID_FROM_DEPTH:-true}"

# IMU params (Arduino MPU6050)
USE_IMU="${USE_IMU:-false}"
SERIAL_PORT="${SERIAL_PORT:-/dev/ttyUSB0}"
BAUD_RATE="${BAUD_RATE:-500000}"
IMU_TOPIC="${IMU_TOPIC:-/imu/data}"
TIMESTAMP_MODE="${TIMESTAMP_MODE:-host}"
WAIT_IMU_TO_INIT="${WAIT_IMU_TO_INIT:-true}"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

banner() { echo -e "\n${BOLD}${CYAN}========== $* ==========${NC}\n"; }
info()  { echo -e "${GREEN}[INFO]${NC} $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC} $*"; }
error() { echo -e "${RED}[ERROR]${NC} $*"; }

cleanup() {
    info "Cleaning up temporary files..."
}
trap cleanup EXIT

# ──────────────────────────────────────────────
# Phase 1: Scan cameras
# ──────────────────────────────────────────────
scan_cameras() {
    banner "PHASE 1: Scanning Cameras"

    # Ensure dirs exist
    mkdir -p "$RAW_DIR" "$CLEAN_DIR" "$MESH_DIR" "$REPORT_DIR" "$LOG_DIR"

    info "Detecting /dev/video* devices..."
    local video_devs
    video_devs=$(ls /dev/video* 2>/dev/null | wc -l)
    echo "  Found $video_devs /dev/video* entries"

    info "Running headless OpenCV scan (indices 0-19)..."
    # Step 1: OpenCV scan — find all indices that can capture a frame
    local scan_result
    scan_result=$(python3 -c "
import cv2
working = {}
for i in range(20):
    cap = cv2.VideoCapture(i, cv2.CAP_V4L2)
    if cap.isOpened():
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        ret, frame = cap.read()
        if ret and frame is not None:
            h, w = frame.shape[:2]
            working[i] = f'{w}x{h}'
    cap.release()
for idx, res in sorted(working.items()):
    print(f'{idx}:{res}')
" 2>/dev/null)

    # Step 2: Filter using v4l2-ctl to group by USB bus and keep only RGB nodes
    # For each /dev/videoN, get bus info and card type
    # Group by bus → keep only the "R" (RGB) card, discard "I" (IR/depth) cards
    # Also filter out integrated/webcam cameras (not part of stereo pair)
    local filtered_result=""
    while IFS=':' read -r idx res; do
        [ -z "$idx" ] && continue

        # Get v4l2 bus and card info
        local card_name=""
        if command -v v4l2-ctl &>/dev/null; then
            card_name=$(v4l2-ctl -d "/dev/video${idx}" --info 2>/dev/null | grep "Card type" | sed 's/.*: //' | xargs)
        fi

        # Skip integrated/webcam cameras (heuristic: name starts with "Integrated" or has "Webcam")
        if echo "$card_name" | grep -qiE '^(Integrated|Webcam|Built-in|Laptop|USB2\.0 Camera)'; then
            warn "Skipping non-stereo camera: index $idx ($card_name)"
            continue
        fi

        # Skip infrared/metadata nodes — keep only RGB (card name ends with "R")
        # Lenovo 510 pattern: "Lenovo 510 R" = RGB, "Lenovo 510 I" = Infrared
        if echo "$card_name" | grep -qi ' I$' || echo "$card_name" | grep -qi ' I '; then
            warn "Skipping IR/depth node: index $idx ($card_name)"
            continue
        fi

        filtered_result+="${idx}:${res}"$'\n'
    done <<< "$scan_result"

    scan_result="$filtered_result"

    if [ -z "$scan_result" ]; then
        error "No cameras detected!"
        error "Check USB connections and permissions (user must be in 'video' group)."
        return 1
    fi

    echo ""
    echo -e "${BOLD}Stereo camera candidates (filtered):${NC}"
    local count=0
    local idx_list=()
    while IFS=':' read -r idx res; do
        [ -z "$idx" ] && continue
        count=$((count + 1))
        idx_list+=("$idx")
        # Get USB bus info for identification
        local bus_info="" card_name=""
        if command -v v4l2-ctl &>/dev/null; then
            card_name=$(v4l2-ctl -d "/dev/video${idx}" --info 2>/dev/null | grep "Card type" | sed 's/.*: //' | xargs)
            bus_info=$(v4l2-ctl -d "/dev/video${idx}" --info 2>/dev/null | grep "Bus info" | head -1 | sed 's/.*usb-//' | xargs)
        fi
        echo -e "  ${GREEN}[$count]${NC} index ${BOLD}${idx}${NC}  ${res}  ${card_name:+($card_name)}  ${bus_info:+(bus: $bus_info)}"
    done <<< "$scan_result"

    echo ""
    if [ "$count" -eq 2 ]; then
        # Auto-assign: higher index → LEFT (USB enumeration gives higher index to first-detected port)
        # User can override after seeing physical camera positions
        local a="$idx_list[0]" b="$idx_list[1]"
        AUTO_LEFT="${idx_list[1]}"
        AUTO_RIGHT="${idx_list[0]}"
        info "Detected 2 cameras. Suggested: LEFT=index $AUTO_LEFT, RIGHT=index $AUTO_RIGHT"
    else
        if [ "$count" -lt 2 ]; then
            error "Only $count stereo camera(s) detected. Need exactly 2."
            return 1
        fi
        warn "Detected $count stereo-compatible cameras. Selecting first 2."
        AUTO_LEFT="${idx_list[0]}"
        AUTO_RIGHT="${idx_list[1]}"
    fi

    # Always let user confirm or override (left/right can't be auto-detected reliably)
    echo ""
    read -r -p "Enter LEFT  camera index [${AUTO_LEFT:-?}]: " LEFT_INDEX
    read -r -p "Enter RIGHT camera index [${AUTO_RIGHT:-?}]: " RIGHT_INDEX
    LEFT_INDEX="${LEFT_INDEX:-$AUTO_LEFT}"
    RIGHT_INDEX="${RIGHT_INDEX:-$AUTO_RIGHT}"

    echo ""
    banner "Camera Assignment"
    echo -e "  ${CYAN}LEFT${NC}  = index ${BOLD}${LEFT_INDEX}${NC}"
    echo -e "  ${CYAN}RIGHT${NC} = index ${BOLD}${RIGHT_INDEX}${NC}"

    read -r -p $'\nProceed with these indices? [Y/n]: ' confirm
    confirm="${confirm:-Y}"
    if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
        warn "Aborted by user."
        return 1
    fi

    return 0
}

# ──────────────────────────────────────────────
# Phase 2: Launch RTAB-Map Mapping + RViz
# ──────────────────────────────────────────────
launch_mapping() {
    local imu_label="NO IMU"
    if [ "$USE_IMU" = "true" ]; then
        imu_label="IMU enabled ($SERIAL_PORT @ $BAUD_RATE baud)"
    fi
    banner "PHASE 2: Launching RTAB-Map Mapping + RViz ($imu_label)"

    info "Database: $DB_PATH"
    info "Left camera index: $LEFT_INDEX"
    info "Right camera index: $RIGHT_INDEX"
    if [ "$USE_IMU" = "true" ]; then
        info "IMU: $SERIAL_PORT @ $BAUD_RATE baud → $IMU_TOPIC"
    fi
    info ""
    info "RTAB-Map visualization will open for debugging."
    info "Press ${BOLD}Ctrl+C${NC} to stop mapping and begin post-processing."
    echo ""

    cd "$WS"
    set +u  # ROS setup.bash references unbound AMENT_TRACE_SETUP_FILES
    source /opt/ros/humble/setup.bash
    source install/setup.bash
    set -u

    # Fix Xilinx libusb conflict (old Xilinx ISE libusb lacks libusb_set_option)
    # PCL links against it → RTAB-Map nodes crash without this LD_PRELOAD
    export LD_PRELOAD="/usr/lib/x86_64-linux-gnu/libusb-1.0.so.0"

    # Launch IMU in background if requested
    local imu_pid=""
    if [ "$USE_IMU" = "true" ]; then
        info "Starting IMU node in background..."
        ros2 launch imu_mpu6050_pkg imu.launch.py \
            serial_port:="$SERIAL_PORT" \
            baud_rate:="$BAUD_RATE" \
            timestamp_mode:="$TIMESTAMP_MODE" \
            filtered_topic:="$IMU_TOPIC" \
            2>&1 | tee "$LOG_DIR/test_imu_${TIMESTAMP}.log" &
        imu_pid=$!
        sleep 2  # give IMU time to initialize
        info "IMU started (PID: $imu_pid)"

        # Kill IMU on Ctrl+C
        trap 'kill $imu_pid 2>/dev/null; post_process; trap - INT; exit 0' INT
    fi

    # Launch RTAB-Map mapping
    ros2 launch stereo_camera_pkg stereo_rtabmap_mapping.launch.py \
        left_camera_index:="$LEFT_INDEX" \
        right_camera_index:="$RIGHT_INDEX" \
        width:="$WIDTH" \
        height:="$HEIGHT" \
        fps:="$FPS" \
        calibration_file:="$CALIBRATION_FILE" \
        database_path:="$DB_PATH" \
        delete_db_on_start:="true" \
        stereo_baseline:="$STEREO_BASELINE" \
        approx_sync:="$APPROX_SYNC" \
        queue_size:="$QUEUE_SIZE" \
        sync_queue_size:="$SYNC_QUEUE_SIZE" \
        sync_slop:="$SYNC_SLOP" \
        use_imu:="$USE_IMU" \
        imu_topic:="$IMU_TOPIC" \
        wait_imu_to_init:="$WAIT_IMU_TO_INIT" \
        rtabmap_viz:="$RTABMAP_VIZ" \
        rviz:="$RVIZ" \
        use_grab_retrieve:="true" \
        vis_min_inliers:="$VIS_MIN_INLIERS" \
        vis_max_features:="$VIS_MAX_FEATURES" \
        kp_max_features:="$KP_MAX_FEATURES" \
        rgbd_neighbor_link_refining:="$RGBD_NEIGHBOR_LINK_REFINING" \
        rgbd_proximity_by_space:="$RGBD_PROXIMITY_BY_SPACE" \
        rgbd_optimize_max_error:="$RGBD_OPTIMIZE_MAX_ERROR" \
        reg_strategy:="$REG_STRATEGY" \
        grid_from_depth:="$GRID_FROM_DEPTH" \
        2>&1 | tee "$LOG_DIR/test_mapping_${TIMESTAMP}.log" || true

    # Cleanup IMU if still running
    if [ -n "$imu_pid" ]; then
        kill $imu_pid 2>/dev/null || true
    fi
}

# ──────────────────────────────────────────────
# Phase 3: Post-processing (triggered by Ctrl+C)
# ──────────────────────────────────────────────
post_process() {
    set +e  # don't abort on individual errors

    banner "PHASE 3: Post-Processing (Ctrl+C detected)"

    info "RTAB-Map mapping stopped."
    info "Database saved to: $DB_PATH"

    # ── Step 3a: Export point cloud from RTAB-Map database ──
    banner "Step 3a: Exporting Point Cloud from RTAB-Map Database"

    if [ ! -f "$DB_PATH" ]; then
        error "Database not found at: $DB_PATH"
        echo ""
        warn "Skip post-processing. Re-run mapping and wait >30s before Ctrl+C."
        return 0
    fi

    local db_size
    db_size=$(du -h "$DB_PATH" | cut -f1)
    info "Database size: $db_size"

    # Fix libusb conflict (Xilinx toolchain ships old libusb without libusb_set_option)
    local libusb_fix=""
    [ -f /usr/lib/x86_64-linux-gnu/libusb-1.0.so.0 ] && libusb_fix="env LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libusb-1.0.so.0"

    # rtabmap-export --cloud appends "_cloud.ply" to basename,
    # so use a short basename and rename afterwards
    local export_basename="test_raw_${TIMESTAMP}"
    local exported_cloud="$RAW_DIR/${export_basename}_cloud.ply"

    if command -v rtabmap-export &>/dev/null; then
        info "Exporting assembled cloud via rtabmap-export..."
        if $libusb_fix rtabmap-export --cloud --output "$export_basename" --output_dir "$RAW_DIR" "$DB_PATH" 2>/dev/null; then
            if [ -f "$exported_cloud" ]; then
                info "Renaming: $exported_cloud -> $RAW_CLOUD"
                mv "$exported_cloud" "$RAW_CLOUD"
                info "Exported raw cloud: $RAW_CLOUD"
            else
                warn "rtabmap-export succeeded but no .ply file found at $exported_cloud"
            fi
        else
            warn "rtabmap-export --cloud failed (DB may be too small)."
            warn "Trying fallback: export individual clouds..."
            $libusb_fix rtabmap-export --clouds --output_dir "$RAW_DIR" "$DB_PATH" 2>/dev/null || true

            local latest_ply
            latest_ply=$(find "$RAW_DIR" -name "*.ply" -newer "$DB_PATH" -print0 2>/dev/null | xargs -0 ls -t 2>/dev/null | head -1)
            if [ -n "$latest_ply" ] && [ -f "$latest_ply" ]; then
                info "Using fallback cloud: $latest_ply"
                cp "$latest_ply" "$RAW_CLOUD"
            fi
        fi
    else
        warn "rtabmap-export not available. Install with: sudo apt install ros-humble-rtabmap"
    fi

    if [ ! -f "$RAW_CLOUD" ]; then
        error "No point cloud exported from database."
        echo ""
        warn "Possible causes:"
        warn "  1. Map too short — run mapping >30 seconds before Ctrl+C"
        warn "  2. rtabmap-export libusb error — check LD_PRELOAD"
        warn "  3. Database path wrong: $DB_PATH"
        echo ""
        warn "Manual export:"
        warn "  rtabmap-databaseViewer $DB_PATH"
        warn "  (File → Export point clouds... → Assembled cloud)"
        echo ""
        warn "Then run manually:"
        warn "  $O3D_PY $PKG_TOOLS/open3d_clean_pointcloud.py --input <raw.ply> --output $CLEAN_CLOUD --voxel-size $VOXEL_SIZE"
        warn "  $O3D_PY $PKG_TOOLS/open3d_mesh_reconstruct.py --input $CLEAN_CLOUD --output $MESH_FILE --method poisson --poisson-depth $POISSON_DEPTH"
        echo ""
        banner "Pipeline finished (no mesh — need longer mapping)"
        return 0
    fi

    echo ""
    local raw_points
    raw_points=$(python3 -c "
import struct
try:
    with open('$RAW_CLOUD', 'rb') as f:
        hdr = f.read(4096).decode('ascii', errors='ignore')
    for line in hdr.split('\n'):
        if 'element vertex' in line:
            print(line.strip().split()[-1])
            break
except: print('0')
" 2>/dev/null || echo "0")
    info "Raw cloud points: ~${raw_points}"

    if [ "${raw_points:-0}" -lt 100 ]; then
        warn "Cloud has <100 points — mesh will be empty. Need longer mapping."
        warn "Re-run mapping, move camera around for 30-60s, then Ctrl+C."
        echo ""
        banner "Pipeline finished (cloud too small for mesh)"
        return 0
    fi

    # ── Step 3b: Clean point cloud with Open3D ──
    banner "Step 3b: Cleaning Point Cloud (Open3D)"

    if [ ! -f "$O3D_PY" ] && [ ! -x "$O3D_PY" ]; then
        error "Open3D python not found at: $O3D_PY"
        warn "Install with: pip3 install open3d"
        return 0
    fi

    info "Running: open3d_clean_pointcloud.py"
    info "  voxel_size=$VOXEL_SIZE, remove_outliers=true"
    "$O3D_PY" "$PKG_TOOLS/open3d_clean_pointcloud.py" \
        --input "$RAW_CLOUD" \
        --output "$CLEAN_CLOUD" \
        --voxel-size "$VOXEL_SIZE" \
        --remove-outliers true \
        --nb-neighbors 20 \
        --std-ratio 2.0 \
        --estimate-normals true \
        --normal-radius 0.15 \
        --normal-max-nn 30 \
        --report auto || {
        error "Open3D clean failed."
        return 0
    }

    if [ ! -f "$CLEAN_CLOUD" ]; then
        error "Clean cloud was not created!"
        return 0
    fi

    info "Clean cloud saved: $CLEAN_CLOUD"
    echo ""

    # ── Step 3c: Reconstruct mesh with Open3D ──
    banner "Step 3c: Reconstructing Mesh (Open3D Poisson)"

    info "Running: open3d_mesh_reconstruct.py"
    info "  method=poisson, depth=$POISSON_DEPTH, density_quantile=$DENSITY_QUANTILE"
    "$O3D_PY" "$PKG_TOOLS/open3d_mesh_reconstruct.py" \
        --input "$CLEAN_CLOUD" \
        --output "$MESH_FILE" \
        --method poisson \
        --poisson-depth "$POISSON_DEPTH" \
        --density-quantile "$DENSITY_QUANTILE" \
        --report auto || {
        error "Open3D mesh reconstruction failed."
        return 0
    }

    if [ ! -f "$MESH_FILE" ]; then
        error "Mesh was not created!"
        return 0
    fi

    info "Mesh saved: $MESH_FILE"
    echo ""

    # ── Summary ──
    banner "Pipeline Complete"
    echo -e "  ${CYAN}Database:${NC}       $DB_PATH ($db_size)"
    echo -e "  ${CYAN}Raw cloud:${NC}      $RAW_CLOUD"
    echo -e "  ${CYAN}Clean cloud:${NC}    $CLEAN_CLOUD"
    echo -e "  ${CYAN}Mesh:${NC}           $MESH_FILE"
    echo -e "  ${CYAN}Reports:${NC}        $REPORT_DIR/"
    echo -e "  ${CYAN}Log:${NC}            $LOG_DIR/test_mapping_${TIMESTAMP}.log"
    echo ""

    # Optional: Open mesh viewer
    read -r -p "Open mesh in Open3D viewer? [y/N]: " view_mesh
    if [[ "$view_mesh" =~ ^[Yy]$ ]]; then
        info "Launching viewer..."
        "$O3D_PY" "$PKG_TOOLS/open3d_viewer.py" --file "$MESH_FILE" 2>&1 &
    fi

    echo ""
    info "Done."
}

# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────

usage() {
    cat <<EOF
${BOLD}Stereo Pipeline Test Script${NC}

Usage: $0 [COMMAND]

Commands:
  scan        Scan cameras only (Phase 1)
  map         Start mapping + RViz, post-process on Ctrl+C (all phases)
  post        Post-process only (Phase 3) — requires existing DB and scan
  mesh        Clean + mesh an existing raw cloud
  help        Show this help

Examples:
  $0                    # Full pipeline (default)
  $0 scan               # Just scan cameras
  LEFT_INDEX=6 RIGHT_INDEX=2 $0 map   # Skip scan, go straight to map
  DB_PATH=/path/to/db.db $0 post       # Post-process existing DB

Environment variables:
  LEFT_INDEX, RIGHT_INDEX   Camera indices (auto-detected if not set)
  DB_PATH                   RTAB-Map database path
  VOXEL_SIZE                Voxel downsample size in meters (default: 0.03)
  POISSON_DEPTH             Poisson reconstruction depth (default: 8)
  STEREO_BASELINE           Baseline distance in meters (default: 0.121628)
EOF
}

CMD="${1:-full}"

case "$CMD" in
    scan)
        scan_cameras
        ;;
    map)
        if [ -z "${LEFT_INDEX:-}" ] || [ -z "${RIGHT_INDEX:-}" ]; then
            scan_cameras || { error "Camera scan failed."; exit 1; }
        fi
        # Set up trap for Ctrl+C → post_process
        trap 'post_process; trap - INT; exit 0' INT
        launch_mapping
        ;;
    post)
        if [ ! -f "${DB_PATH:-}" ]; then
            error "DB_PATH not set or database not found."
            error "Usage: DB_PATH=/path/to/rtabmap.db $0 post"
            exit 1
        fi
        post_process
        ;;
    mesh)
        if [ ! -f "${1:-}" ] && [ "${2:-}" = "" ]; then
            error "Usage: $0 mesh <input.ply> [output_mesh.ply]"
            exit 1
        fi
        INPUT="${2:-$1}"
        OUTPUT="${3:-${INPUT%.ply}_mesh.ply}"
        "$O3D_PY" "$PKG_TOOLS/open3d_clean_pointcloud.py" \
            --input "$INPUT" \
            --output "/tmp/_test_clean.ply" \
            --voxel-size "$VOXEL_SIZE" \
            --remove-outliers true --nb-neighbors 20 --std-ratio 2.0 \
            --estimate-normals true --normal-radius 0.15 --normal-max-nn 30
        "$O3D_PY" "$PKG_TOOLS/open3d_mesh_reconstruct.py" \
            --input "/tmp/_test_clean.ply" \
            --output "$OUTPUT" \
            --method poisson --poisson-depth "$POISSON_DEPTH" --density-quantile "$DENSITY_QUANTILE"
        info "Mesh saved: $OUTPUT"
        ;;
    full)
        if [ -z "${LEFT_INDEX:-}" ] || [ -z "${RIGHT_INDEX:-}" ]; then
            scan_cameras || { error "Camera scan failed."; exit 1; }
        fi
        trap 'post_process; trap - INT; exit 0' INT
        launch_mapping
        ;;
    help|-h|--help)
        usage
        ;;
    *)
        echo -e "${RED}Unknown command: $CMD${NC}"
        usage
        exit 1
        ;;
esac
