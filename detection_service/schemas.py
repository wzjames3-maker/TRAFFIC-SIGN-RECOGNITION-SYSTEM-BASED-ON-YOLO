"""
检测服务 — Pydantic 请求/响应模型
"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


# ============================================================
# 检测结果
# ============================================================

class DetectionResultSchema(BaseModel):
    class_name: str
    confidence: float
    bbox: List[float]  # [x1, y1, x2, y2]
    frame_index: Optional[int] = None

    model_config = {"from_attributes": True}


# ============================================================
# 任务响应
# ============================================================

class TaskResponse(BaseModel):
    id: int
    user_id: int
    task_type: str
    filename: Optional[str] = None
    source_path: Optional[str] = None
    status: str
    total_detections: int
    elapsed: Optional[float] = None
    device: str
    confidence_threshold: float
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None
    results: List[DetectionResultSchema] = []

    model_config = {"from_attributes": True}


class TaskListItem(BaseModel):
    """任务列表项 (不含 results)"""
    id: int
    user_id: int
    task_type: str
    filename: Optional[str] = None
    status: str
    total_detections: int
    elapsed: Optional[float] = None
    device: str
    confidence_threshold: float
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class StatsResponse(BaseModel):
    total_files: int
    total_detections: int
    type_counts: dict
    date_range: Optional[dict] = None


class ClassStatsItem(BaseModel):
    class_name: str
    count: int
    percentage: float


# ============================================================
# 查询参数
# ============================================================

class HistoryQueryParams(BaseModel):
    page: int = Field(1, ge=1)
    size: int = Field(20, ge=1, le=100)
    task_type: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
