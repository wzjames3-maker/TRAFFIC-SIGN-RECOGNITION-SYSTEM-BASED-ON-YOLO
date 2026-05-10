"""
共享认证模块 — JWT 签发/验证/依赖注入
user_service 和 detection_service 共同引用
"""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from shared.config import JWT_SECRET_KEY, JWT_ALGORITHM, JWT_EXPIRE_MINUTES

security_scheme = HTTPBearer(auto_error=False)

# ============================================================
# JWT 签发 & 解码
# ============================================================

def create_access_token(data: dict) -> str:
    """
    签发 JWT access token
    data 至少包含: {"sub": username, "user_id": int, "role": str}
    自动注入 jti (Token ID), exp, iat
    """
    to_encode = data.copy()
    to_encode["jti"] = uuid.uuid4().hex
    to_encode["iat"] = datetime.now(timezone.utc)
    to_encode["exp"] = datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES)
    return jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    """
    验证并解码 JWT, 返回 payload dict
    - 签名无效 → HTTPException(401)
    - Token 过期 → HTTPException(401)
    """
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail={
            "detail": "Token 已过期, 请重新登录",
            "error_code": "UNAUTHORIZED",
        })
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail={
            "detail": "Token 无效",
            "error_code": "UNAUTHORIZED",
        })


# ============================================================
# FastAPI 依赖注入
# ============================================================

async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
) -> dict:
    """
    从 Authorization: Bearer <token> header 解析当前用户
    返回: {"user_id": int, "username": str, "role": str}
    """
    if credentials is None:
        raise HTTPException(status_code=401, detail={
            "detail": "未提供认证 Token",
            "error_code": "UNAUTHORIZED",
        })
    payload = decode_token(credentials.credentials)
    return {
        "user_id": payload.get("user_id"),
        "username": payload.get("sub"),
        "role": payload.get("role", "operator"),
    }


def get_token_jti(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
) -> str:
    """从当前 Token 中提取 jti (用于注销)"""
    if credentials is None:
        raise HTTPException(status_code=401, detail={
            "detail": "未提供认证 Token",
            "error_code": "UNAUTHORIZED",
        })
    payload = decode_token(credentials.credentials)
    return payload.get("jti", "")


def require_role(*roles: str):
    """
    角色权限依赖注入工厂
    用法: @app.get("/admin", dependencies=[Depends(require_role("admin"))])
    """
    async def role_checker(current_user: dict = Depends(get_current_user)):
        if current_user["role"] not in roles:
            raise HTTPException(status_code=403, detail={
                "detail": "权限不足",
                "error_code": "FORBIDDEN",
            })
        return current_user
    return role_checker
