"""学习画像、看板与画像参数更新。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas import ProfileUpdate
from ..services.context import snapshot_for
from ..services.mastery import clamp
from ..services.planner import get_active_plan
from ..services.stats import dashboard_payload, profile_payload

router = APIRouter(prefix="/api", tags=["profile"])

_PROFILE_FIELDS = (
    "name", "school", "major", "combo", "exam_date", "daily_min",
    "rest_day", "target_mastery", "horizon", "subject_cap",
)


@router.get("/profile")
def get_profile(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    snap = snapshot_for(db, user)
    return profile_payload(db, user, snap)


@router.put("/profile")
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = user.profile
    changes = payload.model_dump(exclude_unset=True)

    for field in _PROFILE_FIELDS:
        if field in changes and changes[field] is not None:
            setattr(profile, field, changes[field])

    if changes.get("weights") is not None:
        weights = dict(profile.weights or {})
        weights.update({
            key: clamp(float(value), 0.0, 1.0)
            for key, value in changes["weights"].items()
            if key in {"gap", "freq", "fit", "pre"}
        })
        profile.weights = weights

    if changes.get("baseline") is not None:
        baseline = dict(profile.baseline or {})
        baseline.update({
            key: clamp(float(value), 0.0, 100.0)
            for key, value in changes["baseline"].items()
        })
        profile.baseline = baseline

    db.commit()
    snap = snapshot_for(db, user)
    return profile_payload(db, user, snap)


@router.get("/dashboard")
def dashboard(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    snap = snapshot_for(db, user)
    plan = get_active_plan(db, user)
    return dashboard_payload(db, user, snap, plan)
