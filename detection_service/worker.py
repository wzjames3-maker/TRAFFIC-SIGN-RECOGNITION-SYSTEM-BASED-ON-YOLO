"""
检测服务 — 视频/摄像头处理线程
从原 backend/main.py 迁移 + 改造:
- 内存缓冲 + 批量 DB 写入
- 异常捕获 + fail_task
- 接收 user_id / task_id / db_session_factory
"""
import time
import uuid
import asyncio
from collections import Counter

import cv2
import numpy as np

from detection_service.detector import TileDetector, frame_to_base64
from detection_service.crud import add_detection_results, complete_task, fail_task
from shared.logger import get_logger

logger = get_logger("detection_service")


class VideoProcessThread:
    """视频处理 — 每帧通过 WebSocket 推送, 结果缓冲批量写入 DB"""

    def __init__(self, video_path, model, db_session_factory, user_id, task_id,
                 frame_skip=2, conf=0.5, tile_size=1024, overlap=0.2):
        self.video_path = video_path
        self.model = model
        self.db_session_factory = db_session_factory
        self.user_id = user_id
        self.task_id = task_id
        self.frame_skip = frame_skip
        self.conf = conf
        self.tile_size = tile_size
        self.overlap = overlap
        self._running = False
        self._paused = False
        self._seek_to = -1
        self.tile_detector = TileDetector(model, tile_size, overlap, conf)
        self.frame_queue = asyncio.Queue(maxsize=30)
        self._result_buffer = []  # 批量写入缓冲
        self.total_detections = 0
        self._detection_counts = {}  # per-class 统计
        self.processed_frames = 0
        self.total_frames = 0
        self.current_frame = 0
        self._loop = None
        self._start_time = 0

    async def start(self):
        self._running = True
        self._start_time = time.time()
        self._loop = asyncio.get_event_loop()
        await self._loop.run_in_executor(None, self._run_sync)

    def _flush_buffer(self):
        """将缓冲区的检测结果批量写入 DB"""
        if not self._result_buffer:
            return
        db = self.db_session_factory()
        try:
            add_detection_results(db, self.task_id, self._result_buffer)
            self._result_buffer.clear()
        except Exception as e:
            logger.error(f"批量写入 DB 失败: task_id={self.task_id}, error={e}")
        finally:
            db.close()

    def _run_sync(self):
        try:
            cap = cv2.VideoCapture(self.video_path)
            if not cap.isOpened():
                self._fail_task("视频文件无法打开")
                return

            self.total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            fps = cap.get(cv2.CAP_PROP_FPS) or 30
            frame_count = 0

            # ★ 自适应跳帧 — 目标输出 ~8 FPS（与原版一致）
            TARGET_FPS = 8
            target_interval = 1.0 / TARGET_FPS
            adaptive_skip = self.frame_skip  # 初始值
            frame_times = []                 # 移动平均窗口

            while cap.isOpened() and self._running:
                if self._seek_to >= 0:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, self._seek_to)
                    frame_count = self._seek_to
                    self._seek_to = -1

                if self._paused:
                    time.sleep(0.05)
                    continue

                ret, frame = cap.read()
                if not ret:
                    break

                # ---- 自适应跳帧 ----
                t_start = time.time()
                annotated, detections = self.tile_detector.detect(frame, plot_results=False)
                t_elapsed = time.time() - t_start

                # 更新移动平均
                frame_times.append(t_elapsed)
                if len(frame_times) > 15:
                    frame_times.pop(0)
                if len(frame_times) >= 5:
                    avg_time = sum(frame_times) / len(frame_times)
                    desired_skip = max(0, int(target_interval / max(avg_time, 0.001)) - 1)
                    adaptive_skip = min(10, desired_skip)

                self.processed_frames += 1
                self.current_frame = frame_count

                det_list = []
                for name, conf_val, xyxy in detections:
                    det_list.append({"class": name, "confidence": round(conf_val, 4), "bbox": xyxy})
                    self.total_detections += 1
                    self._detection_counts[name] = self._detection_counts.get(name, 0) + 1

                    # 添加到 DB 缓冲
                    self._result_buffer.append({
                        "class_name": name,
                        "confidence": conf_val,
                        "bbox_x1": xyxy[0],
                        "bbox_y1": xyxy[1],
                        "bbox_x2": xyxy[2],
                        "bbox_y2": xyxy[3],
                        "frame_index": frame_count,
                    })

                # 每 50 条批量写入
                if len(self._result_buffer) >= 50:
                    self._flush_buffer()

                img_b64 = frame_to_base64(annotated)

                frame_data = {
                    "type": "frame",
                    "image": img_b64,
                    "frame_idx": frame_count,
                    "total_frames": self.total_frames,
                    "detections": det_list,
                    "detection_count": len(det_list),
                    "total_detections": self.total_detections,
                    "processed_frames": self.processed_frames,
                    "fps": fps,
                    "adaptive_skip": adaptive_skip,   # 告知前端当前跳帧数
                }

                try:
                    self._loop.call_soon_threadsafe(
                        asyncio.ensure_future,
                        self.frame_queue.put(frame_data)
                    )
                except Exception:
                    pass

                # 跳过 adaptive_skip 帧（用 grab() 更快，不解码）
                for _ in range(adaptive_skip):
                    if not cap.grab():
                        break
                    frame_count += 1
                frame_count += 1
                time.sleep(0.005)

            # 视频结束: flush 剩余缓冲 + complete_task
            self._flush_buffer()
            elapsed = time.time() - self._start_time
            self._complete_task(elapsed)
            finish_data = {
                "type": "finished",
                "total_detections": self.total_detections,
                "processed_frames": self.processed_frames,
                "total_frames": self.total_frames,
                "detection_counts": self._detection_counts,
                "elapsed": round(elapsed, 3),
            }
            try:
                self._loop.call_soon_threadsafe(
                    asyncio.ensure_future,
                    self.frame_queue.put(finish_data)
                )
            except Exception:
                pass

            cap.release()

        except Exception as e:
            logger.exception(f"视频处理异常: task_id={self.task_id}")
            self._flush_buffer()
            self._fail_task(str(e))

            try:
                self._loop.call_soon_threadsafe(
                    asyncio.ensure_future,
                    self.frame_queue.put({"type": "error", "message": str(e)})
                )
            except Exception:
                pass

    def _complete_task(self, elapsed: float):
        try:
            db = self.db_session_factory()
            complete_task(db, self.task_id, self.total_detections, elapsed)
            db.close()
        except Exception as e:
            logger.error(f"complete_task 失败: {e}")

    def _fail_task(self, error: str):
        try:
            db = self.db_session_factory()
            fail_task(db, self.task_id, error)
            db.close()
        except Exception as e:
            logger.error(f"fail_task 失败: {e}")

    def stop(self):
        self._running = False

    def pause(self):
        self._paused = True

    def resume(self):
        self._paused = False

    def toggle_pause(self):
        self._paused = not self._paused
        return self._paused

    def seek(self, frame_idx):
        self._seek_to = frame_idx


