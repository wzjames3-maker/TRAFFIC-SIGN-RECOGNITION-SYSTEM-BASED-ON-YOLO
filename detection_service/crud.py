"""
检测服务 — 数据库 CRUD 操作
"""
from datetime import datetime, timedelta, timezone
from typing import Optional, List

from sqlalchemy.orm import Session
from sqlalchemy import func, insert

from detection_service.models import DetectionTask, DetectionResult


# ============================================================
# 任务 CRUD
# ============================================================

def create_task(
    db: Session,
    user_id: int,
    task_type: str,
    filename: Optional[str] = None,
    source_path: Optional[str] = None,
    device: str = "cpu",
    confidence_threshold: float = 0.5,
    status: str = "completed",
) -> DetectionTask:
    task = DetectionTask(
        user_id=user_id,
        task_type=task_type,
        filename=filename,
        source_path=source_path,
        status=status,
        device=device,
        confidence_threshold=confidence_threshold,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def complete_task(
    db: Session,
    task_id: int,
    total_detections: int,
    elapsed: Optional[float] = None,
):
    """标记任务完成"""
    task = db.query(DetectionTask).filter(DetectionTask.id == task_id).first()
    if task:
        task.status = "completed"
        task.total_detections = total_detections
        if elapsed is not None:
            task.elapsed = elapsed
        db.commit()


def fail_task(
    db: Session,
    task_id: int,
    error_message: str,
):
    """标记任务失败"""
    task = db.query(DetectionTask).filter(DetectionTask.id == task_id).first()
    if task:
        task.status = "failed"
        task.error_message = error_message
        db.commit()


def timeout_stale_tasks(db: Session, timeout_minutes: int = 30):
    """将超时的 processing 任务标记为 failed"""
    cutoff = datetime.utcnow() - timedelta(minutes=timeout_minutes)
    stale = (
        db.query(DetectionTask)
        .filter(
            DetectionTask.status == "processing",
            DetectionTask.created_at < cutoff,
        )
        .all()
    )
    for task in stale:
        task.status = "failed"
        task.error_message = f"任务超时 (超过 {timeout_minutes} 分钟未完成)"
    if stale:
        db.commit()
    return len(stale)


# ============================================================
# 检测结果 CRUD
# ============================================================

def add_detection_results(
    db: Session,
    task_id: int,
    results_list: List[dict],
):
    """
    批量写入检测结果
    results_list: [{"class_name","confidence","bbox_x1","bbox_y1","bbox_x2","bbox_y2","frame_index"}, ...]
    """
    if not results_list:
        return
    db.execute(
        insert(DetectionResult),
        [{**r, "task_id": task_id} for r in results_list],
    )
    db.commit()


# ============================================================
# 查询 CRUD
# ============================================================

def get_tasks(
    db: Session,
    user_id: int,
    page: int = 1,
    size: int = 20,
    task_type: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> tuple:
    query = db.query(DetectionTask).filter(DetectionTask.user_id == user_id)

    if task_type:
        query = query.filter(DetectionTask.task_type == task_type)
    if start_date:
        query = query.filter(DetectionTask.created_at >= start_date)
    if end_date:
        query = query.filter(DetectionTask.created_at <= end_date)

    total = query.count()
    tasks = (
        query.order_by(DetectionTask.created_at.desc())
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )
    return tasks, total


def get_task_detail(db: Session, task_id: int) -> Optional[DetectionTask]:
    return db.query(DetectionTask).filter(DetectionTask.id == task_id).first()


def get_stats(
    db: Session,
    user_id: int,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    query = db.query(DetectionTask).filter(DetectionTask.user_id == user_id)
    if start_date:
        query = query.filter(DetectionTask.created_at >= start_date)
    if end_date:
        query = query.filter(DetectionTask.created_at <= end_date)

    total_files = query.count()
    total_detections = db.query(func.sum(DetectionTask.total_detections)).filter(
        DetectionTask.user_id == user_id
    )
    if start_date:
        total_detections = total_detections.filter(DetectionTask.created_at >= start_date)
    if end_date:
        total_detections = total_detections.filter(DetectionTask.created_at <= end_date)

    total_detections = total_detections.scalar() or 0

    return {
        "total_files": total_files,
        "total_detections": total_detections,
    }


def get_class_stats(
    db: Session,
    user_id: int,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> List[dict]:
    query = (
        db.query(
            DetectionResult.class_name,
            func.count(DetectionResult.id).label("count"),
        )
        .join(DetectionTask, DetectionResult.task_id == DetectionTask.id)
        .filter(DetectionTask.user_id == user_id)
    )
    if start_date:
        query = query.filter(DetectionTask.created_at >= start_date)
    if end_date:
        query = query.filter(DetectionTask.created_at <= end_date)

    rows = query.group_by(DetectionResult.class_name).order_by(func.count(DetectionResult.id).desc()).all()
    total = sum(r.count for r in rows)
    return [
        {
            "class_name": r.class_name,
            "count": r.count,
            "percentage": round(r.count / total * 100, 1) if total > 0 else 0,
        }
        for r in rows
    ]


# ============================================================
# 仪表盘聚合查询
# ============================================================

def get_today_count(db: Session, user_id: int) -> int:
    """返回今日检测任务数"""
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return db.query(DetectionTask).filter(
        DetectionTask.user_id == user_id,
        DetectionTask.created_at >= today,
    ).count()


def get_daily_trend(db: Session, user_id: int, days: int = 7) -> list:
    """返回近N天每天的任务数和检测数（SQL GROUP BY，不加载全部数据）"""
    from datetime import timedelta
    from sqlalchemy import func

    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    start = today - timedelta(days=days - 1)

    rows = db.query(
        func.date(DetectionTask.created_at).label("day"),
        func.count(DetectionTask.id).label("count"),
        func.coalesce(func.sum(DetectionTask.total_detections), 0).label("detections"),
    ).filter(
        DetectionTask.user_id == user_id,
        DetectionTask.created_at >= start,
    ).group_by(func.date(DetectionTask.created_at)).all()

    # 构建完整日期序列（填充无数据的日期为 0）
    daily_map = {}
    for r in rows:
        key = r.day.strftime("%m-%d") if hasattr(r.day, 'strftime') else str(r.day)[5:10]
        daily_map[key] = {"count": r.count, "detections": r.detections}

    result = []
    for i in range(days):
        d = (start + timedelta(days=i))
        key = d.strftime("%m-%d")
        entry = daily_map.get(key, {"count": 0, "detections": 0})
        result.append({"date": key, "count": entry["count"], "detections": entry["detections"]})

    return result


def get_time_stats(db: Session, user_id: int) -> dict:
    """返回耗时统计: 最快/最慢/平均/P90（SQL 聚合，不加载全部数据）"""
    base = db.query(DetectionTask).filter(
        DetectionTask.user_id == user_id,
        DetectionTask.status == "completed",
        DetectionTask.elapsed.isnot(None),
        DetectionTask.elapsed > 0,
    )

    row = base.with_entities(
        func.min(DetectionTask.elapsed).label("min"),
        func.max(DetectionTask.elapsed).label("max"),
        func.avg(DetectionTask.elapsed).label("avg"),
        func.count(DetectionTask.id).label("total"),
    ).first()

    if not row or row.total == 0:
        return {"min": 0, "max": 0, "avg": 0, "p90": 0}

    # P90: 取第 90 百分位的值（SQLite 不支持 percentile_cont，用排序偏移近似）
    p90_idx = max(0, int(row.total * 0.9) - 1)
    p90_row = base.order_by(DetectionTask.elapsed).offset(p90_idx).limit(1).first()
    p90 = p90_row.elapsed if p90_row else row.max

    return {
        "min": round(row.min, 2),
        "max": round(row.max, 2),
        "avg": round(row.avg, 2),
        "p90": round(p90, 2),
    }


def delete_task(db: Session, task_id: int) -> bool:
    task = db.query(DetectionTask).filter(DetectionTask.id == task_id).first()
    if not task:
        return False
    db.delete(task)  # cascade deletes results
    db.commit()
    return True


def clear_user_data(db: Session, user_id: int):
    """清空某用户所有检测数据"""
    task_ids = [
        t.id for t in
        db.query(DetectionTask.id).filter(DetectionTask.user_id == user_id).all()
    ]
    if task_ids:
        db.query(DetectionResult).filter(DetectionResult.task_id.in_(task_ids)).delete()
        db.query(DetectionTask).filter(DetectionTask.user_id == user_id).delete()
        db.commit()


# ============================================================
# 导出
# ============================================================

def export_tasks_generator(
    db: Session,
    user_id: int,
    task_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
):
    """逐行 yield CSV 行 (generator)"""
    query = db.query(DetectionResult).join(
        DetectionTask, DetectionResult.task_id == DetectionTask.id
    ).filter(DetectionTask.user_id == user_id)

    if task_id:
        query = query.filter(DetectionTask.id == task_id)
    if start_date:
        query = query.filter(DetectionTask.created_at >= start_date)
    if end_date:
        query = query.filter(DetectionTask.created_at <= end_date)

    yield ("time", "task_type", "filename", "class_name", "confidence",
           "bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2", "frame_index")

    for result in query.yield_per(100):
        yield (
            result.task.created_at.isoformat() if result.task.created_at else "",
            result.task.task_type,
            result.task.filename or "",
            result.class_name,
            str(result.confidence),
            str(result.bbox_x1),
            str(result.bbox_y1),
            str(result.bbox_x2),
            str(result.bbox_y2),
            str(result.frame_index or ""),
        )


def export_tasks_dict(
    db: Session,
    user_id: int,
    task_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """导出为 JSON dict"""
    query = db.query(DetectionResult).join(
        DetectionTask, DetectionResult.task_id == DetectionTask.id
    ).filter(DetectionTask.user_id == user_id)

    if task_id:
        query = query.filter(DetectionTask.id == task_id)
    if start_date:
        query = query.filter(DetectionTask.created_at >= start_date)
    if end_date:
        query = query.filter(DetectionTask.created_at <= end_date)

    results = []
    for r in query.all():
        results.append({
            "task_id": r.task_id,
            "task_type": r.task.task_type,
            "filename": r.task.filename,
            "class_name": r.class_name,
            "confidence": r.confidence,
            "bbox": [r.bbox_x1, r.bbox_y1, r.bbox_x2, r.bbox_y2],
            "frame_index": r.frame_index,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        })

    return {"results": results, "total": len(results)}
