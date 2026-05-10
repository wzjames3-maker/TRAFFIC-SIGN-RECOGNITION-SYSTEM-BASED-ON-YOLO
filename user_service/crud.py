"""
用户服务 — 数据库 CRUD 操作
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session
from passlib.context import CryptContext

from user_service.models import User, UserSession

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ============================================================
# 密码处理
# ============================================================

def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)

# ============================================================
# 用户 CRUD
# ============================================================

def get_user_by_username(db: Session, username: str) -> Optional[User]:
    return db.query(User).filter(User.username == username).first()


def get_user_by_id(db: Session, user_id: int) -> Optional[User]:
    return db.query(User).filter(User.id == user_id).first()


def create_user(
    db: Session,
    username: str,
    password: str,
    email: Optional[str] = None,
    role: str = "operator",
) -> User:
    user = User(
        username=username,
        hashed_password=hash_password(password),
        email=email,
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def update_last_login(db: Session, user_id: int):
    user = db.query(User).filter(User.id == user_id).first()
    if user:
        user.last_login = datetime.utcnow()
        db.commit()


def change_password(
    db: Session, user_id: int, old_password: str, new_password: str
) -> bool:
    """修改密码: 先验证旧密码, 通过后更新。返回 True 成功, False 旧密码错误"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return False
    if not verify_password(old_password, user.hashed_password):
        return False
    user.hashed_password = hash_password(new_password)
    db.commit()
    return True


def count_users(db: Session) -> int:
    return db.query(User).count()


def list_users(
    db: Session, page: int = 1, size: int = 20, keyword: Optional[str] = None
) -> tuple:
    query = db.query(User)
    if keyword:
        query = query.filter(User.username.contains(keyword))
    total = query.count()
    users = (
        query.order_by(User.id)
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )
    return users, total


def update_user(db: Session, user_id: int, data: dict) -> Optional[User]:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return None
    for key, value in data.items():
        if value is not None and hasattr(user, key):
            setattr(user, key, value)
    db.commit()
    db.refresh(user)
    return user


def delete_user(db: Session, user_id: int) -> bool:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return False
    # 级联删除关联 sessions
    db.query(UserSession).filter(UserSession.user_id == user_id).delete()
    db.delete(user)
    db.commit()
    return True

# ============================================================
# 会话 CRUD
# ============================================================

def create_session(
    db: Session,
    user_id: int,
    token_jti: str,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    expires_minutes: int = 120,
) -> UserSession:
    session = UserSession(
        user_id=user_id,
        token_jti=token_jti,
        ip_address=ip_address,
        user_agent=user_agent,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=expires_minutes),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def revoke_session(db: Session, token_jti: str) -> bool:
    session = db.query(UserSession).filter(UserSession.token_jti == token_jti).first()
    if not session:
        return False
    session.is_revoked = True
    db.commit()
    return True


def revoke_all_user_sessions(db: Session, user_id: int):
    """撤销某用户所有活跃会话 (密码修改后调用)"""
    db.query(UserSession).filter(
        UserSession.user_id == user_id,
        UserSession.is_revoked == False,
    ).update({"is_revoked": True})
    db.commit()


def get_active_sessions(db: Session, user_id: int) -> list:
    return (
        db.query(UserSession)
        .filter(
            UserSession.user_id == user_id,
            UserSession.is_revoked == False,
            UserSession.expires_at > datetime.now(timezone.utc),
        )
        .all()
    )


def cleanup_expired_sessions(db: Session):
    """清理过期或已撤销的会话记录"""
    db.query(UserSession).filter(
        (UserSession.expires_at < datetime.now(timezone.utc))
        | (UserSession.is_revoked == True)
    ).delete()
    db.commit()


def get_online_users(db: Session) -> list:
    """获取在线用户列表 (拥有活跃会话的用户)"""
    now = datetime.now(timezone.utc)
    sessions = (
        db.query(UserSession)
        .filter(
            UserSession.is_revoked == False,
            UserSession.expires_at > now,
        )
        .all()
    )
    user_ids = list(set(s.user_id for s in sessions))
    if not user_ids:
        return []
    return db.query(User).filter(User.id.in_(user_ids)).all()
