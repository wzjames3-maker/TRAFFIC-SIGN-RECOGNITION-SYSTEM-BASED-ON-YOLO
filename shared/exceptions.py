"""
共享异常模块 — 自定义异常类
由全局 exception_handler 统一捕获并转换为标准错误响应
"""


class AppException(Exception):
    """应用层业务异常基类"""
    def __init__(self, detail: str, error_code: str, status_code: int = 400):
        self.detail = detail
        self.error_code = error_code
        self.status_code = status_code


class ConflictError(AppException):
    """资源冲突 (如用户名已存在)"""
    def __init__(self, detail: str):
        super().__init__(detail=detail, error_code="CONFLICT", status_code=409)


class BusinessError(AppException):
    """业务逻辑错误 (如旧密码错误)"""
    def __init__(self, detail: str):
        super().__init__(detail=detail, error_code="BUSINESS_ERROR", status_code=422)


class ForbiddenError(AppException):
    """权限不足"""
    def __init__(self, detail: str = "权限不足"):
        super().__init__(detail=detail, error_code="FORBIDDEN", status_code=403)


class NotFoundError(AppException):
    """资源不存在"""
    def __init__(self, detail: str = "资源不存在"):
        super().__init__(detail=detail, error_code="NOT_FOUND", status_code=404)


class PayloadTooLargeError(AppException):
    """上传文件超大"""
    def __init__(self, detail: str = "文件大小超出限制"):
        super().__init__(detail=detail, error_code="PAYLOAD_TOO_LARGE", status_code=413)


def register_exception_handlers(app):
    """
    为 FastAPI app 注册全局异常处理器
    将 AppException 子类转换为统一的 {detail, error_code} 格式
    """
    from fastapi.responses import JSONResponse
    from fastapi import Request

    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "error_code": exc.error_code},
        )

    @app.exception_handler(Exception)
    async def general_exception_handler(request: Request, exc: Exception):
        # 记录完整异常到日志, 生产环境不暴露内部堆栈
        import logging
        logger = logging.getLogger("app")
        logger.exception(f"Unhandled exception: {exc}")
        return JSONResponse(
            status_code=500,
            content={
                "detail": "服务器内部错误, 请稍后重试",
                "error_code": "INTERNAL_ERROR",
            },
        )
