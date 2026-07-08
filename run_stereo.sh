#!/usr/bin/env bash
# ============================================================
# run_stereo.sh — Stereo Pipeline Launcher (local or remote)
# ============================================================
set -Eeuo pipefail

PROJECT_DIR="${PROJECT_DIR:-$HOME/Stereo_ROS2}"
COMPOSE_FILE="$PROJECT_DIR/docker-compose.yml"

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

usage() {
    cat <<EOF
${BOLD}run_stereo.sh${NC} — Stereo Pipeline Launcher

${BOLD}MODES:${NC}
  scan          Scan cameras, auto-detect LEFT/RIGHT indices
  map           Start mapping (RTAB-Map + optional IMU)
  full          Scan + Map (full pipeline)
  mesh          Post-process existing database → clean → Poisson mesh
  check         Verify environment (Docker + cameras + packages)
  bash          Open interactive shell in container
  stop          Stop container
  logs          View container logs

${BOLD}ENVIRONMENT:${NC}
  LEFT_INDEX, RIGHT_INDEX   Camera indices (auto-detected if unset)
  USE_IMU=true              Enable IMU MPU6050
  SERIAL_PORT               IMU serial port (default: /dev/ttyUSB0)
  FPS                       Capture FPS (default: 15)
  STEREO_BASELINE           Baseline distance in meters (default: 0.121628)
  VOXEL_SIZE                Voxel downsample (default: 0.03)
  POISSON_DEPTH             Poisson reconstruction depth (default: 8)

${BOLD}EXAMPLES:${NC}
  ./run_stereo.sh scan              # Scan cameras
  ./run_stereo.sh map               # Start mapping (needs LEFT_INDEX, RIGHT_INDEX)
  LEFT_INDEX=6 RIGHT_INDEX=2 ./run_stereo.sh map
  USE_IMU=true LEFT_INDEX=6 RIGHT_INDEX=2 ./run_stereo.sh map
  ./run_stereo.sh check             # Check environment
  ./run_stereo.sh bash              # Container shell
  ./run_stereo.sh stop              # Stop container
EOF
}

need_cmd() { command -v "$1" >/dev/null 2>&1 || { error "Missing: $1"; return 1; }; }

stop_container() {
    if docker ps -a --format '{{.Names}}' | grep -q '^stereo_ros2$'; then
        info "Stopping stereo_ros2 container..."
        docker stop stereo_ros2 2>/dev/null || true
        docker rm stereo_ros2 2>/dev/null || true
        info "Done."
    else
        info "No running container."
    fi
}

# ---- Scan cameras ----
do_scan() {
    banner "Scanning Cameras"

    local video_count
    video_count=$(ls /dev/video* 2>/dev/null | wc -l)
    info "Found $video_count /dev/video* devices"

    if [ "$video_count" -eq 0 ]; then
        error "No cameras detected! Check USB connections."
        return 1
    fi

    docker run --rm \
        --privileged \
        --device=/dev/video0:/dev/video0 \
        --device=/dev/video1:/dev/video1 \
        --device=/dev/video2:/dev/video2 \
        --device=/dev/video3:/dev/video3 \
        --device=/dev/video4:/dev/video4 \
        --device=/dev/video5:/dev/video5 \
        --device=/dev/video6:/dev/video6 \
        --device=/dev/video7:/dev/video7 \
        --device=/dev/video8:/dev/video8 \
        --device=/dev/video9:/dev/video9 \
        --network=host \
        stereo_ros2:latest scan
}

# ---- Run mapping ----
do_map() {
    local mode="${1:-full}"

    if [ -z "${LEFT_INDEX:-}" ] || [ -z "${RIGHT_INDEX:-}" ]; then
        error "LEFT_INDEX and RIGHT_INDEX are required."
        info "Run './run_stereo.sh scan' first to detect cameras."
        info "Then: LEFT_INDEX=<L> RIGHT_INDEX=<R> ./run_stereo.sh map"
        return 1
    fi

    banner "Starting Mapping"
    info "LEFT=$LEFT_INDEX  RIGHT=$RIGHT_INDEX"
    if [ "${USE_IMU:-false}" = "true" ]; then
        info "IMU: enabled (${SERIAL_PORT:-/dev/ttyUSB0})"
    fi

    stop_container

    cd "$PROJECT_DIR"

    export LEFT_INDEX RIGHT_INDEX
    export USE_IMU="${USE_IMU:-false}"
    export SERIAL_PORT="${SERIAL_PORT:-/dev/ttyUSB0}"
    export BAUD_RATE="${BAUD_RATE:-500000}"
    export IMU_TOPIC="${IMU_TOPIC:-/imu/data}"
    export TIMESTAMP_MODE="${TIMESTAMP_MODE:-host}"
    export FPS="${FPS:-15.0}"
    export STEREO_BASELINE="${STEREO_BASELINE:-0.121628}"
    export VOXEL_SIZE="${VOXEL_SIZE:-0.03}"
    export POISSON_DEPTH="${POISSON_DEPTH:-8}"
    export CMD="$mode"

    docker compose -f "$COMPOSE_FILE" up --abort-on-container-exit
}

do_check() {
    banner "Environment Check"

    info "Docker: $(docker --version 2>/dev/null || echo 'MISSING')"
    info "Docker Compose: $(docker compose version 2>/dev/null || echo 'MISSING')"
    echo ""
    info "Docker images:"
    docker images 2>/dev/null | grep stereo || echo "  (no stereo image)"
    echo ""
    info "Video devices:"
    ls -la /dev/video* 2>/dev/null || echo "  None found"
    echo ""
    info "Serial devices:"
    ls -la /dev/ttyUSB* /dev/ttyACM* 2>/dev/null || echo "  None found"
    echo ""
    info "Disk:"
    df -h "$PROJECT_DIR" | tail -1
    echo ""
    info "Memory:"
    free -h | grep Mem
    echo ""

    if docker images | grep -q stereo_ros2; then
        info "Running container check..."
        docker run --rm --network=host stereo_ros2:latest check 2>&1 || true
    fi
}

do_bash() {
    docker run -it --rm \
        --privileged \
        -v /tmp/.X11-unix:/tmp/.X11-unix:rw \
        -v "$PROJECT_DIR/exports:/home/ros/Stereo_ROS2/exports" \
        -v "$PROJECT_DIR/reports:/home/ros/Stereo_ROS2/reports" \
        -v "$PROJECT_DIR/runtime_logs:/home/ros/Stereo_ROS2/runtime_logs" \
        -v "$PROJECT_DIR/db:/home/ros/.ros" \
        -e DISPLAY="${DISPLAY:-:0}" \
        --device=/dev/video0:/dev/video0 \
        --device=/dev/video1:/dev/video1 \
        --device=/dev/video2:/dev/video2 \
        --device=/dev/video3:/dev/video3 \
        --device=/dev/video4:/dev/video4 \
        --device=/dev/video5:/dev/video5 \
        --device=/dev/video6:/dev/video6 \
        --device=/dev/video7:/dev/video7 \
        --device=/dev/video8:/dev/video8 \
        --device=/dev/video9:/dev/video9 \
        --network=host \
        stereo_ros2:latest bash
}

do_logs() {
    docker logs stereo_ros2 2>&1 | tail -50
}

# ---- Main ----
CMD="${1:-help}"

case "$CMD" in
    scan)
        do_scan
        ;;
    map)
        do_map map
        ;;
    full)
        do_map full
        ;;
    mesh)
        do_map mesh
        ;;
    check)
        do_check
        ;;
    bash|shell)
        do_bash
        ;;
    stop)
        stop_container
        ;;
    logs)
        do_logs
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
