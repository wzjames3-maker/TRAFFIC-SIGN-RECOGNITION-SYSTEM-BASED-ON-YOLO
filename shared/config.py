"""
共享配置模块 — 两个微服务共同引用
支持环境变量覆盖 (生产部署场景)
"""
import os
import secrets

# ============================================================
# 项目根目录
# ============================================================
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ============================================================
# JWT 认证
# ============================================================
# 密钥获取优先级: 环境变量 > 持久化文件 > 随机生成并持久化
_JWT_SECRET_FILE = os.path.join(PROJECT_ROOT, ".jwt_secret")

def _load_or_create_jwt_secret() -> str:
    """加载或创建 JWT 密钥，确保持久化（跨进程一致）"""
    if env_key := os.getenv("JWT_SECRET_KEY"):
        return env_key
    try:
        with open(_JWT_SECRET_FILE, "r") as f:
            return f.read().strip()
    except FileNotFoundError:
        key = secrets.token_hex(32)
        with open(_JWT_SECRET_FILE, "w") as f:
            f.write(key)
        return key

JWT_SECRET_KEY = _load_or_create_jwt_secret()
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = 120  # Access Token 有效期 2 小时

# ============================================================
# 服务地址
# ============================================================
USER_SERVICE_URL = os.getenv("USER_SERVICE_URL", "http://127.0.0.1:8001")
DETECTION_SERVICE_URL = os.getenv("DETECTION_SERVICE_URL", "http://127.0.0.1:8000")

# ============================================================
# 数据库路径 (使用绝对路径避免 CWD 变化问题)
# ============================================================
_user_db_file = os.path.join(PROJECT_ROOT, "user_service", "users.db")
_det_db_file = os.path.join(PROJECT_ROOT, "detection_service", "detections.db")
USER_DB_PATH = os.getenv("USER_DB_PATH", f"sqlite:///{_user_db_file}")
DETECTION_DB_PATH = os.getenv("DETECTION_DB_PATH", f"sqlite:///{_det_db_file}")

# ============================================================
# 文件上传限制
# ============================================================
MAX_IMAGE_SIZE = 20 * 1024 * 1024   # 20MB
MAX_VIDEO_SIZE = 500 * 1024 * 1024  # 500MB

# ============================================================
# 日志
# ============================================================
LOG_LEVEL = os.getenv("LOG_LEVEL", "DEBUG")
LOG_DIR = os.getenv("LOG_DIR", "logs")
LOG_MAX_BYTES = 10 * 1024 * 1024   # 10MB
LOG_BACKUP_COUNT = 5

# ============================================================
# 视频任务超时
# ============================================================
VIDEO_TASK_TIMEOUT_MINUTES = 30  # 视频任务超过此时间自动标记为 failed

# ============================================================
# 开发模式 (检测服务内置代理)
# ============================================================
WITH_GATEWAY = os.getenv("WITH_GATEWAY", "0") == "1"

# ============================================================
# 注册控制
# ============================================================
ALLOW_REGISTRATION = os.getenv("ALLOW_REGISTRATION", "1") == "1"
