"""
共享日志模块 — 统一日志配置
两个服务通过 shared/logger.py 获取统一的 get_logger 工厂函数
"""
import os
import logging
from logging.handlers import RotatingFileHandler

from shared.config import LOG_LEVEL, LOG_DIR, LOG_MAX_BYTES, LOG_BACKUP_COUNT, PROJECT_ROOT

_loggers: dict[str, logging.Logger] = {}

# 确保日志目录存在
_log_dir = os.path.join(PROJECT_ROOT, LOG_DIR)
os.makedirs(_log_dir, exist_ok=True)


def get_logger(name: str) -> logging.Logger:
    """
    获取命名 logger, 自动配置控制台 + 文件输出
    文件按服务名分文件: logs/user_service.log, logs/detection_service.log
    """
    if name in _loggers:
        return _loggers[name]

    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, LOG_LEVEL.upper(), logging.DEBUG))

    # 避免重复 handler
    if logger.handlers:
        _loggers[name] = logger
        return logger

    # 格式
    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # 控制台 handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG)
    console_handler.setFormatter(fmt)
    logger.addHandler(console_handler)

    # 文件 handler (按服务分文件)
    log_file = os.path.join(_log_dir, f"{name}.log")
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    _loggers[name] = logger
    return logger


def sanitize_token(s: str) -> str:
    """脱敏 Token: 仅保留前 8 位, 其余替换为 [REDACTED]"""
    if not s or len(s) < 16:
        return "[REDACTED]"
    return s[:8] + "[REDACTED]"
