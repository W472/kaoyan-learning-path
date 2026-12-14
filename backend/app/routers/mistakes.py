"""错题本：列表、手动收录、复盘状态与删除。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import MistakeNote, User
from ..schemas import MistakeIn, MistakeUpdate
from ..services.context import snapshot_for
from ..services.mistakes import mistake_payload

router = APIRouter(prefix="/api", tags=["mistakes"])


def _get_note(db: Session, user: User, note_id: int) -> MistakeNote:
    note = db.get(MistakeNote, note_id)
    if not note or note.user_id != user.id:
        raise HTTPException(status_code=404, detail="错题记录不存在")
    return note


@router.get("/mistakes")
def list_mistakes(
    status: str = "all",
    subject: str = "",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snap = snapshot_for(db, user)
    return mistake_payload(db, user, snap, status=status, subject=subject)


@router.post("/mistakes")
def create_mistake(
    payload: MistakeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snap = snapshot_for(db, user)
    if payload.kp_id not in snap.kp_map:
        raise HTTPException(status_code=404, detail="知识点不存在")
    existing = db.scalar(
        select(MistakeNote).where(
            MistakeNote.user_id == user.id,
            MistakeNote.kp_id == payload.kp_id,
            MistakeNote.status == "open",
        )
    )
    if existing:
        # 已有待复习记录：补充笔记而不是重复收录
        if payload.note:
            existing.note = payload.note[:500]
        existing.reason = payload.reason or existing.reason
        message = "该知识点已在错题本中，已更新笔记"
    else:
        db.add(MistakeNote(
            user_id=user.id,
            kp_id=payload.kp_id,
            reason=payload.reason or "概念不清",
            note=payload.note,
            status="open",
            source=payload.source or "manual",
        ))
        message = "已加入错题本"
    db.commit()
    fresh = snapshot_for(db, user)
    data = mistake_payload(db, user, fresh)
    data["message"] = message
    return data


@router.patch("/mistakes/{note_id}")
def update_mistake(
    note_id: int,
    payload: MistakeUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = _get_note(db, user, note_id)
    changes = payload.model_dump(exclude_unset=True)
    if "reason" in changes and changes["reason"]:
        note.reason = changes["reason"]
    if "note" in changes and changes["note"] is not None:
        note.note = changes["note"][:500]
    if "status" in changes and changes["status"]:
        note.status = changes["status"]
    db.commit()
    fresh = snapshot_for(db, user)
    data = mistake_payload(db, user, fresh)
    data["message"] = "已标记掌握，建议在复盘中再做一次变式题" \
        if changes.get("status") == "mastered" else "已更新错题记录"
    return data


@router.delete("/mistakes/{note_id}")
def delete_mistake(
    note_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = _get_note(db, user, note_id)
    db.delete(note)
    db.commit()
    fresh = snapshot_for(db, user)
    data = mistake_payload(db, user, fresh)
    data["message"] = "已删除该错题记录"
    return data
