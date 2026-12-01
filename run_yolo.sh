#!/usr/bin/env bash
set -e

WS_DIR="$HOME/bumperbot_ws"
YOLO_MODEL="$WS_DIR/ModelAI/results/runs/yolo26n_warehouse_gazebo/weights/best.pt"

echo "============================================================"
echo "  BUMPERBOT NAV2 + YOLO26n (DETECT & DEM VAT THE)"
echo "============================================================"
echo "  Model   : $YOLO_MODEL"
echo "  RViz    : Image -> /detector/image"
echo "            MarkerArray -> /detector/markers"
echo "  Dem JSON: ros2 topic echo /detector/counts"
echo "============================================================"

# Don sach tien trinh Gazebo / bridge cu neu con sot
pkill -9 -f "ign gazebo|gz sim|parameter_bridge|ruby" 2>/dev/null || true
sleep 1

source /opt/ros/humble/setup.bash
source "$WS_DIR/install/setup.bash"
source "$WS_DIR/.venv/bin/activate"

exec ros2 launch bumperbot_bringup simulated_navigation.launch.py \
    enable_counter:=true \
    yolo_model:="$YOLO_MODEL" \
    confidence:=0.45 \
    min_hits:=2 \
    max_hz:=5.0 \
    "$@"
