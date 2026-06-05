"""
检测微服务 — FastAPI 入口
端口 8000, SQLite detections.db
"""
import sys, os, time, asyncio
from datetime import datetime
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# ★ 必须在 import ultralytics 之前 patch torch.load
# PyTorch 2.6+ 将 torch.load 默认 weights_only 改为 True，
# 导致 YOLO 自定义类 DetectionModel 被拒绝。
try:
    import torch
    _original_torch_load = torch.load
    def _patched_torch_load(*args, **kwargs):
        if 'weights_only' not in kwargs:
            kwargs['weights_only'] = False
        return _original_torch_load(*args, **kwargs)
    torch.load = _patched_torch_load
except (ImportError, Exception):
    pass

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse
from starlette.middleware.base import BaseHTTPMiddleware

from shared.config import DETECTION_DB_PATH, USER_SERVICE_URL, WITH_GATEWAY
from shared.database import get_engine, get_session_factory, Base
from shared.middleware import setup_cors, NoCacheStaticMiddleware
from shared.exceptions import register_exception_handlers
from shared.logger import get_logger

from detection_service import models  # noqa
from detection_service.crud import timeout_stale_tasks

logger = get_logger("detection_service")

# ============================================================
# 全局线程池 (YOLO 推理是 CPU/GPU 密集型)
# ============================================================
executor = ThreadPoolExecutor(max_workers=4)

# ============================================================
# 路径
# ============================================================
PROJECT_ROOT = Path(__file__).parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"
TEMP_DIR = PROJECT_ROOT / "detection_service" / "temp"
UPLOAD_DIR = PROJECT_ROOT / "detection_service" / "uploads"
TEMP_DIR.mkdir(exist_ok=True)
UPLOAD_DIR.mkdir(exist_ok=True)


# ============================================================
# AppState
# ============================================================
class AppState:
    def __init__(self):
        self.model = None
        self.model_path = None
        # 默认优先用 GPU，没有则回退 CPU
        self.model_device = "cpu"
        try:
            import torch
            if torch.cuda.is_available():
                self.model_device = "cuda:0"
        except Exception:
            pass
        self.model_status = "未加载"
        self.video_tasks = {}
        self.camera_task = None
        self.db_session_factory = None

        self.model_search_paths = [
            str(PROJECT_ROOT / "best.pt"),
            str(PROJECT_ROOT / "weights" / "best.pt"),
            str(PROJECT_ROOT / "backend" / "best.pt"),
        ]

    def find_default_model(self):
        for p in self.model_search_paths:
            if os.path.exists(p):
                return p
        return None


# ============================================================
# Lifespan — 替代弃用的 on_event
# ============================================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup
    model_path = state.find_default_model()
    if model_path:
        try:
            from ultralytics import YOLO
            state.model = YOLO(model_path)
            if state.model_device != "cpu":
                try:
                    state.model.to(state.model_device)
                except Exception:
                    state.model_device = "cpu"
                    state.model.to("cpu")
            state.model_path = model_path
            state.model_status = "就绪"
            logger.info(f"模型已加载: {model_path} ({state.model_device})")
        except Exception as e:
            state.model_status = f"加载失败: {e}"
            logger.warning(f"模型加载失败: {e}")

    # 定时清理超时任务
    async def stale_task_cleaner():
        while True:
            await asyncio.sleep(300)
            try:
                db = SessionLocal()
                n = timeout_stale_tasks(db)
                if n:
                    logger.info(f"超时任务清理: {n} 个任务标记为 failed")
                db.close()
            except Exception as e:
                logger.error(f"超时任务清理失败: {e}")

    cleanup_task = asyncio.create_task(stale_task_cleaner())

    yield  # 服务运行中

    # shutdown
    cleanup_task.cancel()
    executor.shutdown(wait=False)
    for t in state.video_tasks.values():
        t.stop()
    if state.camera_task:
        state.camera_task.stop()
    logger.info("检测服务已停止")


# ============================================================
# App
# ============================================================
app = FastAPI(title="Detection Service", version="2.2.0", lifespan=lifespan)

setup_cors(app)
register_exception_handlers(app)
app.add_middleware(NoCacheStaticMiddleware)

