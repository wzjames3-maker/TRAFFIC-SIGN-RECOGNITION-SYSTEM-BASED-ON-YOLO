"""
TileDetector — 切割检测器
从原 backend/main.py 迁移, 代码零修改
"""
import time
import base64
import numpy as np
import cv2

try:
    import torch
except ImportError:
    torch = None


def frame_to_base64(frame_bgr) -> str:
    """将 BGR 帧编码为 JPEG base64 字符串"""
    _, buf = cv2.imencode('.jpg', frame_bgr, [cv2.IMWRITE_JPEG_QUALITY, 60])
    return base64.b64encode(buf).decode('utf-8')


class TileDetector:
    """将大图切割为多个 tile 分别检测，再合并结果。"""

    def __init__(self, model, tile_size=1024, overlap=0.2, conf_threshold=0.5):
        self.model = model
        self.tile_size = tile_size
        self.overlap = overlap
        self.conf_threshold = conf_threshold

    def _compute_tiles(self, h, w):
        ts = self.tile_size
        stride = int(ts * (1 - self.overlap))
        if h <= ts and w <= ts:
            return [(0, 0, h, w)]

        def _starts(dim):
            starts, s = [], 0
            while s < dim:
                starts.append(s)
                s += stride
            return starts

        tiles = []
        for ys in _starts(h):
            for xs in _starts(w):
                tiles.append((ys, xs, min(ys + ts, h), min(xs + ts, w)))
        return tiles

    def _nms(self, boxes, scores, iou_threshold=0.45):
        if len(boxes) == 0:
            return []
        boxes = np.array(boxes, dtype=np.float32)
        scores = np.array(scores, dtype=np.float32)
        x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
        areas = (x2 - x1) * (y2 - y1)
        order = scores.argsort()[::-1]
        keep = []
        while order.size > 0:
            i = order[0]
            keep.append(int(i))
            xx1 = np.maximum(x1[i], x1[order[1:]])
            yy1 = np.maximum(y1[i], y1[order[1:]])
            xx2 = np.minimum(x2[i], x2[order[1:]])
            yy2 = np.minimum(y2[i], y2[order[1:]])
            inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
            iou = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)
            order = order[np.where(iou <= iou_threshold)[0] + 1]
        return keep

    def detect(self, frame, plot_results=True):
        h, w = frame.shape[:2]
        ts = self.tile_size

        if h <= ts and w <= ts:
            try:
                with torch.no_grad():
                    results = self.model(frame, verbose=False, conf=self.conf_threshold)
            except RuntimeError as e:
                if "CUDA" in str(e):
                    torch.cuda.empty_cache()
                    time.sleep(0.1)
                    with torch.no_grad():
                        results = self.model(frame, verbose=False, conf=self.conf_threshold)
                else:
                    raise
            annotated = results[0].plot() if plot_results else frame.copy()
            detections = []
            if results[0].boxes:
                for box in results[0].boxes:
                    cls_id = int(box.cls[0])
                    name = self.model.names[cls_id]
                    conf = float(box.conf[0])
                    xyxy = box.xyxy[0].tolist()
                    detections.append((name, conf, xyxy))
            return annotated, detections

        tiles = self._compute_tiles(h, w)
        all_boxes, all_scores, all_names = [], [], []

        for (ty1, tx1, ty2, tx2) in tiles:
            tile = frame[ty1:ty2, tx1:tx2]
            th, tw = tile.shape[:2]
            if th < ts or tw < ts:
                padded = np.zeros((ts, ts, 3), dtype=np.uint8)
                padded[:th, :tw] = tile
                tile = padded
            tile = np.ascontiguousarray(tile)

            try:
                with torch.no_grad():
                    results = self.model(tile, verbose=False, conf=self.conf_threshold)
            except RuntimeError as e:
                if "CUDA" in str(e):
                    torch.cuda.empty_cache()
                    time.sleep(0.1)
                    with torch.no_grad():
                        results = self.model(tile, verbose=False, conf=self.conf_threshold)
                else:
                    raise

            if results[0].boxes:
                for box in results[0].boxes:
                    cls_id = int(box.cls[0])
                    name = self.model.names[cls_id]
                    conf = float(box.conf[0])
                    x1, y1, x2, y2 = box.xyxy[0].tolist()
                    x1 = max(0, min(x1, tw))
                    y1 = max(0, min(y1, th))
                    x2 = max(0, min(x2, tw))
                    y2 = max(0, min(y2, th))
                    all_boxes.append([x1 + tx1, y1 + ty1, x2 + tx1, y2 + ty1])
                    all_scores.append(conf)
                    all_names.append(name)

        keep = self._nms(all_boxes, all_scores, iou_threshold=0.45)
        annotated = frame.copy()
        detections = []
        for i in keep:
            x1, y1, x2, y2 = [int(v) for v in all_boxes[i]]
            name, conf = all_names[i], all_scores[i]
            detections.append((name, conf, [x1, y1, x2, y2]))
            if plot_results:
                color = (0, 255, 0)
                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
                label = f"{name} {conf:.0%}"
                (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 1)
                cv2.rectangle(annotated, (x1, y1 - th - 8), (x1 + tw + 4, y1), color, -1)
                cv2.putText(annotated, label, (x1 + 2, y1 - 4),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1)
        return annotated, detections
