"""
检测服务 — ORM 模型
detection_tasks 表 + detection_results 表
"""
from datetime import datetime

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, ForeignKey, Text, Index,
)
from sqlalchemy.orm import relationship

from shared.database import Base


class DetectionTask(Base):
    __tablename__ = "detection_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, index=True)
    task_type = Column(String(16), nullable=False)  # image/video/camera/batch
    filename = Column(String(256), nullable=True)
    source_path = Column(String(512), nullable=True)
    status = Column(String(16), default="completed")  # pending/processing/completed/failed
    total_detections = Column(Integer, default=0)
    elapsed = Column(Float, nullable=True)
    device = Column(String(16), default="cpu")
    confidence_threshold = Column(Float, default=0.5)
    error_message = Column(Text, nullable=True)  # 失败原因
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    results = relationship("DetectionResult", back_populates="task", lazy="select",
                           cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_task_user_created", "user_id", "created_at"),
    )


class DetectionResult(Base):
    __tablename__ = "detection_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(Integer, ForeignKey("detection_tasks.id"), nullable=False, index=True)
    class_name = Column(String(64), nullable=False, index=True)
    confidence = Column(Float, nullable=False)
    bbox_x1 = Column(Float, nullable=False)
    bbox_y1 = Column(Float, nullable=False)
    bbox_x2 = Column(Float, nullable=False)
    bbox_y2 = Column(Float, nullable=False)
    frame_index = Column(Integer, nullable=True)  # 视频帧号, 图片为 NULL
    created_at = Column(DateTime, default=datetime.utcnow)

    task = relationship("DetectionTask", back_populates="results")

    @property
    def bbox(self):
        return [self.bbox_x1, self.bbox_y1, self.bbox_x2, self.bbox_y2]
