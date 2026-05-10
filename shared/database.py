"""
共享数据库模块 — SQLAlchemy Engine / Session 工厂
每个服务使用独立的 DB 文件, WAL 模式 + 外键约束
"""
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base

Base = declarative_base()


def get_engine(db_url: str):
    """
    创建 SQLAlchemy Engine, 启用 SQLite WAL 模式和外键约束
    """
    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False},
        echo=False,
    )

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def get_session_factory(engine):
    """返回 SessionLocal 工厂函数, 用于每个请求创建独立 session"""
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)
