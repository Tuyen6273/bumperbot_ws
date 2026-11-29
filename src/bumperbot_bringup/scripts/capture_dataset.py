#!/usr/bin/env python3
"""Script thu thập ảnh từ /camera/image_raw trong Gazebo để tự train model YOLO / Faster R-CNN.

Phím điều khiển trên cửa sổ xem trước:
- SPACE hoặc 's': Chụp lưu ngay 1 ảnh.
- 'a': Bật/tắt chế độ tự động chụp mỗi `interval` giây (mặc định 1.0s).
- 'q' hoặc ESC: Thoát.
"""

from pathlib import Path
from time import monotonic

import cv2
import numpy as np
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image


class DatasetCapturer(Node):
    def __init__(self):
        super().__init__('dataset_capturer')

        default_out = str(Path.home() / 'bumperbot_ws' / 'dataset' / 'images')
        self.output_dir = Path(self.declare_parameter('output_dir', default_out).value).expanduser()
        self.interval = float(self.declare_parameter('interval', 1.0).value)
        self.auto_mode = bool(self.declare_parameter('auto', False).value)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Tự động đếm tiếp từ số thứ tự lớn nhất hiện có để không ghi đè ảnh cũ
        existing = sorted(self.output_dir.glob('img_*.jpg'))
        self.counter = int(existing[-1].stem.split('_')[-1]) + 1 if existing else 1
        self.saved_this_session = 0
        self.last_auto_save = 0.0
        self.latest_frame = None

        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(Image, '/camera/image_raw', self.image_callback, qos)
        self.create_timer(0.03, self.ui_tick)

        self.get_logger().info(f'Lưu ảnh vào: {self.output_dir}')
        self.get_logger().info('Phím: [SPACE/s] Chụp | [a] Bật/tắt Auto | [q] Thoát')

    def image_callback(self, msg: Image):
        raw = np.frombuffer(msg.data, dtype=np.uint8)
        img = raw.reshape((msg.height, msg.step))[:, : msg.width * 3]
        img = img.reshape((msg.height, msg.width, 3))
        if msg.encoding == 'rgb8':
            self.latest_frame = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
        elif msg.encoding == 'bgr8':
            self.latest_frame = img.copy()

    def save_frame(self):
        if self.latest_frame is None:
            return
        path = self.output_dir / f'img_{self.counter:04d}.jpg'
        cv2.imwrite(str(path), self.latest_frame)
        self.counter += 1
        self.saved_this_session += 1
        self.get_logger().info(f'Đã lưu {path.name} (phiên này: {self.saved_this_session} ảnh)')

    def ui_tick(self):
        if self.latest_frame is None:
            return

        now = monotonic()
        if self.auto_mode and (now - self.last_auto_save >= self.interval):
            self.save_frame()
            self.last_auto_save = now

        preview = self.latest_frame.copy()
        mode_text = f'AUTO ({self.interval:.1f}s)' if self.auto_mode else 'MANUAL (SPACE)'
        hud = f'Saved: {self.saved_this_session} | Mode: {mode_text} | [a] Auto [q] Quit'
        cv2.rectangle(preview, (0, 0), (preview.shape[1], 30), (20, 20, 20), -1)
        cv2.putText(
            preview,
            hud,
            (8, 20),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 255, 120) if self.auto_mode else (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
        cv2.imshow('Gazebo Camera Capture', preview)
        key = cv2.waitKey(1) & 0xFF
        if key in (ord(' '), ord('s')):
            self.save_frame()
        elif key == ord('a'):
            self.auto_mode = not self.auto_mode
            self.last_auto_save = 0.0
            self.get_logger().info(f'Chế độ tự động chụp: {"BẬT" if self.auto_mode else "TẮT"}')
        elif key in (ord('q'), 27):
            raise KeyboardInterrupt


def main():
    rclpy.init()
    node = DatasetCapturer()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        cv2.destroyAllWindows()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
