#!/usr/bin/env bash
set -Eeuo pipefail

# ============================================================
# deploy_to_remote.sh — Deploy Stereo_ROS2 Docker to remote
#                       Ubuntu 22.04 machine via SSH
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_NAME="Stereo_ROS2"
DOCKER_IMAGE="stereo_ros2:latest"
REMOTE_DIR="~/Stereo_ROS2"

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

# ---- Usage ----
usage() {
    cat <<EOF
${BOLD}deploy_to_remote.sh${NC} — Deploy Stereo_ROS2 via Docker to remote Ubuntu 22.04

${BOLD}Usage:${NC}
  $0 --host <IP> --user <USER> [--password <PASS>] [OPTIONS]

${BOLD}Required:${NC}
  --host, -H <IP>          Remote machine IP address
  --user, -u <USER>        SSH username

${BOLD}Authentication (choose one):${NC}
  --password, -p <PASS>    SSH password (uses sshpass)
  --key, -k <PATH>         SSH private key path (default: ~/.ssh/id_rsa)

${BOLD}Options:${NC}
  --port, -P <PORT>        SSH port (default: 22)
  --remote-dir, -d <DIR>   Remote project directory (default: ~/Stereo_ROS2)
  --left, -l <INDEX>       Left camera index (default: 6)
  --right, -r <INDEX>      Right camera index (default: 2)
  --imu                    Enable IMU (Arduino MPU6050)
  --serial-port <DEV>      IMU serial port (default: /dev/ttyUSB0)
  --step <STEP>            Run specific step:
                             setup     Install Docker + deps on remote
                             copy      Copy project files to remote
                             build     Build Docker image on remote
                             run       Start pipeline
                             all       Everything (default)

${BOLD}Examples:${NC}
  # Deploy with SSH key
  $0 --host 192.168.1.100 --user ubuntu

  # Deploy with password
  $0 --host 192.168.1.100 --user ubuntu --password mypass

  # Deploy + run with specific camera indices
  $0 --host 192.168.1.100 --user ubuntu --left 6 --right 2

  # Only setup Docker on remote
  $0 --host 192.168.1.100 --user ubuntu --step setup

  # Only copy + build (don't run yet)
  $0 --host 192.168.1.100 --user ubuntu --step copy,build

  # Deploy with IMU enabled
  $0 --host 192.168.1.100 --user ubuntu --imu --serial-port /dev/ttyACM0
EOF
}

# ---- Parse arguments ----
HOST=""
SSH_USER=""
SSH_PASS=""
SSH_KEY="${HOME}/.ssh/id_rsa"
SSH_PORT="22"
REMOTE_DIR="~/Stereo_ROS2"
LEFT_INDEX="6"
RIGHT_INDEX="2"
USE_IMU="false"
SERIAL_PORT="/dev/ttyUSB0"
STEPS="all"
AUTH_METHOD=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --host|-H) HOST="$2"; shift 2 ;;
        --user|-u) SSH_USER="$2"; shift 2 ;;
        --password|-p) SSH_PASS="$2"; AUTH_METHOD="password"; shift 2 ;;
        --key|-k) SSH_KEY="$2"; AUTH_METHOD="key"; shift 2 ;;
        --port|-P) SSH_PORT="$2"; shift 2 ;;
        --remote-dir|-d) REMOTE_DIR="$2"; shift 2 ;;
        --left|-l) LEFT_INDEX="$2"; shift 2 ;;
        --right|-r) RIGHT_INDEX="$2"; shift 2 ;;
        --imu) USE_IMU="true"; shift ;;
        --serial-port) SERIAL_PORT="$2"; shift 2 ;;
        --step) STEPS="$2"; shift 2 ;;
        --help|-h) usage; exit 0 ;;
        *) error "Unknown option: $1"; usage; exit 1 ;;
    esac
done

if [ -z "$HOST" ] || [ -z "$SSH_USER" ]; then
    error "--host and --user are required."
    usage
    exit 1
fi

