#!/usr/bin/env bash
set -euo pipefail

DB="${1:-$HOME/.ros/rtabmap_stereo_mapping.db}"

case "$DB" in
  "~/"*) DB="$HOME/${DB#~/}" ;;
esac

echo "========== RTAB-Map Database Export Helper =========="
echo "Database: $DB"

if [ ! -f "$DB" ]; then
  echo "[ERROR] Database file not found."
  echo "Run mapping first, or pass a valid database path:"
  echo "  $0 /path/to/rtabmap.db"
  exit 1
fi

echo ""
echo "[INFO] Available RTAB-Map tools:"

if command -v rtabmap-databaseViewer >/dev/null 2>&1; then
  echo "  [OK] rtabmap-databaseViewer: $(command -v rtabmap-databaseViewer)"
else
  echo "  [MISS] rtabmap-databaseViewer"
fi

if command -v rtabmap-export >/dev/null 2>&1; then
  echo "  [OK] rtabmap-export: $(command -v rtabmap-export)"
else
  echo "  [MISS] rtabmap-export"
fi

echo ""
echo "[INFO] Recommended export workflow:"
echo "  1. Open the database with rtabmap-databaseViewer."
echo "  2. Inspect graph, constraints, poses, scans/clouds."
echo "  3. Use the GUI export menu to export point cloud / poses / map data."

if command -v rtabmap-export >/dev/null 2>&1; then
  echo ""
  echo "[INFO] rtabmap-export exists. Check supported options with:"
  echo "  rtabmap-export --help"
  echo ""
  echo "[INFO] Example pattern, depending on installed RTAB-Map version:"
  echo "  rtabmap-export --cloud --output cloud.ply \"$DB\""
  echo ""
  echo "[NOTE] CLI options differ by RTAB-Map build, so this script does not auto-export."
fi

if command -v rtabmap-databaseViewer >/dev/null 2>&1; then
  echo ""
  echo "[INFO] Opening database viewer..."
  rtabmap-databaseViewer "$DB"
else
  echo ""
  echo "[WARN] rtabmap-databaseViewer not found."
  echo "Install standalone RTAB-Map tools if needed, or use databaseViewer from RTAB-Map."
fi
