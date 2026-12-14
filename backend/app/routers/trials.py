"""小组试用：反馈录入、汇总与删除。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import TrialFeedback, User
from ..schemas import TrialIn
from ..services.trials import trial_payload

router = APIRouter(prefix="/api", tags=["trials"])


@router.get("/trials")
def list_trials(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return trial_payload(db, user)


@router.post("/trials")
def create_trial(
    payload: TrialIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = TrialFeedback(
        user_id=user.id,
        participant=payload.participant.strip(),
        group_name=payload.group_name.strip() or "A组",
        version=payload.version.strip() or "v2.0",
        satisfaction=payload.satisfaction,
        usability=payload.usability,
        workload=payload.workload,
        completion=payload.completion,
        mastery_gain=payload.mastery_gain,
        comment=payload.comment.strip(),
    )
    db.add(row)
    db.commit()
    return {"message": "已记录一条小组试用反馈", **trial_payload(db, user)}


@router.delete("/trials/{feedback_id}")
def delete_trial(
    feedback_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.scalar(
        select(TrialFeedback).where(
            TrialFeedback.id == feedback_id,
            TrialFeedback.user_id == user.id,
        )
    )
    if not row:
        raise HTTPException(status_code=404, detail="试用反馈不存在")
    db.delete(row)
    db.commit()
    return {"message": "已删除该条试用反馈", **trial_payload(db, user)}