if [ -z "$AUTH_METHOD" ]; then
    # Auto-detect: password if pass given, else key
    if [ -n "${SSH_PASS:-}" ]; then
        AUTH_METHOD="password"
    else
        AUTH_METHOD="key"
        if [ ! -f "$SSH_KEY" ]; then
            error "No SSH key at $SSH_KEY and no --password given."
            info "Generate one with: ssh-keygen -t rsa"
            info "Or use: --password <your_password>"
            exit 1
        fi
    fi
fi

# ---- Build SSH command ----
if [ "$AUTH_METHOD" = "password" ]; then
    if ! command -v sshpass &>/dev/null; then
        warn "Installing sshpass locally..."
        sudo apt-get update -qq && sudo apt-get install -y -qq sshpass 2>/dev/null || {
            error "Failed to install sshpass. Install manually: sudo apt install sshpass"
            exit 1
        }
    fi
    SSH_CMD="sshpass -p '${SSH_PASS}' ssh -o StrictHostKeyChecking=no -p ${SSH_PORT}"
    SCP_CMD="sshpass -p '${SSH_PASS}' scp -o StrictHostKeyChecking=no -P ${SSH_PORT}"
else
    SSH_CMD="ssh -i ${SSH_KEY} -o StrictHostKeyChecking=no -p ${SSH_PORT}"
    SCP_CMD="scp -i ${SSH_KEY} -o StrictHostKeyChecking=no -P ${SSH_PORT}"
fi

# Test connection
info "Testing SSH connection to ${SSH_USER}@${HOST}:${SSH_PORT}..."
if ! ${SSH_CMD} "${SSH_USER}@${HOST}" 'echo "SSH_OK"' 2>/dev/null; then
    error "Cannot connect to ${SSH_USER}@${HOST}:${SSH_PORT}"
    exit 1
fi
info "SSH connection OK."

# ---- Check remote OS ----
REMOTE_OS=$(eval "${SSH_CMD} \"${SSH_USER}@${HOST}\" 'lsb_release -rs 2>/dev/null || echo unknown'" 2>/dev/null)
info "Remote OS: Ubuntu ${REMOTE_OS}"

# ---- Step 1: Setup remote (Docker) ----
step_setup() {
    banner "Step: Remote Setup (Docker + Dependencies)"

    info "Checking Docker on remote..."
    local has_docker
    has_docker=$(eval "${SSH_CMD} \"${SSH_USER}@${HOST}\" 'command -v docker >/dev/null 2>&1 && echo yes || echo no'" 2>/dev/null)

    if [ "$has_docker" = "yes" ]; then
        local docker_ver
        docker_ver=$(eval "${SSH_CMD} \"${SSH_USER}@${HOST}\" 'docker --version 2>/dev/null'" 2>/dev/null)
        info "Docker already installed: ${docker_ver}"
    else
        warn "Docker not found. Installing Docker + Docker Compose on remote..."

        eval "${SSH_CMD} \"${SSH_USER}@${HOST}\"" "bash -s" << 'DOCKER_SETUP'
            set -e
            echo "=== Installing Docker ==="
            sudo apt-get update -qq
            sudo apt-get install -y -qq ca-certificates curl
            sudo install -m 0755 -d /etc/apt/keyrings
            sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
            sudo chmod a+r /etc/apt/keyrings/docker.asc
            echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
                sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
            sudo apt-get update -qq
            sudo apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
            sudo usermod -aG docker "$USER"
            echo "Docker installed."

            echo "=== Installing v4l-utils ==="
            sudo apt-get install -y -qq v4l-utils usbutils
DOCKER_SETUP

        info "Docker installed on remote."
        warn ">> You may need to log out/in on remote for docker group to take effect."
        warn ">> Or use: newgrp docker"
    fi
}

