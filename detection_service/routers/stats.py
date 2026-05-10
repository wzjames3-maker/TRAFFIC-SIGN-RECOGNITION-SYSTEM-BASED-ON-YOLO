"""
兼容旧接口 — 保留返回格式不变, 所有接口需认证
"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from shared.auth import get_current_user, require_role
from shared.logger import get_logger
from detection_service.crud import get_stats, get_class_stats, clear_user_data, get_tasks

logger = get_logger("detection_service")
router = APIRouter(tags=["legacy"])


def get_db(request: Request):
    db = request.app.state.db_session_factory()
    try:
        yield db
    finally:
        db.close()


@router.get("/api/stats")
async def api_stats(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    stats = get_stats(db, current_user["user_id"])
    class_stats = get_class_stats(db, current_user["user_id"])
    return {
        "total_detections": stats["total_detections"],
        "total_files": stats["total_files"],
        "detection_counts": {c["class_name"]: c["count"] for c in class_stats},
        "type_count": len(class_stats),
    }


@router.get("/api/log")
async def api_log(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    tasks, _ = get_tasks(db, current_user["user_id"], page=1, size=100)
    log = []
    for task in tasks:
        for r in task.results:
            log.append({
                "time": task.created_at.strftime("%H:%M:%S") if task.created_at else "",
                "file": task.filename or "",
                "type": r.class_name,
                "confidence": f"{r.confidence:.1%}",
                "frame": str(r.frame_index) if r.frame_index else "-",
            })
    return {"log": log}


@router.post("/api/clear")
async def api_clear(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role("admin", "operator")),
):
    clear_user_data(db, current_user["user_id"])
    return {"status": "ok"}
