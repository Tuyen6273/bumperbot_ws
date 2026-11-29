"""CPU inference for the Fast R-CNN model from the training notebook."""

import torch
from torch import nn
from torch.nn import functional as F
from torchvision.ops import batched_nms, roi_pool


class FastRCNN(nn.Module):
    IMAGE_SIZE = 416
    ROI_SIZE = 5
    BACKBONE_STRIDE = 16
    MAX_PROPOSALS = 1000

    def __init__(self, num_classes):
        super().__init__()
        try:
            import cv2
            self.create_search = cv2.ximgproc.segmentation.createSelectiveSearchSegmentation
        except (ImportError, AttributeError) as error:
            raise RuntimeError(
                'Fast R-CNN cần OpenCV có Selective Search. '
                'Trên workspace Humble này, dùng PYTHONNOUSERSITE=1 để nạp OpenCV hệ thống.'
            ) from error

        self.cv2 = cv2
        self.cv2.setNumThreads(torch.get_num_threads())
        plan = (32, 32, 'M', 64, 64, 'M', 128, 128, 128, 'M',
                256, 256, 256, 'M', 256, 256, 256)
        layers = []
        channels = 3
        for value in plan:
            if value == 'M':
                layers.append(nn.MaxPool2d(2, 2))
            else:
                layers.extend([
                    nn.Conv2d(channels, value, 3, padding=1),
                    nn.BatchNorm2d(value),
                    nn.ReLU(inplace=True),
                ])
                channels = value

        self.backbone = nn.Sequential(*layers)
        self.fc1 = nn.Linear(channels * self.ROI_SIZE ** 2, 1024)
        self.fc2 = nn.Linear(1024, 512)
        self.drop = nn.Dropout(0.3)
        self.cls = nn.Linear(512, num_classes)
        self.box = nn.Linear(512, num_classes * 4)

    def forward(self, image, rois):
        pooled = roi_pool(
            self.backbone(image), [rois], self.ROI_SIZE, 1.0 / self.BACKBONE_STRIDE
        )
        features = self.drop(F.relu(self.fc1(pooled.flatten(1))))
        features = self.drop(F.relu(self.fc2(features)))
        return self.cls(features), self.box(features)

    def predict(self, frame, score_threshold):
        size = self.IMAGE_SIZE
        rgb = self.cv2.resize(frame.permute(1, 2, 0).numpy(), (size, size))
        search = self.create_search()
        search.setBaseImage(self.cv2.cvtColor(rgb, self.cv2.COLOR_RGB2BGR))
        search.switchToSelectiveSearchFast()
        rects = torch.as_tensor(search.process(), dtype=torch.float32).reshape(-1, 4)
        rects = rects[(rects[:, 2:] >= 16).all(dim=1)][:self.MAX_PROPOSALS]
        rects[:, 2:] += rects[:, :2]
        if not rects.numel():
            return {
                'boxes': rects,
                'labels': torch.empty(0, dtype=torch.long),
                'scores': torch.empty(0),
            }

        image = torch.from_numpy(rgb).permute(2, 0, 1).to(torch.float32).div_(255)
        mean = image.new_tensor([0.485, 0.456, 0.406])[:, None, None]
        std = image.new_tensor([0.229, 0.224, 0.225])[:, None, None]
        logits, offsets = self(((image - mean) / std).unsqueeze(0), rects)
        probabilities = logits.softmax(dim=1)
        roi_indices, labels = (probabilities[:, 1:] >= score_threshold).nonzero(as_tuple=True)
        labels = labels + 1
        scores = probabilities[roi_indices, labels]

        proposals = rects[roi_indices]
        offsets = offsets.reshape(-1, self.cls.out_features, 4)[roi_indices, labels]
        offsets = offsets * offsets.new_tensor([0.1, 0.1, 0.2, 0.2])
        widths_heights = proposals[:, 2:] - proposals[:, :2]
        centers = proposals[:, :2] + widths_heights * (0.5 + offsets[:, :2])
        half_sizes = 0.5 * widths_heights * offsets[:, 2:].clamp(max=4).exp()
        boxes = torch.cat([centers - half_sizes, centers + half_sizes], dim=1)
        boxes = boxes.clamp(0, size)
        keep = batched_nms(boxes, scores, labels, 0.4)
        scale = boxes.new_tensor([frame.shape[2] / size, frame.shape[1] / size] * 2)
        return {'boxes': boxes[keep] * scale, 'labels': labels[keep], 'scores': scores[keep]}