# ---- Step 2: Copy project files ----
step_copy() {
    banner "Step: Copy Project Files to Remote"

    info "Cleaning local __pycache__..."
    find "$SCRIPT_DIR" -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true
    find "$SCRIPT_DIR" -type f -name '*.pyc' -delete 2>/dev/null || true

    info "Copying to ${SSH_USER}@${HOST}:${REMOTE_DIR}..."
    # Ensure remote dir exists
    eval "${SSH_CMD} \"${SSH_USER}@${HOST}\" 'mkdir -p ${REMOTE_DIR}'" 2>/dev/null

    # Copy only what's needed for Docker build
    # (.dockerignore filters out build artifacts, cache, runtime outputs)
    eval "${SCP_CMD} -r" \
        "${SCRIPT_DIR}/Dockerfile" \
        "${SCRIPT_DIR}/docker-compose.yml" \
        "${SCRIPT_DIR}/docker-entrypoint.sh" \
        "${SCRIPT_DIR}/.dockerignore" \
        "${SCRIPT_DIR}/run_stereo.sh" \
        "${SCRIPT_DIR}/scripts/" \
        "${SCRIPT_DIR}/stereo_ros2_ws/src/" \
        "${SSH_USER}@${HOST}:${REMOTE_DIR}/" 2>&1 | tail -3

    info "Files copied to remote."
}

# ---- Step 3: Build Docker image ----
step_build() {
    banner "Step: Build Docker Image on Remote"

    info "Building '${DOCKER_IMAGE}' on remote..."
    info "This may take 10-20 minutes (downloading ~2GB base image + compiling)..."
    echo ""

    eval "${SSH_CMD} \"${SSH_USER}@${HOST}\"" "bash -s" << BUILD
        set -e
        cd "${REMOTE_DIR}"
        echo "=== Starting Docker build ==="
        docker build -t ${DOCKER_IMAGE} .
        echo "=== Build complete ==="
        echo ""
        echo "Image size:"
        docker images ${DOCKER_IMAGE}
BUILD

    info "Docker image built successfully."
}

# ---- Step 4: Verify ----
step_verify() {
    banner "Step: Verify Docker Image"

    info "Running environment check inside container..."
    eval "${SSH_CMD} \"${SSH_USER}@${HOST}\"" "bash -s" << VERIFY
        set -e
        cd "${REMOTE_DIR}"
        docker compose run --rm stereo check 2>&1
VERIFY
}

# ---- Step 5: Run pipeline ----
step_run() {
    banner "Step: Run Stereo Pipeline"

    info "Camera: LEFT=${LEFT_INDEX}  RIGHT=${RIGHT_INDEX}"
    if [ "$USE_IMU" = "true" ]; then
        info "IMU: enabled (${SERIAL_PORT})"
    fi

    echo ""
    warn "================================================"
    warn "  Controls:"
    warn "    Press Ctrl+C to stop mapping + post-process"
    warn "    Move camera slowly for best results"
    warn "================================================"
    echo ""

    eval "${SSH_CMD} \"${SSH_USER}@${HOST}\"" "bash -s" << RUN
        set -e
        cd "${REMOTE_DIR}"
        export LEFT_INDEX="${LEFT_INDEX}"
        export RIGHT_INDEX="${RIGHT_INDEX}"
        export USE_IMU="${USE_IMU}"
        export SERIAL_PORT="${SERIAL_PORT}"
        export CMD="map"
        docker compose up --abort-on-container-exit
RUN

    info "Pipeline finished. Check remote ${REMOTE_DIR}/exports/ for output."
}

# ---- Execute steps ----
IFS=',' read -ra STEP_LIST <<< "$STEPS"

for step in "${STEP_LIST[@]}"; do
    step=$(echo "$step" | xargs) # trim whitespace
    case "$step" in
        all)
            step_setup
            step_copy
            step_build
            step_verify
            ;;
        setup)
            step_setup
            ;;
        copy)
            step_copy
            ;;
        build)
            step_build
            ;;
        verify)
            step_verify
            ;;
        run)
            step_run
            ;;
        *)
            error "Unknown step: $step"
            usage
            exit 1
            ;;
    esac
done

echo ""
banner "Deployment Complete"
info "Project on remote: ${SSH_USER}@${HOST}:${REMOTE_DIR}"
info ""
info "Quick commands on remote:"
info "  cd ${REMOTE_DIR}"
info "  ./run_stereo.sh check           # Verify environment"
info "  ./run_stereo.sh scan            # Detect cameras"
info "  LEFT_INDEX=${LEFT_INDEX} RIGHT_INDEX=${RIGHT_INDEX} ./run_stereo.sh map  # Start mapping"
info "  ./run_stereo.sh bash            # Interactive shell"
info ""
info "Output will appear in ${REMOTE_DIR}/exports/"
