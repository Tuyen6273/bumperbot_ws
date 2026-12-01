#!/usr/bin/env bash
set -e

WS_DIR="$HOME/bumperbot_ws"
FAST_RCNN_CKPT="$WS_DIR/ModelAI/results2/best.pt"

echo "============================================================"
echo "  BUMPERBOT NAV2 + FAST R-CNN"
echo "============================================================"
echo "  Checkpoint : $FAST_RCNN_CKPT"
echo "  RViz       : Image -> /camera/detections/image"
echo "  Phong to   : ros2 run rqt_image_view rqt_image_view /camera/detections/image"
echo "============================================================"

# Don sach tien trinh Gazebo / bridge cu neu con sot
pkill -9 -f "ign gazebo|gz sim|parameter_bridge|ruby" 2>/dev/null || true
sleep 1

source /opt/ros/humble/setup.bash
source "$WS_DIR/install/setup.bash"
source "$WS_DIR/.venv/bin/activate"

# Bat buoc de nap OpenCV he thong co cv2.ximgproc (Selective Search)
export PYTHONNOUSERSITE=1

exec ros2 launch bumperbot_bringup simulated_navigation.launch.py \
    enable_counter:=false \
    checkpoint:="$FAST_RCNN_CKPT" \
    architecture:=fast_rcnn \
    "$@"
