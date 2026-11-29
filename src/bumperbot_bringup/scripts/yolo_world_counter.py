#!/usr/bin/env python3
"""Node ROS 2 nhận diện vật thể bằng YOLO-World và đếm số lượng chống trùng lặp.

Kết hợp:
- Camera (/camera/image_raw, /camera/camera_info): detect bounding box + tính góc ngang.
- LiDAR (/scan): đo khoảng cách chính xác tới vật thể trong vùng góc bounding box.
- TF2 (laser_link -> map): quy đổi vị trí vật sang tọa độ cố định trên bản đồ để
  chống đếm trùng dù robot đi vòng qua cùng một vật nhiều lần.

Topics xuất bản:
- /detector/image   (sensor_msgs/Image): ảnh vẽ bounding box + bảng tổng hợp số lượng.
- /detector/markers (visualization_msgs/MarkerArray): ghim vị trí + tên vật lên RViz.
- /detector/counts  (std_msgs/String): thống kê dạng JSON.
"""

from array import array
from dataclasses import dataclass
import json
import math
from time import monotonic

import cv2
import numpy as np
import rclpy
from rclpy.duration import Duration
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from rclpy.time import Time
from sensor_msgs.msg import CameraInfo, Image, LaserScan
from std_msgs.msg import String
from tf2_ros import Buffer, TransformException, TransformListener
from visualization_msgs.msg import Marker, MarkerArray


DEFAULT_CLASSES = [
    'cardboard box',
    'shelf',
    'pallet jack',
    'bucket',
    'trash can',
]


@dataclass
class TrackedObject:
    obj_id: int
    label: str
    x: float
    y: float
    hits: int = 1
    confirmed: bool = False


