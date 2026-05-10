"""
数据库初始化/迁移脚本
- 创建 users.db 和 detections.db (create_all)
- 创建默认管理员账户 (admin/admin123)
- 自动补齐缺失列 (ALTER TABLE ADD COLUMN)
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from shared.config import USER_DB_PATH, DETECTION_DB_PATH
from shared.database import get_engine, get_session_factory, Base
from shared.logger import get_logger

logger = get_logger("init_db")


def migrate_add_columns(engine, model_class):
    """对比 models 定义与 PRAGMA table_info, 自动 ALTER TABLE ADD COLUMN"""
    import sqlalchemy as sa
    insp = sa.inspect(engine)
    table_name = model_class.__tablename__

    if table_name not in insp.get_table_names():
        return  # 表不存在, create_all 会处理

    existing_cols = {c["name"] for c in insp.get_columns(table_name)}
    model_cols = {c.name for c in model_class.__table__.columns}

    for col in model_class.__table__.columns:
        if col.name not in existing_cols:
            col_type = str(col.type)
            nullable = "" if col.nullable else "NOT NULL"
            default_val = None
            if col.default and col.default.arg is not None:
                if isinstance(col.default.arg, str):
                    default_val = f"DEFAULT '{col.default.arg}'"
                elif isinstance(col.default.arg, (int, float)):
                    default_val = f"DEFAULT {col.default.arg}"
                elif col.default.is_callable:
                    default_val = ""

            sql = f"ALTER TABLE {table_name} ADD COLUMN {col.name} {col_type} {nullable} {default_val or ''}"
            logger.info(f"迁移: {sql.strip()}")
            try:
                with engine.connect() as conn:
                    conn.execute(sa.text(sql))
                    conn.commit()
            except Exception as e:
                logger.warning(f"迁移跳过 (可能列已存在): {e}")


def main():
    logger.info("=== 数据库初始化 ===")

    # User DB
    user_engine = get_engine(USER_DB_PATH)
    from user_service.models import User, UserSession
    Base.metadata.create_all(bind=user_engine)
    logger.info(f"users.db 表创建完成: {USER_DB_PATH}")

    # 迁移
    migrate_add_columns(user_engine, User)
    migrate_add_columns(user_engine, UserSession)

    # 创建默认管理员
    SessionLocal = get_session_factory(user_engine)
    db = SessionLocal()
    try:
        from user_service.crud import get_user_by_username, create_user, count_users
        if count_users(db) == 0:
            create_user(db, "admin", "admin123", role="admin")
            logger.info("默认管理员已创建: admin / admin123")
        else:
            logger.info(f"已有 {count_users(db)} 个用户, 跳过默认管理员创建")
    finally:
        db.close()

    # Detection DB
    det_engine = get_engine(DETECTION_DB_PATH)
    from detection_service.models import DetectionTask, DetectionResult
    Base.metadata.create_all(bind=det_engine)
    logger.info(f"detections.db 表创建完成: {DETECTION_DB_PATH}")

    # 迁移
    migrate_add_columns(det_engine, DetectionTask)
    migrate_add_columns(det_engine, DetectionResult)

    logger.info("=== 数据库初始化完成 ===")


if __name__ == "__main__":
    main()
