#!/usr/bin/env bash
set -Eeuo pipefail

SESSION="${SESSION:-stereo_product}"
PROJECT_DIR="${PROJECT_DIR:-$HOME/Stereo_ROS2}"
WS="${WS:-$PROJECT_DIR/stereo_ros2_ws}"
PKG_DIR="${PKG_DIR:-$WS/src/stereo_camera_pkg}"
RUN_DIR="${RUN_DIR:-$PROJECT_DIR/runtime_scripts}"
LOG_DIR="${LOG_DIR:-$PROJECT_DIR/runtime_logs}"
TS="$(date +%Y%m%d_%H%M%S)"

LEFT_CAMERA_INDEX="${LEFT_CAMERA_INDEX:-6}"
RIGHT_CAMERA_INDEX="${RIGHT_CAMERA_INDEX:-2}"
WIDTH="${WIDTH:-640}"
HEIGHT="${HEIGHT:-480}"
FPS="${FPS:-15.0}"
CALIBRATION_FILE="${CALIBRATION_FILE:-$PKG_DIR/config/stereo_calibration.yaml}"
STEREO_BASELINE="${STEREO_BASELINE:-0.121628}"
DB_PATH="${DB_PATH:-$HOME/.ros/rtabmap_room_small_imu.db}"
SERIAL_PORT="${SERIAL_PORT:-/dev/ttyUSB0}"
BAUD_RATE="${BAUD_RATE:-500000}"
TIMESTAMP_MODE="${TIMESTAMP_MODE:-host}"
IMU_TOPIC="${IMU_TOPIC:-/imu/data}"
RTABMAP_VIZ="${RTABMAP_VIZ:-true}"
RVIZ="${RVIZ:-false}"
QUEUE_SIZE="${QUEUE_SIZE:-30}"
SYNC_QUEUE_SIZE="${SYNC_QUEUE_SIZE:-30}"
USE_GRAB_RETRIEVE="${USE_GRAB_RETRIEVE:-true}"
APPROX_SYNC="${APPROX_SYNC:-true}"
WAIT_IMU_TO_INIT="${WAIT_IMU_TO_INIT:-true}"
SYNC_SLOP="${SYNC_SLOP:-0.12}"
O3D_PY="${O3D_PY:-$PROJECT_DIR/open3d_venv/bin/python}"
RAW_CLOUD="${RAW_CLOUD:-$PROJECT_DIR/exports/raw_clouds/room_raw.ply}"
CLEAN_CLOUD="${CLEAN_CLOUD:-$PROJECT_DIR/exports/clean_clouds/room_clean_voxel003.ply}"
MESH_FILE="${MESH_FILE:-$PROJECT_DIR/exports/meshes/room_mesh_poisson_d8.ply}"

mkdir -p "$RUN_DIR" "$LOG_DIR" "$PROJECT_DIR/exports/raw_clouds" "$PROJECT_DIR/exports/clean_clouds" "$PROJECT_DIR/exports/meshes" "$PROJECT_DIR/reports"

usage(){
cat <<EOF
Stereo_ROS2 fixed compact runner

Modes:
  run             IMU + RTAB-Map mapping, keep old DB
  fresh           IMU + RTAB-Map mapping, delete old DB first
  localization    IMU + RTAB-Map localization from DB
  no-imu          RTAB-Map mapping without IMU
  imu             Run IMU only in current terminal
  mapping-only    Run mapping with IMU in current terminal
  attach          Attach tmux session
  stop            Stop tmux session
  status          Show tmux/ROS status
  logs            Show latest runtime logs
  check           Check paths/dependencies
  db-viewer       Open rtabmap-databaseViewer DB_PATH
  mesh            Clean RAW_CLOUD then create Poisson mesh
  view-cloud      Open cleaned cloud
  view-mesh       Open mesh

Examples:
  $0 check
  $0 run
  $0 fresh
  $0 stop
EOF
}

need_cmd(){ command -v "$1" >/dev/null 2>&1 || { echo "[ERROR] Missing command: $1" >&2; return 1; }; }

ros_setup(){
  cd "$WS"
  source /opt/ros/humble/setup.bash
  source install/setup.bash
}