class YoloWorldCounter(Node):
    def __init__(self):
        super().__init__('yolo_world_counter')

        model_name = self.declare_parameter('model', 'yolov8s-worldv2.pt').value
        classes = list(self.declare_parameter('classes', DEFAULT_CLASSES).value)
        self.confidence = float(self.declare_parameter('confidence', 0.30).value)
        max_hz = float(self.declare_parameter('max_hz', 2.5).value)
        self.merge_radius = float(self.declare_parameter('merge_radius', 0.75).value)
        self.min_hits = int(self.declare_parameter('min_hits', 3).value)
        self.max_distance = float(self.declare_parameter('max_detect_distance', 6.0).value)
        self.target_frame = str(self.declare_parameter('target_frame', 'map').value)
        self.camera_offset_x = float(self.declare_parameter('camera_offset_x', 0.23).value)

        self.interval = 1.0 / max(max_hz, 0.1)
        self.next_inference = 0.0

        # Thông số nội camera (sẽ cập nhật tự động từ /camera/camera_info)
        self.fx = 467.74
        self.cx = 320.0
        self.latest_scan = None
        self.tracked_objects: list[TrackedObject] = []
        self.next_obj_id = 1
        self.per_class_index: dict[str, int] = {}

        self.get_logger().info(f'Đang nạp model YOLO: {model_name}')
        from ultralytics import YOLO, YOLOWorld

        if 'world' in str(model_name).lower():
            self.model = YOLOWorld(model_name)
            if classes:
                self.model.set_classes(classes)
        else:
            self.model = YOLO(model_name)
        loaded_names = list(self.model.names.values()) if isinstance(self.model.names, dict) else list(self.model.names)
        self.get_logger().info(
            f'Model YOLO đã sẵn sàng ({len(loaded_names)} lớp: {loaded_names})! Đang chờ ảnh từ /camera/image_raw...'
        )

        # TF2 để chuyển tọa độ từ laser_link sang map
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)

        sensor_qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(Image, '/camera/image_raw', self.image_callback, sensor_qos)
        self.create_subscription(CameraInfo, '/camera/camera_info', self.camera_info_callback, 10)
        self.create_subscription(LaserScan, '/scan', self.scan_callback, sensor_qos)

        self.image_pub = self.create_publisher(Image, '/detector/image', 10)
        self.marker_pub = self.create_publisher(MarkerArray, '/detector/markers', 10)
        self.counts_pub = self.create_publisher(String, '/detector/counts', 10)

    def camera_info_callback(self, msg: CameraInfo):
        if len(msg.k) >= 3 and msg.k[0] > 0.0:
            self.fx = float(msg.k[0])
            self.cx = float(msg.k[2])

    def scan_callback(self, msg: LaserScan):
        self.latest_scan = msg

    def image_to_bgr(self, msg: Image) -> np.ndarray:
        raw = np.frombuffer(msg.data, dtype=np.uint8)
        img = raw.reshape((msg.height, msg.step))[:, : msg.width * 3]
        img = img.reshape((msg.height, msg.width, 3))
        if msg.encoding == 'rgb8':
            return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
        if msg.encoding == 'bgr8':
            return img.copy()
        raise ValueError(f'Encoding không hỗ trợ: {msg.encoding}')

    def estimate_point_in_laser_frame(self, x1: float, x2: float):
        """Tìm tọa độ (x, y) của vật trong hệ laser_link bằng cách chiếu tia LiDAR."""
        scan = self.latest_scan
        if scan is None or not scan.ranges:
            return None

        # Thu hẹp vùng ngang vào 50% chính giữa bounding box để tránh tia nền phía sau
        width = x2 - x1
        u_left = x1 + 0.25 * width
        u_right = x2 - 0.25 * width
        angle_max = -math.atan2(u_left - self.cx, self.fx)
        angle_min = -math.atan2(u_right - self.cx, self.fx)
        if angle_min > angle_max:
            angle_min, angle_max = angle_max, angle_min

        ranges = np.asarray(scan.ranges, dtype=np.float32)
        angles = scan.angle_min + np.arange(len(ranges), dtype=np.float32) * scan.angle_increment

        valid = np.isfinite(ranges) & (ranges >= max(scan.range_min, 0.15)) & (ranges <= self.max_distance)
        if not np.any(valid):
            return None

        r_valid = ranges[valid]
        a_valid = angles[valid]

        x_l = r_valid * np.cos(a_valid)
        y_l = r_valid * np.sin(a_valid)

        # Quy đổi sang hệ camera_link (nằm trước laser_link một đoạn camera_offset_x)
        x_c = x_l - self.camera_offset_x
        y_c = y_l
        in_front = x_c > 0.05
        if not np.any(in_front):
            return None

        x_l = x_l[in_front]
        y_l = y_l[in_front]
        x_c = x_c[in_front]
        y_c = y_c[in_front]

        bearing_cam = np.arctan2(y_c, x_c)
        in_box = (bearing_cam >= angle_min) & (bearing_cam <= angle_max)
        if not np.any(in_box):
            return None

        x_hit = x_l[in_box]
        y_hit = y_l[in_box]
        dists = np.hypot(x_hit, y_hit)

        # Lấy phân vị thứ 25 để bám vào mặt trước vật thể, tránh tia lọt ra tường phía sau
        idx = int(np.argsort(dists)[max(0, int(0.25 * (len(dists) - 1)))])
        return float(x_hit[idx]), float(y_hit[idx]), float(dists[idx])

    def laser_point_to_map(self, x_l: float, y_l: float, scan_frame: str):
        """Biến đổi điểm 2D từ laser_link sang hệ map bằng TF2."""
        for frame in (self.target_frame, 'odom'):
            try:
                tf = self.tf_buffer.lookup_transform(
                    frame,
                    scan_frame,
                    Time(),
                    timeout=Duration(seconds=0.05),
                )
                q = tf.transform.rotation
                yaw = math.atan2(
                    2.0 * (q.w * q.z + q.x * q.y),
                    1.0 - 2.0 * (q.y * q.y + q.z * q.z),
                )
                cos_y = math.cos(yaw)
                sin_y = math.sin(yaw)
                mx = tf.transform.translation.x + cos_y * x_l - sin_y * y_l
                my = tf.transform.translation.y + sin_y * x_l + cos_y * y_l
                return mx, my, frame
            except TransformException:
                continue
        return None

    def register_detection(self, label: str, mx: float, my: float):
        """Gộp các phát hiện cùng lớp trong bán kính merge_radius để chống đếm trùng."""
        best_obj = None
        best_dist = self.merge_radius
        for obj in self.tracked_objects:
            if obj.label != label:
                continue
            dist = math.hypot(obj.x - mx, obj.y - my)
            if dist < best_dist:
                best_dist = dist
                best_obj = obj

        if best_obj is not None:
            # Cập nhật trung bình trượt tọa độ cho ổn định
            w = min(best_obj.hits, 10)
            best_obj.x = (best_obj.x * w + mx) / (w + 1)
            best_obj.y = (best_obj.y * w + my) / (w + 1)
            best_obj.hits += 1
            if not best_obj.confirmed and best_obj.hits >= self.min_hits:
                best_obj.confirmed = True
                self.per_class_index[label] = self.per_class_index.get(label, 0) + 1
                best_obj.obj_id = self.per_class_index[label]
                self.get_logger().info(
                    f'[ĐẾM MỚI] {label} #{best_obj.obj_id} tại map=({best_obj.x:.2f}, {best_obj.y:.2f}) '
                    f'| Tổng đã đếm: {self.total_confirmed()}'
                )
            return best_obj

        new_obj = TrackedObject(obj_id=0, label=label, x=mx, y=my, hits=1, confirmed=self.min_hits <= 1)
        if new_obj.confirmed:
            self.per_class_index[label] = self.per_class_index.get(label, 0) + 1
            new_obj.obj_id = self.per_class_index[label]
        self.tracked_objects.append(new_obj)
        return new_obj

    def total_confirmed(self) -> int:
        return sum(1 for o in self.tracked_objects if o.confirmed)

    def confirmed_summary(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for o in self.tracked_objects:
            if o.confirmed:
                counts[o.label] = counts.get(o.label, 0) + 1
        return counts

    def publish_markers(self, frame_id: str, stamp):
        marker_array = MarkerArray()
        marker_id = 0
        for obj in self.tracked_objects:
            if not obj.confirmed:
                continue

            sphere = Marker()
            sphere.header.frame_id = frame_id
            sphere.header.stamp = stamp
            sphere.ns = 'detected_objects'
            sphere.id = marker_id
            marker_id += 1
            sphere.type = Marker.SPHERE
            sphere.action = Marker.ADD
            sphere.pose.position.x = obj.x
            sphere.pose.position.y = obj.y
            sphere.pose.position.z = 0.25
            sphere.pose.orientation.w = 1.0
            sphere.scale.x = 0.25
            sphere.scale.y = 0.25
            sphere.scale.z = 0.25
            sphere.color.r = 0.1
            sphere.color.g = 0.85
            sphere.color.b = 0.2
            sphere.color.a = 0.9
            marker_array.markers.append(sphere)

            text = Marker()
            text.header.frame_id = frame_id
            text.header.stamp = stamp
            text.ns = 'detected_labels'
            text.id = marker_id
            marker_id += 1
            text.type = Marker.TEXT_VIEW_FACING
            text.action = Marker.ADD
            text.pose.position.x = obj.x
            text.pose.position.y = obj.y
            text.pose.position.z = 0.65
            text.pose.orientation.w = 1.0
            text.scale.z = 0.28
            text.color.r = 1.0
            text.color.g = 1.0
            text.color.b = 1.0
            text.color.a = 1.0
            text.text = f'{obj.label} #{obj.obj_id}'
            marker_array.markers.append(text)

        self.marker_pub.publish(marker_array)

    def publish_counts(self):
        summary = self.confirmed_summary()
        payload = {
            'total': self.total_confirmed(),
            'counts': summary,
            'objects': [
                {
                    'label': o.label,
                    'id': o.obj_id,
                    'x': round(o.x, 2),
                    'y': round(o.y, 2),
                }
                for o in self.tracked_objects
                if o.confirmed
            ],
        }
        msg = String()
        msg.data = json.dumps(payload, ensure_ascii=False)
        self.counts_pub.publish(msg)

    def image_callback(self, msg: Image):
        now = monotonic()
        if now < self.next_inference:
            return
        self.next_inference = now + self.interval

        try:
            frame = self.image_to_bgr(msg)
        except ValueError as err:
            self.get_logger().warning(str(err))
            return

        results = self.model.predict(frame, conf=self.confidence, verbose=False)
        res = results[0]
        names = res.names
        used_frame = self.target_frame

        if res.boxes is not None:
            scan_frame = self.latest_scan.header.frame_id if self.latest_scan else 'laser_link'
            for box in res.boxes:
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                conf = float(box.conf[0].item())
                cls_id = int(box.cls[0].item())
                label = str(names[cls_id])

                tag = f'{label} {conf:.2f}'
                hit = self.estimate_point_in_laser_frame(x1, x2)
                if hit is not None:
                    x_l, y_l, dist = hit
                    mapped = self.laser_point_to_map(x_l, y_l, scan_frame)
                    if mapped is not None:
                        mx, my, used_frame = mapped
                        tracked = self.register_detection(label, mx, my)
                        id_str = f' #{tracked.obj_id}' if tracked.confirmed else ' (?)'
                        tag = f'{label}{id_str} {dist:.1f}m ({conf:.2f})'
                    else:
                        tag = f'{label} {dist:.1f}m ({conf:.2f})'

                p1 = (int(x1), int(y1))
                p2 = (int(x2), int(y2))
                cv2.rectangle(frame, p1, p2, (0, 220, 60), 2)
                cv2.putText(
                    frame,
                    tag,
                    (p1[0], max(20, p1[1] - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (0, 255, 100),
                    2,
                    cv2.LINE_AA,
                )

        # Vẽ bảng thống kê đếm ở góc trên trái ảnh
        summary = self.confirmed_summary()
        hud = f'Total: {self.total_confirmed()}'
        if summary:
            details = ', '.join(f'{k}: {v}' for k, v in sorted(summary.items()))
            hud = f'{hud} | {details}'
        cv2.rectangle(frame, (0, 0), (frame.shape[1], 32), (20, 20, 20), -1)
        cv2.putText(
            frame,
            hud,
            (10, 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

        # Xuất bản ảnh đã vẽ khung
        out_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        out_msg = Image()
        out_msg.header = msg.header
        out_msg.height, out_msg.width = out_rgb.shape[:2]
        out_msg.encoding = 'rgb8'
        out_msg.step = out_msg.width * 3
        out_msg.data = array('B', out_rgb.tobytes())
        self.image_pub.publish(out_msg)

        self.publish_markers(used_frame, msg.header.stamp)
        self.publish_counts()


def main():
    rclpy.init()
    node = YoloWorldCounter()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