class CameraProcessThread:
    """摄像头实时处理"""

    def __init__(self, model, db_session_factory, user_id, task_id,
                 camera_id=0, conf=0.5, tile_size=1024, overlap=0.2):
        self.model = model
        self.db_session_factory = db_session_factory
        self.user_id = user_id
        self.task_id = task_id
        self.camera_id = camera_id
        self.tile_detector = TileDetector(model, tile_size, overlap, conf)
        self._running = False
        self.frame_queue = asyncio.Queue(maxsize=30)
        self._result_buffer = []
        self.total_detections = 0
        self._loop = None
        self._start_time = 0

    async def start(self):
        self._running = True
        self._start_time = time.time()
        self._loop = asyncio.get_event_loop()
        await self._loop.run_in_executor(None, self._run_sync)

    def _flush_buffer(self):
        if not self._result_buffer:
            return
        db = self.db_session_factory()
        try:
            add_detection_results(db, self.task_id, self._result_buffer)
            self._result_buffer.clear()
        except Exception as e:
            logger.error(f"批量写入 DB 失败: {e}")
        finally:
            db.close()

    def _run_sync(self):
        try:
            cap = cv2.VideoCapture(self.camera_id)
            if not cap.isOpened():
                self._fail_task(f"无法打开摄像头 (ID: {self.camera_id})")
                return

            while self._running:
                ret, frame = cap.read()
                if not ret:
                    break

                annotated, detections = self.tile_detector.detect(frame, plot_results=False)
                det_list = []
                for name, conf_val, xyxy in detections:
                    det_list.append({"class": name, "confidence": round(conf_val, 4), "bbox": xyxy})
                    self.total_detections += 1
                    self._result_buffer.append({
                        "class_name": name,
                        "confidence": conf_val,
                        "bbox_x1": xyxy[0],
                        "bbox_y1": xyxy[1],
                        "bbox_x2": xyxy[2],
                        "bbox_y2": xyxy[3],
                        "frame_index": None,
                    })

                if len(self._result_buffer) >= 50:
                    self._flush_buffer()

                img_b64 = frame_to_base64(annotated)
                try:
                    self._loop.call_soon_threadsafe(
                        asyncio.ensure_future,
                        self.frame_queue.put({
                            "type": "frame",
                            "image": img_b64,
                            "detections": det_list,
                            "detection_count": len(det_list),
                        })
                    )
                except Exception:
                    pass

                time.sleep(0.03)

            # 正常退出: flush 剩余缓冲 + complete_task
            self._flush_buffer()
            elapsed = time.time() - self._start_time
            self._complete_task(elapsed)
            cap.release()

        except Exception as e:
            logger.exception(f"摄像头处理异常: task_id={self.task_id}")
            self._flush_buffer()
            self._fail_task(str(e))

            try:
                self._loop.call_soon_threadsafe(
                    asyncio.ensure_future,
                    self.frame_queue.put({"type": "error", "message": str(e)})
                )
            except Exception:
                pass

    def _complete_task(self, elapsed: float):
        try:
            db = self.db_session_factory()
            complete_task(db, self.task_id, self.total_detections, elapsed)
            db.close()
        except Exception as e:
            logger.error(f"complete_task 失败: {e}")

    def _fail_task(self, error: str):
        try:
            db = self.db_session_factory()
            fail_task(db, self.task_id, error)
            db.close()
        except Exception as e:
            logger.error(f"fail_task 失败: {e}")

    def stop(self):
        self._running = False
