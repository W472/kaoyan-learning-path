"""错题本：低质量作答自动收录、复盘状态与统计。

闭环：自评「不会」或即时练习低分 → 自动收录（去重）→ 错题本复盘
→ 标记掌握（或撤销打卡自动回滚）→ 掌握度与计划同步更新。
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import MistakeNote, User
from .mastery import LearnerSnapshot

AUTO_QUALITY = 0.5
REASONS = ("概念不清", "计算失误", "审题偏差", "记忆遗漏", "方法不熟")


def auto_capture(
    db: Session, user: User, kp_id: str, quality: float, source: str = "task"
) -> bool:
    """质量低于阈值时自动收录；已有待复习记录则不重复。"""
    if quality >= AUTO_QUALITY:
        return False
    exists = db.scalar(
        select(MistakeNote.id).where(
            MistakeNote.user_id == user.id,
            MistakeNote.kp_id == kp_id,
            MistakeNote.status == "open",
        )
    )
    if exists:
        return False
    db.add(MistakeNote(
        user_id=user.id,
        kp_id=kp_id,
        reason="方法不熟" if quality >= 0.3 else "概念不清",
        note="",
        status="open",
        source=source,
    ))
    return True


def drop_auto_capture(db: Session, user: User, kp_id: str) -> None:
    """撤销打卡时回滚自动收录（手动加入与被掌握过的不动）。"""
    row = db.scalar(
        select(MistakeNote).where(
            MistakeNote.user_id == user.id,
            MistakeNote.kp_id == kp_id,
            MistakeNote.status == "open",
            MistakeNote.source == "task",
        )
    )
    if row:
        db.delete(row)


def mistake_payload(
    db: Session, user: User, snap: LearnerSnapshot,
    status: str = "all", subject: str = "",
) -> dict:
    rows = list(db.scalars(
        select(MistakeNote)
        .where(MistakeNote.user_id == user.id)
        .order_by(MistakeNote.updated_at.desc(), MistakeNote.id.desc())
    ).all())
    week_start = snap.today - timedelta(days=6)
    items = []
    open_count = mastered = week_new = 0
    for m in rows:
        if m.status == "open":
            open_count += 1
        else:
            mastered += 1
        if m.created_at.date() >= week_start:
            week_new += 1
        kp = snap.kp_map.get(m.kp_id)
        if not kp:
            continue
        chapter = snap.chapter_map.get(kp.chapter_id)
        subject_obj = snap.subject_map.get(
            chapter.subject_id if chapter else "", None
        )
        if subject and (subject_obj.id if subject_obj else "") != subject:
            continue
        if status in ("open", "mastered") and m.status != status:
            continue
        items.append({
            "id": m.id,
            "kpId": m.kp_id,
            "name": kp.name,
            "subjectId": subject_obj.id if subject_obj else "",
            "subjectName": subject_obj.name if subject_obj else "",
            "color": subject_obj.color if subject_obj else "#2b5ce6",
            "chapter": chapter.name if chapter else "",
            "mastery": snap.mastery_of(m.kp_id),
            "confidence": snap.confidence_of(m.kp_id),
            "reason": m.reason,
            "note": m.note,
            "status": m.status,
            "source": m.source,
            "createdAt": m.created_at.date().isoformat(),
            "updatedAt": m.updated_at.date().isoformat(),
            "daysOpen": max(0, (snap.today - m.created_at.date()).days),
        })
    # 按科目汇总待复习数（供筛选 chips 展示）
    subject_open: dict[str, int] = {}
    for m in rows:
        if m.status != "open":
            continue
        kp = snap.kp_map.get(m.kp_id)
        chapter = snap.chapter_map.get(kp.chapter_id) if kp else None
        sid = chapter.subject_id if chapter else ""
        subject_open[sid] = subject_open.get(sid, 0) + 1
    return {
        "items": items,
        "summary": {
            "open": open_count,
            "mastered": mastered,
            "weekNew": week_new,
            "total": len(rows),
            "bySubject": subject_open,
            "reasons": list(REASONS),
        },
        "today": snap.today.isoformat(),
    }
