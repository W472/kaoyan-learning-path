"""数据管理：演示数据、导出与清空。"""
from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import WK
from ..database import get_db
from ..deps import get_current_user
from ..models import (
    DailyHistory,
    MistakeNote,
    Plan,
    PracticeRecord,
    ReplanLog,
    TaskCheck,
    TrialFeedback,
    User,
)
from ..seed_data import make_profile
from ..services.context import snapshot_for
from ..services.mastery import LearnerSnapshot, clamp
from ..services.mistakes import mistake_payload
from ..services.planner import generate_plan, get_active_plan, plan_to_dict
from ..services.simulation import Lcg
from ..services.stats import profile_dict, replan_payload
from ..services.trials import trial_payload

router = APIRouter(prefix="/api", tags=["data"])


def _clear_learning_data(db: Session, user: User) -> None:
    for plan in db.scalars(select(Plan).where(Plan.user_id == user.id)).all():
        db.delete(plan)
    db.query(TaskCheck).filter(TaskCheck.user_id == user.id).delete()
    db.query(PracticeRecord).filter(PracticeRecord.user_id == user.id).delete()
    db.query(DailyHistory).filter(DailyHistory.user_id == user.id).delete()
    db.query(ReplanLog).filter(ReplanLog.user_id == user.id).delete()
    db.query(MistakeNote).filter(MistakeNote.user_id == user.id).delete()
    db.flush()


@router.post("/demo/seed")
def seed_demo(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _clear_learning_data(db, user)
    db.commit()

    snap = snapshot_for(db, user)
    rng = Lcg(7)
    today = date.today()
    weak: list[str] = []
    for kp in snap.kps_ordered:
        if rng.next() > 0.38:
            continue
        times = 2 + int(rng.next() * 5)
        prior = snap.prior_map.get(snap.subject_of[kp.id], 0.45)
        p_ok = clamp(prior - kp.difficulty + 0.55, 0.08, 0.9)
        qualities = [1.0 if rng.next() < p_ok else 0.15 for _ in range(times)]
        last_ago = int(rng.next() * 16)
        if 0.15 in qualities:
            weak.append(kp.id)
        for quality in qualities:
            db.add(PracticeRecord(
                user_id=user.id,
                kp_id=kp.id,
                quality=quality,
                weight=WK * kp.difficulty,
                minutes=25,
                correct=quality >= 0.6,
                source="demo",
                practiced_on=today - timedelta(days=last_ago),
            ))
    # 演示错题本：挑选部分薄弱知识点自动收录
    for kp_id in list(dict.fromkeys(weak))[:6]:
        db.add(MistakeNote(
            user_id=user.id,
            kp_id=kp_id,
            reason="概念不清",
            note="",
            status="open",
            source="task",
        ))
    db.commit()

    seeded = LearnerSnapshot(db, user, user.profile)
    for i in range(18):
        d = today - timedelta(days=17 - i)
        avg = max(0.18, seeded.avg_mastery() - (17 - i) * 0.011 - rng.next() * 0.004)
        db.add(DailyHistory(
            user_id=user.id,
            history_date=d,
            avg_mastery=avg,
            completion=0.6 + rng.next() * 0.38,
            minutes=230 + int(rng.next() * 170),
        ))
    db.add(ReplanLog(
        user_id=user.id,
        at=today - timedelta(days=6),
        reason="测评偏离：3 个知识点掌握度被高估（实测正确率 < 40%）",
        keep_days=2,
        changed=11,
        total=186,
    ))
    db.commit()

    fresh = snapshot_for(db, user)
    plan, _ = generate_plan(db, user, fresh)
    return {
        "ok": True,
        "message": "已载入演示数据，可直接演示答辩",
        "plan": plan_to_dict(snapshot_for(db, user), plan),
        "stats": {
            "practiced": sum(1 for s in fresh.stats.values() if s.n > 0),
            "records": fresh.total_practices(),
            "avgMastery": fresh.avg_mastery(),
        },
    }


@router.get("/export")
def export_data(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    snap = snapshot_for(db, user)
    records = {}
    for kp_id, stat in snap.stats.items():
        records[kp_id] = {
            "n": stat.n, "s": round(stat.s, 4), "sd": round(stat.sd, 4),
            "c": stat.correct, "m": stat.minutes,
            "last": stat.last.isoformat() if stat.last else None,
        }
    checks: dict[str, dict] = {}
    for check in db.scalars(
        select(TaskCheck).where(TaskCheck.user_id == user.id)
    ).all():
        day = checks.setdefault(check.check_date.isoformat(), {})
        day[check.kp_id] = {"x": check.quality, "min": check.minutes}
    history = [
        {
            "date": h.history_date.isoformat(),
            "avg": round(h.avg_mastery, 4),
            "completion": round(h.completion, 4),
            "minutes": h.minutes,
        }
        for h in db.scalars(
            select(DailyHistory)
            .where(DailyHistory.user_id == user.id)
            .order_by(DailyHistory.history_date)
        ).all()
    ]
    plan = get_active_plan(db, user)
    return {
        "exportedAt": date.today().isoformat(),
        "app": "kaoyan-path",
        "version": 2,
        "profile": profile_dict(snap.profile),
        "records": records,
        "checks": checks,
        "history": history,
        "replan": replan_payload(db, user),
        "trials": trial_payload(db, user),
        "mistakes": mistake_payload(db, user, snap)["items"],
        "plan": plan_to_dict(snap, plan),
    }


@router.delete("/data")
def reset_data(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _clear_learning_data(db, user)
    db.query(TrialFeedback).filter(TrialFeedback.user_id == user.id).delete()
    default = make_profile()
    profile = user.profile
    for field in (
        "name", "school", "major", "combo", "exam_date", "daily_min",
        "rest_day", "target_mastery", "horizon", "subject_cap",
        "weights", "baseline",
    ):
        setattr(profile, field, getattr(default, field))
    user.display_name = default.name
    db.commit()
    return {"ok": True, "message": "已清空画像、记录、计划与试用反馈"}
