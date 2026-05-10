"""
模型管理路由 — 加载/切换/上传模型
"""
import os, uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Request, UploadFile, File
from pydantic import BaseModel
from typing import Optional

from shared.auth import get_current_user, require_role
from shared.exceptions import BusinessError, NotFoundError
from shared.logger import get_logger

logger = get_logger("detection_service")
router = APIRouter(prefix="/api/model", tags=["model"])

UPLOAD_DIR = Path(__file__).parent.parent / "uploads"

try:
    import torch
    HAS_TORCH = True
except ImportError:
    HAS_TORCH = False


def get_state(request: Request):
    return request.app.state


class LoadModelRequest(BaseModel):
    path: Optional[str] = None


class DeviceRequest(BaseModel):
    device: str


# ============================================================
# GET /api/model/status
# ============================================================

@router.get("/status")
async def model_status(state=Depends(get_state)):
    devices = []
    if HAS_TORCH and torch.cuda.is_available():
        for i in range(torch.cuda.device_count()):
            devices.append(f"cuda:{i}")
    devices.append("cpu")

    return {
        "status": state.model_status,
        "path": state.model_path,
        "device": state.model_device,
        "available_devices": devices,
        "loaded": state.model is not None,
    }


# ============================================================
# POST /api/model/load
# ============================================================

@router.post("/load")
async def load_model(
    req: LoadModelRequest,
    state=Depends(get_state),
    current_user: dict = Depends(require_role("admin")),
):
    from ultralytics import YOLO

    path = req.path
    if not path:
        path = state.find_default_model()
    if not path or not os.path.exists(path):
        raise NotFoundError("未找到模型文件")

    try:
        state.model = YOLO(path)
        state.model.to(state.model_device)
        state.model_path = path
        state.model_status = "就绪"
        logger.info(f"模型已加载: {path} ({state.model_device})")
        return {"status": "ok", "path": path, "device": state.model_device}
    except Exception as e:
        state.model_status = f"加载失败: {e}"
        raise BusinessError(f"模型加载失败: {e}")


# ============================================================
# POST /api/model/device
# ============================================================

@router.post("/device")
async def switch_device(
    req: DeviceRequest,
    state=Depends(get_state),
    current_user: dict = Depends(require_role("admin")),
):
    if state.model is None:
        raise BusinessError("模型未加载")
    try:
        state.model.to(req.device)
        state.model_device = req.device
        logger.info(f"设备切换: {req.device}")
        return {"status": "ok", "device": req.device}
    except Exception as e:
        raise BusinessError(f"切换设备失败: {e}")


# ============================================================
# POST /api/model/upload
# ============================================================

@router.post("/upload")
async def upload_model(
    file: UploadFile,
    state=Depends(get_state),
    current_user: dict = Depends(require_role("admin")),
):
    from ultralytics import YOLO

    # 用 UUID 重命名，防止路径遍历
    ext = Path(file.filename).suffix or ".pt"
    save_path = UPLOAD_DIR / f"{uuid.uuid4().hex}{ext}"
    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    try:
        state.model = YOLO(str(save_path))
        state.model.to(state.model_device)
        state.model_path = str(save_path)
        state.model_status = "就绪"
        logger.info(f"模型上传并加载: {save_path}")
        return {"status": "ok", "path": str(save_path)}
    except Exception as e:
        raise BusinessError(f"模型加载失败: {e}")
