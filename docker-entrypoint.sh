#!/usr/bin/env bash
set -e

# ============================================================
# Stereo_ROS2 Docker Entrypoint
# ============================================================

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

# ---- Source ROS environment ----
source /opt/ros/humble/setup.bash
source "${HOME}/stereo_ros2_ws/install/setup.bash"

# ---- Default env vars ----
export LEFT_INDEX="${LEFT_INDEX:-}"
export RIGHT_INDEX="${RIGHT_INDEX:-}"
export USE_IMU="${USE_IMU:-false}"
export SERIAL_PORT="${SERIAL_PORT:-/dev/ttyUSB0}"
export BAUD_RATE="${BAUD_RATE:-500000}"
export IMU_TOPIC="${IMU_TOPIC:-/imu/data}"
export TIMESTAMP_MODE="${TIMESTAMP_MODE:-host}"
export FPS="${FPS:-15.0}"
export RTABMAP_VIZ="${RTABMAP_VIZ:-true}"
export RVIZ="${RVIZ:-false}"
export STEREO_BASELINE="${STEREO_BASELINE:-0.121628}"
export VOXEL_SIZE="${VOXEL_SIZE:-0.03}"
export POISSON_DEPTH="${POISSON_DEPTH:-8}"
export DENSITY_QUANTILE="${DENSITY_QUANTILE:-0.03}"

export PROJECT_DIR="${HOME}/Stereo_ROS2"
export WS="${HOME}/stereo_ros2_ws"
export PKG_TOOLS="${WS}/src/stereo_camera_pkg/tools"
export O3D_PY="python3"
export CALIBRATION_FILE="${WS}/src/stereo_camera_pkg/config/stereo_calibration.yaml"
export DB_PATH="${HOME}/.ros/rtabmap_stereo_test.db"
export EXPORT_DIR="${PROJECT_DIR}/exports"
export RAW_DIR="${EXPORT_DIR}/raw_clouds"
export CLEAN_DIR="${EXPORT_DIR}/clean_clouds"
export MESH_DIR="${EXPORT_DIR}/meshes"
export REPORT_DIR="${PROJECT_DIR}/reports"
export LOG_DIR="${PROJECT_DIR}/runtime_logs"

TIMESTAMP="$(date +%Y%m%d_%H%M%S)"

mkdir -p "$RAW_DIR" "$CLEAN_DIR" "$MESH_DIR" "$REPORT_DIR" "$LOG_DIR"

# ---- Help ----
usage() {
    cat <<EOF
${BOLD}Stereo_ROS2 Docker${NC}

Commands:
  scan        Scan cameras only
  map         Start mapping (Ctrl+C to stop + post-process)
  full        Scan + map + post-process on Ctrl+C
  mesh        Post-process an existing database
  bash        Open interactive shell
  check       Verify environment
  help        Show this help

Environment variables:
  LEFT_INDEX, RIGHT_INDEX   Camera indices (auto-detected if unset)
  USE_IMU=true              Enable IMU (requires Arduino)
  SERIAL_PORT               IMU serial port (default: /dev/ttyUSB0)
  FPS                       Capture FPS (default: 15)
  STEREO_BASELINE           Baseline in meters (default: 0.121628)
  VOXEL_SIZE                Voxel downsample (default: 0.03)
  POISSON_DEPTH             Poisson reconstruction depth (default: 8)

Examples:
  docker compose run stereo scan
  docker compose run -e USE_IMU=true stereo map
  LEFT_INDEX=6 RIGHT_INDEX=2 docker compose up
EOF
}

# ---- Check environment ----
check_env() {
    banner "Environment Check"

    info "ROS 2: ${ROS_DISTRO:-NOT SOURCED}"
    info "Current user: $(whoami)"
    info "Home: $HOME"

    info "OpenCV: $(python3 -c 'import cv2; print(cv2.__version__)' 2>/dev/null || echo 'NOT FOUND')"
    info "Open3D: $(python3 -c 'import open3d; print(open3d.__version__)' 2>/dev/null || echo 'NOT FOUND')"
    info "RTAB-Map: $(dpkg -l ros-humble-rtabmap-ros 2>/dev/null | grep ^ii >/dev/null && echo installed || echo NOT FOUND)"
    info "Calibration: $([ -f "$CALIBRATION_FILE" ] && echo 'FOUND' || echo 'MISSING')"

    info "Workspace build: $([ -f "${WS}/install/setup.bash" ] && echo 'BUILT' || echo 'NOT BUILT')"

    echo ""
    info "ROS Packages:"
    ros2 pkg list 2>/dev/null | grep -E 'stereo|imu|rtabmap' | sort || true

    echo ""
    info "Video devices:"
    ls -la /dev/video* 2>/dev/null || echo "  None found"

    echo ""
    info "Serial devices:"
    ls -la /dev/ttyUSB* /dev/ttyACM* 2>/dev/null || echo "  None found"

    echo ""
    info "Disk space:"
    df -h "$HOME" 2>/dev/null | tail -1 || true

    echo ""
    info "Memory:"
    free -h 2>/dev/null | grep Mem || true
}

# ---- Run pipeline ----
run_pipeline() {
    local cmd="${1:-full}"

    # libusb fix for Xilinx toolchain conflict
    if [ -f /usr/lib/x86_64-linux-gnu/libusb-1.0.so.0 ]; then
        export LD_PRELOAD="/usr/lib/x86_64-linux-gnu/libusb-1.0.so.0"
    fi

    cd "$PROJECT_DIR"

    case "$cmd" in
        scan)
            exec bash "${PROJECT_DIR}/scripts/test_stereo_pipeline.sh" scan
            ;;
        map)
            rm -f "$DB_PATH"* 2>/dev/null || true
            exec bash "${PROJECT_DIR}/scripts/test_stereo_pipeline.sh" map
            ;;
        full)
            rm -f "$DB_PATH"* 2>/dev/null || true
            exec bash "${PROJECT_DIR}/scripts/test_stereo_pipeline.sh" full
            ;;
        mesh)
            exec bash "${PROJECT_DIR}/scripts/test_stereo_pipeline.sh" post
            ;;
        bash)
            exec bash
            ;;
        check)
            check_env
            ;;
        help|-h|--help)
            usage
            ;;
        *)
            error "Unknown command: $cmd"
            usage
            exit 1
            ;;
    esac
}

run_pipeline "${1:-full}"
