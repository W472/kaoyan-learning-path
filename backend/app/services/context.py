"""请求上下文助手。"""
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..models import User
from .mastery import LearnerSnapshot


def snapshot_for(db: Session, user: User) -> LearnerSnapshot:
    if not user.profile:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="学习画像尚未初始化"
        )
    return LearnerSnapshot(db, user, user.profile)
