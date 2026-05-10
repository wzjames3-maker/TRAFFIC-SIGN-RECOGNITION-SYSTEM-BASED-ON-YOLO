"""
历史数据路由 — 检测记录查询/统计/导出/删除
"""
import csv
import io
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Request, Query
from fastapi.responses import StreamingResponse, JSONResponse
from sqlalchemy.orm import Session

from shared.auth import get_current_user
from shared.exceptions import NotFoundError, BusinessError
from shared.logger import get_logger

from detection_service.schemas import TaskResponse, TaskListItem, ClassStatsItem
from detection_service.crud import (
    get_tasks, get_task_detail, get_stats, get_class_stats,
    delete_task, clear_user_data, export_tasks_generator, export_tasks_dict,
    get_today_count, get_daily_trend, get_time_stats,
)

logger = get_logger("detection_service")
router = APIRouter(prefix="/api/history", tags=["history"])


def get_db(request: Request):
    db = request.app.state.db_session_factory()
    try:
        yield db
    finally:
        db.close()


# ============================================================
# GET /api/history/tasks
# ============================================================

@router.get("/tasks")
async def list_tasks(
    request: Request,
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    task_type: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
):
    tasks, total = get_tasks(
        db, current_user["user_id"],
        page=page, size=size,
        task_type=task_type,
        start_date=start_date,
        end_date=end_date,
    )
    return {
        "items": [TaskListItem.model_validate(t) for t in tasks],
        "total": total,
        "page": page,
        "size": size,
    }


# ============================================================
# GET /api/history/tasks/{id}
# ============================================================

@router.get("/tasks/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    task = get_task_detail(db, task_id)
    if not task:
        raise NotFoundError("任务不存在")
    if task.user_id != current_user["user_id"]:
        raise NotFoundError("任务不存在")
    return TaskResponse.model_validate(task)


# ============================================================
# DELETE /api/history/tasks/{id}
# ============================================================

@router.delete("/tasks/{task_id}")
async def del_task(
    task_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    task = get_task_detail(db, task_id)
    if not task or task.user_id != current_user["user_id"]:
        raise NotFoundError("任务不存在")
    delete_task(db, task_id)
    return {"detail": "已删除", "error_code": "SUCCESS"}


# ============================================================
# GET /api/history/stats
# ============================================================

@router.get("/stats")
async def history_stats(
    request: Request,
    db: Session = Depends(get_db),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
):
    stats = get_stats(db, current_user["user_id"], start_date, end_date)
    return stats


# ============================================================
# GET /api/history/stats/by-class
# ============================================================

@router.get("/stats/by-class")
async def class_stats(
    request: Request,
    db: Session = Depends(get_db),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
):
    items = get_class_stats(db, current_user["user_id"], start_date, end_date)
    return {"items": items}


# ============================================================
# GET /api/history/dashboard — 仪表盘聚合数据
# ============================================================

@router.get("/dashboard")
async def dashboard_data(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    uid = current_user["user_id"]
    today_count = get_today_count(db, uid)
    time_stats = get_time_stats(db, uid)
    daily_trend = get_daily_trend(db, uid, days=7)
    recent_tasks, _ = get_tasks(db, uid, page=1, size=10)
    total_stats = get_stats(db, uid)

    return {
        "today_count": today_count,
        "total_files": total_stats["total_files"],
        "total_detections": total_stats["total_detections"],
        "time_stats": time_stats,
        "daily_trend": daily_trend,
        "recent_tasks": [TaskListItem.model_validate(t) for t in recent_tasks],
    }


# ============================================================
# GET /api/history/export/csv
# ============================================================

@router.get("/export/csv")
async def export_csv(
    request: Request,
    db: Session = Depends(get_db),
    task_id: Optional[int] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
):
    output = io.StringIO()
    writer = csv.writer(output)
    gen = export_tasks_generator(db, current_user["user_id"], task_id, start_date, end_date)
    for row in gen:
        writer.writerow(row)
    output.seek(0)
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode('utf-8-sig')),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=detections.csv"},
    )


# ============================================================
# GET /api/history/export/json
# ============================================================

@router.get("/export/json")
async def export_json(
    request: Request,
    db: Session = Depends(get_db),
    task_id: Optional[int] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
):
    data = export_tasks_dict(db, current_user["user_id"], task_id, start_date, end_date)
    return JSONResponse(data)