write_script(){
  local name="$1"; shift
  local f="$RUN_DIR/${name}.sh"
  cat > "$f" <<EOF
#!/usr/bin/env bash
set -Eeuo pipefail
cd "$WS"
source /opt/ros/humble/setup.bash
source install/setup.bash
$*
EOF
  chmod +x "$f"
  echo "$f"
}

wrap_for_tmux(){
  local name="$1"
  local target="$2"
  local f="$RUN_DIR/${name}_window.sh"
  cat > "$f" <<EOF
#!/usr/bin/env bash
set +e
echo "[INFO] Running: $target"
bash "$target"
status=\$?
echo
echo "[INFO] Process exited with code: \$status"
echo "[INFO] Window kept open for debugging. Logs: $LOG_DIR"
echo "[INFO] Type 'exit' to close this tmux pane."
exec bash -i
EOF
  chmod +x "$f"
  echo "$f"
}

make_imu(){
  write_script "imu_$TS" \
"echo '[INFO] Starting IMU on $SERIAL_PORT @ $BAUD_RATE'
ros2 launch imu_mpu6050_pkg imu.launch.py \\
  serial_port:=$SERIAL_PORT \\
  baud_rate:=$BAUD_RATE \\
  timestamp_mode:=$TIMESTAMP_MODE \\
  2>&1 | tee '$LOG_DIR/imu_$TS.log'"
}

make_mapping(){
  local delete_db="$1" use_imu="$2" imu_args="use_imu:=false"
  [[ "$use_imu" == "true" ]] && imu_args="use_imu:=true imu_topic:=$IMU_TOPIC wait_imu_to_init:=$WAIT_IMU_TO_INIT"
  write_script "mapping_$TS" \
"echo '[INFO] Starting RTAB-Map mapping. DB=$DB_PATH'
ros2 launch stereo_camera_pkg stereo_rtabmap_mapping.launch.py \\
  left_camera_index:=$LEFT_CAMERA_INDEX \\
  right_camera_index:=$RIGHT_CAMERA_INDEX \\
  width:=$WIDTH \\
  height:=$HEIGHT \\
  fps:=$FPS \\
  use_grab_retrieve:=$USE_GRAB_RETRIEVE \\
  calibration_file:=$CALIBRATION_FILE \\
  database_path:=$DB_PATH \\
  delete_db_on_start:=$delete_db \\
  approx_sync:=$APPROX_SYNC \\
  queue_size:=$QUEUE_SIZE \\
sync_queue_size:=$SYNC_QUEUE_SIZE \\
   sync_slop:=$SYNC_SLOP \\
   stereo_baseline:=$STEREO_BASELINE \\
   $imu_args \\
   rtabmap_viz:=$RTABMAP_VIZ \\
   rviz:=$RVIZ \\
   2>&1 | tee '$LOG_DIR/mapping_$TS.log'"
}

make_loc(){
  write_script "localization_$TS" \
"echo '[INFO] Starting RTAB-Map localization. DB=$DB_PATH'
ros2 launch stereo_camera_pkg stereo_rtabmap_localization.launch.py \\
  left_camera_index:=$LEFT_CAMERA_INDEX \\
  right_camera_index:=$RIGHT_CAMERA_INDEX \\
  width:=$WIDTH \\
  height:=$HEIGHT \\
  fps:=$FPS \\
  use_grab_retrieve:=$USE_GRAB_RETRIEVE \\
  calibration_file:=$CALIBRATION_FILE \\
  database_path:=$DB_PATH \\
  approx_sync:=$APPROX_SYNC \\
  queue_size:=$QUEUE_SIZE \\
sync_queue_size:=$SYNC_QUEUE_SIZE \\
   sync_slop:=$SYNC_SLOP \\
   stereo_baseline:=$STEREO_BASELINE \\
   use_imu:=true \\
   imu_topic:=$IMU_TOPIC \\
   wait_imu_to_init:=$WAIT_IMU_TO_INIT \\
   rtabmap_viz:=$RTABMAP_VIZ \\
   rviz:=$RVIZ \\
   2>&1 | tee '$LOG_DIR/localization_$TS.log'"
}

make_monitor(){
  write_script "monitor_$TS" \
"while true; do
  clear
  date
  echo '--- topics ---'
  ros2 topic list 2>/dev/null | grep -E '(/imu|/odom|/rtabmap|/stereo)' | sort || true
  echo
  echo '--- database ---'
  ls -lh '$DB_PATH' 2>/dev/null || echo 'DB not created yet: $DB_PATH'
  sleep 2
done"
}