# 请求日志中间件
class LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        token = request.headers.get("authorization", "-")
        if token != "-" and len(token) > 20:
            token = token[:15] + "[REDACTED]"
        logger.debug(f"{request.method} {request.url.path} token={token} → {response.status_code}")
        return response
app.add_middleware(LoggingMiddleware)

# 静态文件
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR / "static")), name="static")

# ============================================================
# 数据库
# ============================================================
engine = get_engine(DETECTION_DB_PATH)
SessionLocal = get_session_factory(engine)
Base.metadata.create_all(bind=engine)

state = AppState()
state.db_session_factory = SessionLocal
app.state = state

# 注入 executor 到 detect router
from detection_service.routers import detect
detect.EXECUTOR = executor

# ============================================================
# 路由
# ============================================================
from detection_service.routers import detect, model_mgmt, history, stats
app.include_router(detect.router)
app.include_router(model_mgmt.router)
app.include_router(history.router)
app.include_router(stats.router)


# ============================================================
# 前端页面
# ============================================================
@app.get("/login")
async def login_page():
    return FileResponse(
        str(FRONTEND_DIR / "templates" / "login.html"),
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@app.get("/")
async def index():
    return FileResponse(
        str(FRONTEND_DIR / "templates" / "index.html"),
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


# ============================================================
# 开发模式代理: 将 /api/auth/* 和 /api/users/* 代理到 user_service
# ============================================================
if not WITH_GATEWAY:
    import json as _json
    import urllib.request
    import urllib.error
    from fastapi.responses import JSONResponse

    PROXY_PREFIXES = ["/api/auth", "/api/users"]

    def _do_proxy(method: str, url: str, headers: dict, body: bytes | None):
        """同步代理请求 — 使用 Python 内置 urllib, 无第三方依赖"""
        req = urllib.request.Request(url, data=body, method=method)
        for k, v in headers.items():
            if k.lower() not in ("host", "content-length", "transfer-encoding"):
                req.add_header(k, v)
        try:
            resp = urllib.request.urlopen(req, timeout=30)
            return resp.status, resp.read(), resp.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    async def proxy_to_user_service(request: Request):
        path = request.url.path
        for prefix in PROXY_PREFIXES:
            if path.startswith(prefix):
                break
        else:
            return None

        target_url = f"{USER_SERVICE_URL}{path}"
        if request.url.query:
            target_url += f"?{request.url.query}"

        headers = dict(request.headers)
        headers.pop("host", None)
        body = await request.body() if request.method in ("POST", "PUT", "PATCH") else None

        print(f"[PROXY] {request.method} {path} → {target_url}", flush=True)

        last_error = None
        for attempt in range(3):
            try:
                status, resp_body, resp_headers = await asyncio.to_thread(
                    _do_proxy, request.method, target_url, headers, body
                )
                print(f"[PROXY] attempt {attempt+1} → {status}", flush=True)
                content_type = resp_headers.get("Content-Type", "") if resp_headers else ""
                if "application/json" in content_type:
                    content = _json.loads(resp_body)
                else:
                    content = {"detail": resp_body.decode("utf-8", errors="replace")}
                return JSONResponse(content=content, status_code=status)
            except Exception as e:
                last_error = e
                print(f"[PROXY] attempt {attempt+1} FAILED: {type(e).__name__}: {e}", flush=True)
                if attempt < 2:
                    await asyncio.sleep(0.5 * (attempt + 1))

        print(f"[PROXY] ALL 3 ATTEMPTS FAILED for {path}: {last_error}", flush=True)
        return JSONResponse({"detail": "服务暂不可用", "error_code": "PROXY_ERROR"}, status_code=502)

    @app.middleware("http")
    async def dev_proxy_middleware(request: Request, call_next):
        response = await proxy_to_user_service(request)
        if response is not None:
            return response
        return await call_next(request)


# ============================================================
# 健康检查
# ============================================================
@app.get("/health")
async def health():
    return {"status": "ok", "service": "detection_service"}


# ============================================================
# 启动
# ============================================================
if __name__ == "__main__":
    import uvicorn
    logger.info("Detection Service 启动中...")
    uvicorn.run(app, host="127.0.0.1", port=8000)
