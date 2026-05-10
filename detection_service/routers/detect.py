"""
检测路由 — 图片/视频/摄像头/批量检测
"""
import os, uuid, time, asyncio
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Request, Form, UploadFile, File, WebSocket, WebSocketDisconnect, Query
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from shared.auth import get_current_user, decode_token, require_role
from shared.config import MAX_IMAGE_SIZE, MAX_VIDEO_SIZE
from shared.exceptions import BusinessError
from shared.logger import get_logger

from detection_service.models import DetectionTask
from detection_service.crud import create_task, complete_task, add_detection_results
from detection_service.worker import VideoProcessThread, CameraProcessThread

import cv2, numpy as np
from detection_service.detector import TileDetector, frame_to_base64

logger = get_logger("detection_service")
router = APIRouter(prefix="/api/detect", tags=["detect"])

FRONTEND_DIR = Path(__file__).parent.parent.parent / "frontend"
UPLOAD_DIR = Path(__file__).parent.parent / "uploads"
TEMP_DIR = Path(__file__).parent.parent / "temp"
UPLOAD_DIR.mkdir(exist_ok=True)
TEMP_DIR.mkdir(exist_ok=True)

EXECUTOR = None  # set in main.py


def get_db(request: Request):
    db = request.app.state.db_session_factory()
    try:
        yield db
    finally:
        db.close()


def get_app_state(request: Request):
    return request.app.state


# ============================================================
# 文件安全校验
# ============================================================

IMAGE_SIGNATURES = {
    b'\xff\xd8\xff': '.jpg',
    b'\x89PNG\r\n\x1a\n': '.png',
    b'BM': '.bmp',
}

def validate_image(content: bytes):
    if len(content) > MAX_IMAGE_SIZE:
        raise BusinessError(f"图片大小超过限制 ({MAX_IMAGE_SIZE // (1024*1024)}MB)")
    for magic in IMAGE_SIGNATURES:
        if content.startswith(magic):
            return
    raise BusinessError("不支持的文件格式, 仅支持 JPG/PNG/BMP")


# ============================================================
# POST /api/detect/image
# ============================================================

@router.post("/image")
async def detect_image(
    request: Request,
    file: UploadFile = File(...),
    conf: float = Form(0.5),
    tile_size: int = Form(1024),
    overlap: float = Form(0.2),
    current_user: dict = Depends(require_role("admin", "operator")),
    db: Session = Depends(get_db),
):
    state = get_app_state(request)
    if state.model is None:
        raise BusinessError("模型未加载")

    content = await file.read()
    validate_image(content)

    nparr = np.frombuffer(content, np.uint8)
    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if frame is None:
        raise BusinessError("图片读取失败")

    # 创建 task
    task = create_task(db, current_user["user_id"], "image",
                       filename=file.filename, device=state.model_device,
                       confidence_threshold=conf)

    start_time = time.time()
    td = TileDetector(state.model, tile_size, overlap, conf)
    annotated, detections_raw = await asyncio.get_event_loop().run_in_executor(
        EXECUTOR, lambda: td.detect(frame, plot_results=False)
    )
    elapsed = time.time() - start_time

    detections = []
    results_list = []
    for name, conf_val, xyxy in detections_raw:
        detections.append({"class": name, "confidence": round(conf_val, 4), "bbox": xyxy})
        results_list.append({
            "class_name": name, "confidence": conf_val,
            "bbox_x1": xyxy[0], "bbox_y1": xyxy[1],
            "bbox_x2": xyxy[2], "bbox_y2": xyxy[3],
            "frame_index": None,
        })

    add_detection_results(db, task.id, results_list)
    complete_task(db, task.id, len(detections), elapsed)

    img_b64 = frame_to_base64(annotated)

    return {
        "image": img_b64,
        "detections": detections,
        "count": len(detections),
        "elapsed": round(elapsed, 3),
        "filename": file.filename,
        "task_id": task.id,
    }


# ============================================================
# POST /api/detect/video/start
# ============================================================

