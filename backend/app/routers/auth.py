"""认证：注册、登录、会话与当前用户。"""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import SESSION_TTL_DAYS
from ..database import get_db
from ..deps import get_current_user
from ..models import User, UserSession
from ..schemas import CredentialsIn, RegisterIn
from ..security import hash_password, new_token, verify_password
from ..seed_data import make_profile
from ..services.stats import profile_dict

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _issue_token(db: Session, user: User) -> str:
    token = new_token()
    db.add(UserSession(
        token=token,
        user_id=user.id,
        expires_at=datetime.utcnow() + timedelta(days=SESSION_TTL_DAYS),
    ))
    db.commit()
    return token


def _user_dict(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "displayName": user.display_name,
        "profile": profile_dict(user.profile) if user.profile else None,
    }


@router.post("/register")
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    exists = db.scalar(select(User).where(User.username == payload.username))
    if exists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="用户名已被占用")
    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name or payload.username,
    )
    profile = make_profile()
    profile.name = payload.display_name or payload.username
    profile.school = "待设置"
    profile.major = "待设置"
    user.profile = profile
    db.add(user)
    db.commit()
    db.refresh(user)
    token = _issue_token(db, user)
    return {"token": token, "user": _user_dict(user)}


@router.post("/login")
def login(payload: CredentialsIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == payload.username))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误"
        )
    now = datetime.utcnow()
    for expired in db.scalars(
        select(UserSession).where(UserSession.expires_at < now)
    ).all():
        db.delete(expired)
    db.commit()
    token = _issue_token(db, user)
    return {"token": token, "user": _user_dict(user)}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"user": _user_dict(user)}


@router.post("/logout")
def logout(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(UserSession).filter(UserSession.user_id == user.id).delete()
    db.commit()
    return {"ok": True}
