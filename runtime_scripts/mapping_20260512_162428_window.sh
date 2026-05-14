#!/usr/bin/env bash
set +e
echo "[INFO] Running: /home/loc_nguyen/Stereo_ROS2/runtime_scripts/mapping_20260512_162428.sh"
bash "/home/loc_nguyen/Stereo_ROS2/runtime_scripts/mapping_20260512_162428.sh"
status=$?
echo
echo "[INFO] Process exited with code: $status"
echo "[INFO] Window kept open for debugging. Logs: /home/loc_nguyen/Stereo_ROS2/runtime_logs"
echo "[INFO] Type 'exit' to close this tmux pane."
exec bash -i