@router.post("/video/start")
async def start_video_detect(
    request: Request,
    file: UploadFile = File(...),
    conf: float = Form(0.5),
    frame_skip: int = Form(2),
    tile_size: int = Form(1024),
    overlap: float = Form(0.2),
    current_user: dict = Depends(require_role("admin", "operator")),
    db: Session = Depends(get_db),
):
    state = get_app_state(request)
    if state.model is None:
        raise BusinessError("模型未加载")

    # 流式写入磁盘，避免大文件占用内存
    video_path = UPLOAD_DIR / f"{uuid.uuid4()}_{file.filename}"
    CHUNK_SIZE = 1024 * 1024  # 1MB
    total_size = 0
    try:
        with open(video_path, "wb") as f:
            while True:
                chunk = await file.read(CHUNK_SIZE)
                if not chunk:
                    break
                total_size += len(chunk)
                if total_size > MAX_VIDEO_SIZE:
                    f.close()
                    video_path.unlink(missing_ok=True)
                    raise BusinessError(f"视频大小超过限制 ({MAX_VIDEO_SIZE // (1024*1024)}MB)")
                f.write(chunk)
    except BusinessError:
        raise
    except Exception as e:
        video_path.unlink(missing_ok=True)
        raise BusinessError(f"视频上传失败: {e}")

    task = create_task(db, current_user["user_id"], "video",
                       filename=file.filename, source_path=str(video_path),
                       device=state.model_device, confidence_threshold=conf,
                       status="processing")

    thread = VideoProcessThread(
        str(video_path), state.model, state.db_session_factory,
        current_user["user_id"], task.id, frame_skip, conf, tile_size, overlap
    )
    state.video_tasks[task.id] = thread
    asyncio.create_task(thread.start())

    return {"task_id": task.id, "filename": file.filename}


@router.post("/video/stop/{task_id}")
async def stop_video_task(
    task_id: int,
    request: Request,
    current_user: dict = Depends(get_current_user),
):
    state = get_app_state(request)
    thread = state.video_tasks.get(task_id)
    if thread:
        # 验证任务属于当前用户
        if thread.user_id != current_user["user_id"]:
            raise BusinessError("无权操作此任务")
        thread.stop()
        del state.video_tasks[task_id]
    return {"status": "ok"}


# ============================================================
# WebSocket: /ws/video/{task_id}?token=xxx
# ============================================================

@router.websocket("/ws/video/{task_id}")
async def ws_video(websocket: WebSocket, task_id: int, token: str = Query(...)):
    # ★ 先 accept 连接，再验证 token（这样才能给前端发错误消息）
    await websocket.accept()
    try:
        decode_token(token)
    except Exception:
        await websocket.send_json({"type": "error", "message": "认证失败, 请重新登录"})
        await websocket.close(code=4001)
        return

    state = websocket.app.state
    thread = state.video_tasks.get(task_id)
    if not thread:
        await websocket.send_json({"type": "error", "message": "任务不存在"})
        await websocket.close()
        return

    try:
        while True:
            try:
                data = await asyncio.wait_for(thread.frame_queue.get(), timeout=0.05)
                await websocket.send_json(data)
                if data.get("type") in ("finished", "error"):
                    break
            except asyncio.TimeoutError:
                pass
            try:
                msg = await asyncio.wait_for(websocket.receive_json(), timeout=0.001)
                cmd = msg.get("command")
                if cmd == "pause":
                    thread.pause()
                    await websocket.send_json({"type": "control", "action": "paused"})
                elif cmd == "resume":
                    thread.resume()
                    await websocket.send_json({"type": "control", "action": "resumed"})
                elif cmd == "seek":
                    thread.seek(msg.get("frame", 0))
                elif cmd == "stop":
                    thread.stop()
                    break
            except asyncio.TimeoutError:
                pass
    except WebSocketDisconnect:
        thread.stop()
    finally:
        thread.stop()
        if task_id in state.video_tasks:
            del state.video_tasks[task_id]


# ============================================================
# POST /api/detect/camera/start
# ============================================================

