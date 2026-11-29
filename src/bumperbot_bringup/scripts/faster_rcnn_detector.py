#!/usr/bin/env python3

from array import array
from math import isfinite
from pathlib import Path
from time import monotonic

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image

import torch
from torch.nn.modules.utils import consume_prefix_in_state_dict_if_present
from torchvision.models import get_model
from torchvision.utils import draw_bounding_boxes


def load_model(checkpoint_path, architecture, max_size):
    checkpoint = torch.load(
        Path(checkpoint_path).expanduser(), map_location='cpu', weights_only=True
    )
    state_dict = checkpoint
    if isinstance(checkpoint, dict):
        for key in ('model_state_dict', 'state_dict', 'model'):
            if key in checkpoint:
                state_dict = checkpoint[key]
                break

    if not isinstance(state_dict, dict):
        raise ValueError('Lưu checkpoint bằng torch.save(model.state_dict(), đường_dẫn).')

    consume_prefix_in_state_dict_if_present(state_dict, 'module.')
    if architecture == 'fast_rcnn':
        from fast_rcnn import FastRCNN

        classifier = state_dict.get('cls.weight')
        if not isinstance(classifier, torch.Tensor) or classifier.ndim != 2:
            raise ValueError('Checkpoint thiếu trọng số lớp phân loại của Fast R-CNN.')
        num_classes = classifier.shape[0]
        model = FastRCNN(num_classes)
        names = checkpoint.get('names', checkpoint.get('class_names'))
        if (isinstance(names, (list, tuple)) and len(names) == num_classes - 1
                and all(isinstance(name, str) for name in names)):
            model.class_names = ['background', *names]
    else:
        classifier = state_dict.get('roi_heads.box_predictor.cls_score.weight')
        if not isinstance(classifier, torch.Tensor) or classifier.ndim != 2:
            raise ValueError('Checkpoint thiếu trọng số lớp phân loại của Faster R-CNN.')
        model = get_model(
            architecture, weights=None, weights_backbone=None,
            num_classes=classifier.shape[0], max_size=max_size,
        )
    try:
        model.load_state_dict(state_dict)
    except RuntimeError as error:
        raise ValueError(
            f'Checkpoint không khớp {architecture}. '
            'Đặt architecture theo model đã dùng để train.'
        ) from error
    return model.eval()


def image_to_rgb(msg):
    if msg.encoding not in ('rgb8', 'bgr8'):
        raise ValueError(f'Camera gửi {msg.encoding}, node cần rgb8 hoặc bgr8.')

    row_size = msg.width * 3
    if not msg.width or not msg.height or msg.step < row_size:
        raise ValueError('Kích thước hoặc stride ảnh không hợp lệ.')
    if len(msg.data) != msg.height * msg.step:
        raise ValueError('Kích thước dữ liệu ảnh không khớp với thông tin ảnh.')

    rows = torch.frombuffer(msg.data, dtype=torch.uint8).view(msg.height, msg.step)
    pixels = rows[:, :row_size].reshape(msg.height, msg.width, 3)
    if msg.encoding == 'bgr8':
        pixels = pixels.flip(-1)
    return pixels.permute(2, 0, 1)


class FasterRCNNDetector(Node):
    def __init__(self):
        super().__init__('faster_rcnn_detector')
        checkpoint = self.declare_parameter('checkpoint', '').value
        architecture = self.declare_parameter('architecture', 'fasterrcnn_resnet50_fpn').value
        max_hz = self.declare_parameter('max_hz', 3.0).value
        max_size = self.declare_parameter('max_size', 640).value
        cpu_threads = self.declare_parameter('cpu_threads', 2).value
        self.score_threshold = self.declare_parameter('score_threshold', 0.5).value

        if not checkpoint:
            raise ValueError('Cần truyền tham số checkpoint tới file trọng số.')
        if not isfinite(max_hz) or max_hz <= 0 or max_size <= 0 or cpu_threads <= 0:
            raise ValueError('max_hz, max_size và cpu_threads phải là số dương hữu hạn.')
        if not 0 <= self.score_threshold <= 1:
            raise ValueError('score_threshold phải nằm trong khoảng từ 0 đến 1.')

        self.interval = 1.0 / max_hz
        self.next_inference = 0.0
        torch.set_num_threads(cpu_threads)
        self.use_fast_rcnn = architecture == 'fast_rcnn'
        self.model = load_model(checkpoint, architecture, max_size)
        names = getattr(self.model, 'class_names', ['background'])
        self.class_names = self.declare_parameter('class_names', names).value

        self.annotated = self.create_publisher(Image, '/camera/detections/image', 1)
        self.create_subscription(
            Image, '/camera/image_raw', self.detect,
            QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT),
        )
        self.get_logger().info(f'Đã nạp {architecture} trên CPU, tối đa {max_hz:g} ảnh/giây.')

    @torch.inference_mode()
    def detect(self, msg):
        now = monotonic()
        if now < self.next_inference:
            return
        self.next_inference = now + self.interval

        try:
            frame = image_to_rgb(msg)
        except ValueError as error:
            self.get_logger().warning(str(error), throttle_duration_sec=5.0)
            return

        if self.use_fast_rcnn:
            prediction = self.model.predict(frame, self.score_threshold)
        else:
            image = frame.to(torch.float32).div_(255)
            prediction = self.model([image])[0]
        selected = prediction['scores'] >= self.score_threshold
        boxes = prediction['boxes'][selected]
        if len(boxes):
            labels = []
            for class_id, score in zip(
                prediction['labels'][selected].tolist(),
                prediction['scores'][selected].tolist(),
            ):
                name = (
                    self.class_names[class_id]
                    if class_id < len(self.class_names) else str(class_id)
                )
                labels.append(f'{name} {score:.0%}')
            frame = draw_bounding_boxes(frame, boxes, labels=labels, colors='lime', width=2)

        pixels = frame.permute(1, 2, 0).contiguous().numpy()
        self.annotated.publish(Image(
            header=msg.header, height=msg.height, width=msg.width, encoding='rgb8',
            step=msg.width * 3, data=array('B', pixels.tobytes()),
        ))


def main():
    rclpy.init()
    node = None
    try:
        node = FasterRCNNDetector()
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
