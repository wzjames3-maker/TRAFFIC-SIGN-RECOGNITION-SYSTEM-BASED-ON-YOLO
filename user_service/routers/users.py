"""
用户服务 — 用户管理路由 (仅管理员)
GET/PUT/DELETE /api/users/...
"""
from fastapi import APIRouter, Depends, Request, Query
from sqlalchemy.orm import Session

from shared.auth import require_role, get_current_user
from shared.exceptions import BusinessError, NotFoundError
from shared.logger import get_logger

from user_service.schemas import UserResponse, UserUpdateRequest
from user_service.crud import (
    get_user_by_id,
    list_users,
    update_user,
    delete_user,
    get_online_users,
)
from user_service.models import User

logger = get_logger("user_service")
router = APIRouter(prefix="/api/users", tags=["users"])


def get_db(request: Request):
    """FastAPI 依赖注入: 请求级 DB session, 自动关闭"""
    db = request.app.state.db_session_factory()
    try:
        yield db
    finally:
        db.close()


# ============================================================
# GET /api/users — 用户列表 (分页)
# ============================================================

@router.get("")
async def get_users(
    request: Request,
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    keyword: str = Query(None),
    _: dict = Depends(require_role("admin")),
):
    users, total = list_users(db, page=page, size=size, keyword=keyword)
    return {
        "items": [UserResponse.model_validate(u) for u in users],
        "total": total,
        "page": page,
        "size": size,
    }


# ============================================================
# GET /api/users/online — 在线用户列表
# ============================================================

@router.get("/online")
async def online_users(
    db: Session = Depends(get_db),
    _: dict = Depends(require_role("admin")),
):
    users = get_online_users(db)
    return {"items": [UserResponse.model_validate(u) for u in users]}


# ============================================================
# GET /api/users/{id} — 用户详情
# ============================================================

@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    _: dict = Depends(require_role("admin")),
):
    user = get_user_by_id(db, user_id)
    if not user:
        raise NotFoundError("用户不存在")
    return UserResponse.model_validate(user)


# ============================================================
# PUT /api/users/{id} — 修改用户
# ============================================================

@router.put("/{user_id}", response_model=UserResponse)
async def put_user(
    user_id: int,
    req: UserUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    _: dict = Depends(require_role("admin")),
):
    user = get_user_by_id(db, user_id)
    if not user:
        raise NotFoundError("用户不存在")

    # 不能修改自己的角色 (防止锁死)
    if user_id == current_user["user_id"] and req.role is not None:
        raise BusinessError("不能修改自己的角色")

    update_data = {}
    if req.email is not None:
        update_data["email"] = req.email
    if req.role is not None:
        update_data["role"] = req.role
    if req.is_active is not None:
        update_data["is_active"] = req.is_active

    updated = update_user(db, user_id, update_data)
    logger.info(f"管理员修改用户: target_id={user_id}, fields={list(update_data.keys())}")
    return UserResponse.model_validate(updated)


# ============================================================
# DELETE /api/users/{id} — 删除用户
# ============================================================

@router.delete("/{user_id}")
async def del_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    _: dict = Depends(require_role("admin")),
):
    # 不能删除自己
    if user_id == current_user["user_id"]:
        raise BusinessError("不能删除自己")

    user = get_user_by_id(db, user_id)
    if not user:
        raise NotFoundError("用户不存在")

    # 不能删除最后一个 admin
    if user.role == "admin":
        admin_count = db.query(User).filter(User.role == "admin").count()
        if admin_count <= 1:
            raise BusinessError("不能删除最后一个管理员")

    delete_user(db, user_id)
    logger.info(f"管理员删除用户: target_id={user_id}, username={user.username}")
    return {"detail": "用户已删除", "error_code": "SUCCESS"}