start_tmux(){
  local delete_db="$1" use_imu="$2" mode_name="$3"
  need_cmd tmux || { echo "[HINT] sudo apt install tmux -y" >&2; exit 1; }
  if tmux has-session -t "$SESSION" 2>/dev/null; then
    echo "[ERROR] tmux session already exists: $SESSION"
    echo "Run: $0 attach   or   $0 stop"
    exit 1
  fi

  local monitor="$(wrap_for_tmux "monitor_$TS" "$(make_monitor)")"
  if [[ "$mode_name" == "localization" ]]; then
    local imu="$(wrap_for_tmux "imu_$TS" "$(make_imu)")"
    local loc="$(wrap_for_tmux "localization_$TS" "$(make_loc)")"
    tmux new-session -d -s "$SESSION" -n imu "bash '$imu'"
    sleep 3
    tmux new-window -t "$SESSION" -n localization "bash '$loc'"
  elif [[ "$use_imu" == "true" ]]; then
    local imu="$(wrap_for_tmux "imu_$TS" "$(make_imu)")"
    local map="$(wrap_for_tmux "mapping_$TS" "$(make_mapping "$delete_db" true)")"
    tmux new-session -d -s "$SESSION" -n imu "bash '$imu'"
    sleep 3
    tmux new-window -t "$SESSION" -n mapping "bash '$map'"
  else
    local map="$(wrap_for_tmux "mapping_$TS" "$(make_mapping "$delete_db" false)")"
    tmux new-session -d -s "$SESSION" -n mapping "bash '$map'"
  fi
  tmux new-window -t "$SESSION" -n monitor "bash '$monitor'"
  echo "[OK] Started tmux session: $SESSION"
  echo "[OK] Logs: $LOG_DIR"
  echo "[HINT] If a process fails, its tmux window stays open so you can read the actual error."
  [[ -z "${TMUX:-}" ]] && tmux attach -t "$SESSION" || echo "[INFO] Already inside tmux. Attach later with: $0 attach"
}

check_all(){
  echo "========== check =========="
  echo "WS               : $WS"
  echo "CALIBRATION_FILE : $CALIBRATION_FILE"
  echo "DB_PATH          : $DB_PATH"
  echo "SERIAL_PORT      : $SERIAL_PORT"
  echo "O3D_PY           : $O3D_PY"
  [[ -d "$WS" ]] && echo "[OK] workspace exists" || echo "[MISS] workspace: $WS"
  [[ -f "$WS/install/setup.bash" ]] && echo "[OK] install/setup.bash exists" || echo "[MISS] build workspace first: $WS/install/setup.bash"
  [[ -f "$CALIBRATION_FILE" ]] && echo "[OK] calibration exists" || echo "[MISS] calibration: $CALIBRATION_FILE"
  [[ -e "$SERIAL_PORT" ]] && echo "[OK] serial port exists" || echo "[WARN] serial port not found: $SERIAL_PORT"
  command -v tmux >/dev/null 2>&1 && echo "[OK] tmux installed" || echo "[WARN] install tmux: sudo apt install tmux -y"
  if [[ -f "$WS/install/setup.bash" ]]; then
    set +u; ros_setup; set -u
    echo "--- packages ---"
    ros2 pkg list | grep -E 'stereo_camera_pkg|imu_mpu6050_pkg' || true
  fi
}

status_all(){
  echo "========== tmux =========="
  tmux ls 2>/dev/null || echo "No tmux server/session."
  echo "========== ROS2 =========="
  if [[ -f "$WS/install/setup.bash" ]]; then
    set +u; ros_setup; set -u
    ros2 node list 2>/dev/null || true
    ros2 topic list 2>/dev/null | grep -E '(/imu|/odom|/rtabmap|/stereo)' | sort || true
  fi
}

