"""复盘数据与策略对照实验。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import User
from ..services.context import snapshot_for
from ..services.simulation import simulate
from ..services.stats import review_payload
from ..services.trials import trial_payload

router = APIRouter(prefix="/api", tags=["review"])


@router.get("/review")
def review(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    snap = snapshot_for(db, user)
    result = review_payload(db, user, snap)
    result["trials"] = trial_payload(db, user)
    return result


@router.post("/experiments/simulate")
def run_simulation(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    snap = snapshot_for(db, user)
    result = simulate(snap)
    result["dailyMin"] = snap.profile.daily_min
    result["targetMastery"] = snap.profile.target_mastery
    return {"sim": result}
