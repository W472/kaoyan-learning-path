"""今日任务：打卡、撤销、提交与预警。"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import WK
from ..database import get_db
from ..deps import get_current_user
from ..models import PracticeRecord, TaskCheck, User
from ..schemas import CheckIn
from ..services.context import snapshot_for
from ..services.mistakes import auto_capture, drop_auto_capture
from ..services.planner import get_active_plan
from ..services.stats import (
    detect_issues,
    record_history,
    today_payload,
)

router = APIRouter(prefix="/api", tags=["tasks"])


def _plan_day_items(db: Session, user: User, plan) -> dict:
    if not plan:
        return {}
    day = next((d for d in plan.days if d.date == date.today()), None)
    return {it.kp_id: it for it in day.items} if day else {}


@router.get("/tasks/today")
def today_tasks(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    snap = snapshot_for(db, user)
    return today_payload(db, user, snap, get_active_plan(db, user))


@router.post("/tasks/{kp_id}/check")
def check_task(
    kp_id: str,
    payload: CheckIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snap = snapshot_for(db, user)
    plan = get_active_plan(db, user)
    items = _plan_day_items(db, user, plan)
    if kp_id not in items:
        raise HTTPException(status_code=400, detail="该知识点不在今日计划中")
    if kp_id not in snap.kp_map:
        raise HTTPException(status_code=404, detail="知识点不存在")

    exists = db.scalar(
        select(TaskCheck).where(
            TaskCheck.user_id == user.id,
            TaskCheck.check_date == date.today(),
            TaskCheck.kp_id == kp_id,
        )
    )
    if exists:
        fresh = snapshot_for(db, user)
        result = today_payload(db, user, fresh, plan)
        result["mastery"] = fresh.mastery_of(kp_id)
        result["autoMistake"] = False
        return result

    kp = snap.kp_map[kp_id]
    minutes = payload.minutes or items[kp_id].minutes
    record = PracticeRecord(
        user_id=user.id,
        kp_id=kp_id,
        quality=payload.quality,
        weight=WK * kp.difficulty,
        minutes=minutes,
        correct=payload.quality >= 0.6,
        source="task",
        practiced_on=date.today(),
    )
    db.add(record)
    db.flush()
    db.add(TaskCheck(
        user_id=user.id,
        check_date=date.today(),
        kp_id=kp_id,
        quality=payload.quality,
        minutes=minutes,
        record_id=record.id,
    ))
    captured = auto_capture(db, user, kp_id, payload.quality, "task")
    db.commit()

    fresh = snapshot_for(db, user)
    record_history(db, user, fresh, plan)
    db.commit()
    result = today_payload(db, user, fresh, plan)
    result["mastery"] = fresh.mastery_of(kp_id)
    result["autoMistake"] = captured
    return result


@router.delete("/tasks/{kp_id}/check")
def uncheck_task(
    kp_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check = db.scalar(
        select(TaskCheck).where(
            TaskCheck.user_id == user.id,
            TaskCheck.check_date == date.today(),
            TaskCheck.kp_id == kp_id,
        )
    )
    if not check:
        raise HTTPException(status_code=404, detail="该任务尚未打卡")
    if check.record_id:
        record = db.get(PracticeRecord, check.record_id)
        if record:
            db.delete(record)
    drop_auto_capture(db, user, kp_id)
    db.delete(check)
    db.commit()

    fresh = snapshot_for(db, user)
    plan = get_active_plan(db, user)
    record_history(db, user, fresh, plan)
    db.commit()
    result = today_payload(db, user, fresh, plan)
    result["mastery"] = fresh.mastery_of(kp_id)
    return result


@router.post("/tasks/submit")
def submit_day(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    snap = snapshot_for(db, user)
    plan = get_active_plan(db, user)
    record_history(db, user, snap, plan)
    db.commit()
    payload = today_payload(db, user, snap, plan)
    completion = payload["completion"]
    if payload["total"] == 0:
        message = "今天没有排任务，先去生成学习路径"
    elif completion >= 0.8:
        message = f"打卡完成，今日完成率 {round(completion * 100)}%，连续 {payload['streak']} 天"
    else:
        message = (
            f"已记录，完成率 {round(completion * 100)}%（低于 80% 不计入连续打卡）"
        )
    return {
        "date": payload["date"],
        "completion": completion,
        "streak": payload["streak"],
        "alerts": payload["alerts"],
        "message": message,
    }


@router.get("/alerts")
def alerts(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    snap = snapshot_for(db, user)
    return {"alerts": detect_issues(db, user, snap, get_active_plan(db, user))}