show_logs(){
  echo "========== latest logs =========="
  ls -lt "$LOG_DIR" 2>/dev/null | head -n 20 || true
  echo
  for f in $(ls -t "$LOG_DIR"/*.log 2>/dev/null | head -n 4); do
    echo "----- $f -----"
    tail -n 80 "$f" || true
    echo
  done
}

make_postprocess(){
  local session_name="$1"
  local db_path="$2"
  export_dir="$PROJECT_DIR/exports"
  timestamp="$3"
  
  echo "[INFO] Post-processing mapping session: $session_name"
  
  # Create export directories
  mkdir -p "$export_dir/raw_clouds" "$export_dir/clean_clouds" "$export_dir/meshes"
  
  # Extract point cloud from database
  echo "[INFO] Extracting point cloud from database..."
  rtabmap-export --cloud "$db_path"
  default_exported_cloud="${db_path%.*}_cloud.ply"
  
  if [ -f "$default_exported_cloud" ]; then
    raw_cloud="$export_dir/raw_clouds/raw_${timestamp}.ply"
    mv "$default_exported_cloud" "$raw_cloud"
    echo "-> Extracted raw cloud: $raw_cloud"
  else
    echo "[ERROR] Failed to export point cloud from database"
    return 1
  fi
  
  # Clean point cloud
  echo "[INFO] Cleaning point cloud..."
  clean_cloud="$export_dir/clean_clouds/clean_${timestamp}.ply"
  "$O3D_PY" tools/open3d_clean_pointcloud.py \
    --input "$raw_cloud" \
    --output "$clean_cloud" \
    --voxel-size 0.03 \
    --remove-outliers true \
    --nb-neighbors 20 \
    --std-ratio 2.0 \
    --estimate-normals true \
    --normal-radius 0.15 \
    --normal-max-nn 30
  echo "-> Cleaned cloud: $clean_cloud"
  
  # Create mesh
  echo "[INFO] Creating 3D mesh..."
  mesh_file="$export_dir/meshes/mesh_${timestamp}.ply"
  "$O3D_PY" tools/open3d_mesh_reconstruct.py \
    --input "$clean_cloud" \
    --output "$mesh_file" \
    --method poisson \
    --poisson-depth 8 \
    --density-quantile 0.03
  echo "-> Generated mesh: $mesh_file"
  
  echo "[INFO] Post-processing complete for session: $session_name"
}

mesh(){
  [[ -x "$O3D_PY" ]] || { echo "[ERROR] Open3D python missing: $O3D_PY" >&2; exit 1; }
  [[ -f "$RAW_CLOUD" ]] || { echo "[ERROR] RAW_CLOUD missing: $RAW_CLOUD" >&2; exit 1; }
  cd "$PKG_DIR"
  "$O3D_PY" tools/open3d_clean_pointcloud.py --input "$RAW_CLOUD" --output "$CLEAN_CLOUD" --voxel-size 0.03 --remove-outliers true --nb-neighbors 20 --std-ratio 2.0 --estimate-normals true --normal-radius 0.15 --normal-max-nn 30
  "$O3D_PY" tools/open3d_mesh_reconstruct.py --input "$CLEAN_CLOUD" --output "$MESH_FILE" --method poisson --poisson-depth 8 --density-quantile 0.03
}

cmd="${1:-help}"
case "$cmd" in
  run) start_tmux false true mapping ;;
  fresh) start_tmux true true mapping ;;
  localization) start_tmux false true localization ;;
  no-imu) start_tmux false false mapping ;;
  imu) bash "$(make_imu)" ;;
  mapping-only) bash "$(make_mapping false true)" ;;
  attach) tmux attach -t "$SESSION" ;;
  stop) tmux kill-session -t "$SESSION" 2>/dev/null && echo "[OK] stopped $SESSION" || echo "[INFO] no tmux session: $SESSION" ;;
  status) status_all ;;
  logs) show_logs ;;
  check) check_all ;;
  db-viewer) need_cmd rtabmap-databaseViewer; rtabmap-databaseViewer "$DB_PATH" ;;
  mesh) mesh ;;
  view-cloud) cd "$PKG_DIR"; "$O3D_PY" tools/open3d_viewer.py --file "$CLEAN_CLOUD" ;;
  view-mesh) cd "$PKG_DIR"; "$O3D_PY" tools/open3d_viewer.py --file "$MESH_FILE" ;;
  help|-h|--help) usage ;;
  *) echo "[ERROR] unknown command: $cmd" >&2; usage; exit 1 ;;
esac
