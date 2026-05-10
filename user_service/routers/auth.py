"""
用户服务 — 认证路由
POST /api/auth/register, /login, /logout, /refresh, /password
GET /api/auth/me
"""
import jwt
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from shared.auth import create_access_token, get_current_user, get_token_jti
from shared.exceptions import ConflictError, BusinessError, ForbiddenError
from shared.logger import get_logger
from shared.config import JWT_SECRET_KEY, JWT_ALGORITHM

from user_service.schemas import (
    RegisterRequest, LoginRequest, PasswordChangeRequest,
    UserResponse, LoginResponse,
)
from user_service.crud import (
    get_user_by_username, get_user_by_id, create_user, count_users,
    verify_password, update_last_login, change_password,
    create_session, revoke_session, revoke_all_user_sessions,
    cleanup_expired_sessions,
)
from user_service.models import User

logger = get_logger("user_service")
router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/config")
async def get_auth_config():
    """返回认证配置（无需登录）"""
    from shared.config import ALLOW_REGISTRATION
    return {"allow_registration": ALLOW_REGISTRATION}


def get_db(request: Request):
    """FastAPI 依赖注入: 请求级 DB session, 自动关闭"""
    db = request.app.state.db_session_factory()
    try:
        yield db
    finally:
        db.close()


# ============================================================
# POST /api/auth/register
# ============================================================

@router.post("/register", response_model=UserResponse)
async def register(req: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    from shared.config import ALLOW_REGISTRATION
    if not ALLOW_REGISTRATION:
        raise ForbiddenError("注册功能已关闭, 请联系管理员创建账户")

    if get_user_by_username(db, req.username):
        raise ConflictError(f"用户名 '{req.username}' 已存在")

    if req.email and db.query(User).filter(User.email == req.email).first():
        raise ConflictError("该邮箱已被注册")

    # 第一个注册的用户自动设为 admin
    role = "admin" if count_users(db) == 0 else "operator"

    user = create_user(db, req.username, req.password, req.email, role)
    logger.info(f"用户注册: username={user.username}, role={user.role}")

    return UserResponse.model_validate(user)


# ============================================================
# POST /api/auth/login
# ============================================================

@router.post("/login", response_model=LoginResponse)
async def login(req: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = get_user_by_username(db, req.username)
    if not user:
        raise BusinessError("用户名或密码错误")

    if not verify_password(req.password, user.hashed_password):
        raise BusinessError("用户名或密码错误")

    if not user.is_active:
        raise ForbiddenError("账户已被禁用, 请联系管理员")

    # 清理过期会话
    cleanup_expired_sessions(db)

    # 签发 Token
    token_data = {"sub": user.username, "user_id": user.id, "role": user.role}
    token = create_access_token(token_data)

    payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])

    # 创建会话记录
    create_session(
        db,
        user_id=user.id,
        token_jti=payload["jti"],
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    # 更新最近登录时间
    update_last_login(db, user.id)

    logger.info(f"用户登录: username={user.username}, role={user.role}")

    return LoginResponse(
        access_token=token,
        user_info=UserResponse.model_validate(user),
    )


# ============================================================
# POST /api/auth/logout
# ============================================================

@router.post("/logout")
async def logout(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    token_jti: str = Depends(get_token_jti),
):
    revoke_session(db, token_jti)
    logger.info(f"用户注销: username={current_user['username']}")
    return {"detail": "已注销", "error_code": "SUCCESS"}


# ============================================================
# POST /api/auth/refresh
# ============================================================

@router.post("/refresh", response_model=LoginResponse)
async def refresh_token(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    old_jti: str = Depends(get_token_jti),
):
    # 撤销旧 session
    revoke_session(db, old_jti)

    # 签发新 Token
    user = get_user_by_id(db, current_user["user_id"])
    token_data = {"sub": user.username, "user_id": user.id, "role": user.role}
    token = create_access_token(token_data)

    payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])

    create_session(
        db,
        user_id=user.id,
        token_jti=payload["jti"],
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    return LoginResponse(
        access_token=token,
        user_info=UserResponse.model_validate(user),
    )


# ============================================================
# GET /api/auth/me
# ============================================================

@router.get("/me", response_model=UserResponse)
async def get_me(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    user = get_user_by_id(db, current_user["user_id"])
    if not user:
        raise BusinessError("用户不存在")
    return UserResponse.model_validate(user)


# ============================================================
# PUT /api/auth/password
# ============================================================

@router.put("/password")
async def update_password(
    req: PasswordChangeRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if not change_password(db, current_user["user_id"], req.old_password, req.new_password):
        raise BusinessError("旧密码错误")

    # 撤销所有旧会话, 要求重新登录
    revoke_all_user_sessions(db, current_user["user_id"])

    logger.info(f"用户修改密码: username={current_user['username']}")
    return {"detail": "密码修改成功, 请重新登录", "error_code": "SUCCESS"}
