"""
用户微服务 — FastAPI 入口
端口 8001, SQLite users.db
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi import FastAPI
from fastapi.responses import JSONResponse, RedirectResponse

from shared.config import USER_DB_PATH
from shared.database import get_engine, get_session_factory, Base
from shared.middleware import setup_cors
from shared.exceptions import register_exception_handlers
from shared.logger import get_logger

from user_service import models  # noqa: F401 - register ORM models
from user_service.routers import auth, users

logger = get_logger("user_service")

# ============================================================
# App 初始化
# ============================================================
app = FastAPI(title="User Service", version="2.2.0")

setup_cors(app)
register_exception_handlers(app)

# 导入路由
app.include_router(auth.router)
app.include_router(users.router)

# @app.middleware 不能用，改用 add_middleware 方式注入日志
from starlette.middleware.base import BaseHTTPMiddleware

class LoggingMiddleware(BaseHTTPMiddleware):
    """请求日志中间件：记录路径 + Token 脱敏"""
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        token = request.headers.get("authorization", "-")
        if token != "-" and len(token) > 20:
            token = token[:15] + "[REDACTED]"
        logger.debug(f"{request.method} {request.url.path} token={token} → {response.status_code}")
        return response

app.add_middleware(LoggingMiddleware)


# ============================================================
# 数据库
# ============================================================
engine = get_engine(USER_DB_PATH)
SessionLocal = get_session_factory(engine)
Base.metadata.create_all(bind=engine)

app.state.db_session_factory = SessionLocal
app.state.engine = engine


# ============================================================
# 根路由 & 健康检查
# ============================================================
@app.get("/")
async def root():
    from shared.config import DETECTION_SERVICE_URL
    return {
        "service": "user_service",
        "version": "2.2.0",
        "docs": "/docs",
        "tip": f"前端页面请访问 {DETECTION_SERVICE_URL}",
    }


@app.get("/health")
async def health():
    return {"status": "ok", "service": "user_service"}


# ============================================================
# 启动
# ============================================================
if __name__ == "__main__":
    import uvicorn
    logger.info("User Service 启动中...")
    uvicorn.run(app, host="127.0.0.1", port=8001)