@router.post("/camera/start")
async def start_camera(
    request: Request,
    conf: float = Form(0.5),
    tile_size: int = Form(1024),
    overlap: float = Form(0.2),
    camera_id: int = Form(0),
    current_user: dict = Depends(require_role("admin", "operator")),
    db: Session = Depends(get_db),
):
    state = get_app_state(request)
    if state.model is None:
        raise BusinessError("模型未加载")

    if state.camera_task and state.camera_task._running:
        state.camera_task.stop()

    task = create_task(db, current_user["user_id"], "camera",
                       device=state.model_device, confidence_threshold=conf,
                       status="processing")

    thread = CameraProcessThread(
        state.model, state.db_session_factory,
        current_user["user_id"], task.id, camera_id, conf, tile_size, overlap
    )
    state.camera_task = thread
    asyncio.create_task(thread.start())

    return {"status": "ok", "task_id": task.id}


@router.post("/camera/stop")
async def stop_camera(
    request: Request,
    current_user: dict = Depends(get_current_user),
):
    state = get_app_state(request)
    if state.camera_task:
        state.camera_task.stop()
        state.camera_task = None
    return {"status": "ok"}


@router.websocket("/ws/camera")
async def ws_camera(websocket: WebSocket, token: str = Query(...)):
    # ★ 先 accept 连接，再验证 token
    await websocket.accept()
    try:
        decode_token(token)
    except Exception:
        await websocket.send_json({"type": "error", "message": "认证失败, 请重新登录"})
        await websocket.close(code=4001)
        return
    state = websocket.app.state

    if not state.camera_task:
        await websocket.send_json({"type": "error", "message": "摄像头未启动"})
        await websocket.close()
        return

    thread = state.camera_task
    try:
        while state.camera_task and state.camera_task._running:
            try:
                data = await asyncio.wait_for(thread.frame_queue.get(), timeout=0.1)
                await websocket.send_json(data)
                if data.get("type") == "error":
                    break
            except asyncio.TimeoutError:
                continue
    except WebSocketDisconnect:
        thread.stop()
        state.camera_task = None


# ============================================================
# POST /api/detect/batch
# ============================================================

@router.post("/batch")
async def batch_detect(
    request: Request,
    files: list[UploadFile] = File(...),
    conf: float = Form(0.5),
    tile_size: int = Form(1024),
    overlap: float = Form(0.2),
    current_user: dict = Depends(require_role("admin", "operator")),
    db: Session = Depends(get_db),
):
    state = get_app_state(request)
    if state.model is None:
        raise BusinessError("模型未加载")

    td = TileDetector(state.model, tile_size, overlap, conf)
    results = []
    total_detections = 0
    task_ids = []
    loop = asyncio.get_event_loop()

    for f in files:
        content = await f.read()
        validate_image(content)
        nparr = np.frombuffer(content, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if frame is None:
            continue

        # 每个文件独立创建 task
        task = create_task(db, current_user["user_id"], "image",
                           filename=f.filename, device=state.model_device,
                           confidence_threshold=conf)

        start_time = time.time()
        annotated, detections_raw = await loop.run_in_executor(
            EXECUTOR, lambda: td.detect(frame, plot_results=False)
        )
        elapsed = time.time() - start_time

        detections = []
        results_list = []
        for name, conf_val, xyxy in detections_raw:
            detections.append({"class": name, "confidence": round(conf_val, 4), "bbox": xyxy})
            results_list.append({
                "class_name": name, "confidence": conf_val,
                "bbox_x1": xyxy[0], "bbox_y1": xyxy[1],
                "bbox_x2": xyxy[2], "bbox_y2": xyxy[3],
                "frame_index": None,
            })

        if results_list:
            add_detection_results(db, task.id, results_list)
        complete_task(db, task.id, len(detections), elapsed)

        total_detections += len(detections)
        task_ids.append(task.id)

        img_b64 = frame_to_base64(annotated)
        results.append({
            "filename": f.filename,
            "image": img_b64,
            "detections": detections,
            "count": len(detections),
            "elapsed": round(elapsed, 3),
            "task_id": task.id,
        })

    return {
        "results": results,
        "total_detections": total_detections,
        "total_files": len(results),
        "task_ids": task_ids,
    }
