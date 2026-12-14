"""知识图谱读取、知识点详情与即时练习。"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..config import WK
from ..database import get_db
from ..deps import get_current_user
from ..models import PracticeRecord, User
from ..schemas import PracticeIn
from ..services.context import snapshot_for
from ..services.mastery import LearnerSnapshot
from ..services.mistakes import auto_capture
from ..services.planner import get_active_plan
from ..services.stats import record_history

router = APIRouter(prefix="/api", tags=["graph"])


@router.get("/search")
def search_knowledge(
    q: str = "",
    limit: int = 12,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """知识点全局检索：名称 / 章节 / 科目均可命中，供命令面板快速定位。"""
    keyword = q.strip().lower()
    if not keyword:
        return {"q": q, "items": []}
    snap = snapshot_for(db, user)
    limit = max(1, min(30, limit))
    primary, secondary = [], []
    for kp in snap.kps_ordered:
        chapter = snap.chapter_map.get(kp.chapter_id)
        subject = snap.subject_map.get(chapter.subject_id) if chapter else None
        name = kp.name.lower()
        haystack = f"{kp.name} {chapter.name if chapter else ''} {subject.name if subject else ''}".lower()
        if keyword not in haystack:
            continue
        item = {
            "id": kp.id,
            "name": kp.name,
            "chapter": chapter.name if chapter else "",
            "subjectId": subject.id if subject else "",
            "subjectName": subject.name if subject else "",
            "color": subject.color if subject else "#2b5ce6",
            "mastery": snap.mastery_of(kp.id),
            "confidence": snap.confidence_of(kp.id),
            "difficulty": kp.difficulty,
            "frequency": kp.frequency,
            "types": snap.types_of(kp),
        }
        (primary if keyword in name else secondary).append(item)
    return {"q": q, "items": (primary + secondary)[:limit]}


@router.get("/graph")
def get_graph(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    snap = snapshot_for(db, user)
    subjects = []
    for subject in snap.subjects:
        chapters = []
        for chapter in snap.chapters:
            if chapter.subject_id != subject.id:
                continue
            kps = []
            for kp in snap.kps_ordered:
                if kp.chapter_id != chapter.id:
                    continue
                stat = snap.stats.get(kp.id)
                kps.append({
                    "id": kp.id,
                    "name": kp.name,
                    "difficulty": kp.difficulty,
                    "frequency": kp.frequency,
                    "types": snap.types_of(kp),
                    "mastery": snap.mastery_of(kp.id),
                    "practiced": stat.n if stat else 0,
                    "pre": snap.pre.get(kp.id, []),
                })
            chapters.append({
                "id": chapter.id,
                "name": chapter.name,
                "group": chapter.group_name,
                "kps": kps,
            })
        subjects.append({
            "id": subject.id,
            "name": subject.name,
            "short": subject.short,
            "color": subject.color,
            "soft": subject.soft,
            "mastery": snap.avg_mastery(snap.subject_kps(subject.id)),
            "groups": snap.subject_stats(subject)["groups"],
            "chapters": chapters,
        })

    edges = sum(len(v) for v in snap.pre.values())
    return {
        "subjects": subjects,
        "stats": {
            "subjects": len(snap.subjects),
            "chapters": len(snap.chapters),
            "nodes": len(snap.kps_ordered),
            "types": len(snap.type_names),
            "edges": edges,
        },
    }


@router.get("/knowledge-points/{kp_id}")
def knowledge_point_detail(
    kp_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snap = snapshot_for(db, user)
    kp = snap.kp_map.get(kp_id)
    if not kp:
        raise HTTPException(status_code=404, detail="知识点不存在")
    chapter = snap.chapter_map.get(kp.chapter_id)
    subject = snap.subject_map.get(chapter.subject_id) if chapter else None
    priority = snap.priority(kp_id)
    stat = snap.stats.get(kp_id)

    def brief(other_id: str) -> dict:
        other = snap.kp_map[other_id]
        return {
            "id": other.id,
            "name": other.name,
            "mastery": snap.mastery_of(other_id),
        }

    return {
        "kp": {
            "id": kp.id,
            "name": kp.name,
            "chapter": chapter.name if chapter else "",
            "subjectId": subject.id if subject else "",
            "subjectName": subject.name if subject else "",
            "subjectColor": subject.color if subject else "#2b5ce6",
            "difficulty": kp.difficulty,
            "frequency": kp.frequency,
            "types": snap.types_of(kp),
            "order": kp.order_index,
        },
        "mastery": snap.mastery_of(kp_id),
        "baseline": snap.baseline_of(kp_id),
        "kt": snap.kt_of(kp_id),
        "estimate": snap.estimate_info(kp_id),
        "priority": priority,
        "suggest": {
            "minutes": snap.duration(kp_id),
            "type": snap.task_type(kp_id),
        },
        "records": {
            "count": stat.n if stat else 0,
            "correct": stat.correct if stat else 0,
            "minutes": stat.minutes if stat else 0,
            "last": stat.last.isoformat() if stat and stat.last else None,
        },
        "pre": [brief(p) for p in snap.pre.get(kp_id, []) if p in snap.kp_map],
        "next": [
            brief(other.id) for other in snap.kps_ordered
            if kp_id in snap.pre.get(other.id, [])
        ],
    }


@router.post("/knowledge-points/{kp_id}/practice")
def practice_knowledge_point(
    kp_id: str,
    payload: PracticeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snap = snapshot_for(db, user)
    kp = snap.kp_map.get(kp_id)
    if not kp:
        raise HTTPException(status_code=404, detail="知识点不存在")
    minutes = payload.minutes or snap.duration(kp_id)
    db.add(PracticeRecord(
        user_id=user.id,
        kp_id=kp_id,
        quality=payload.quality,
        weight=WK * kp.difficulty,
        minutes=minutes,
        correct=payload.quality >= 0.6,
        source="graph",
        practiced_on=date.today(),
    ))
    captured = auto_capture(db, user, kp_id, payload.quality, "graph")
    db.commit()

    updated = LearnerSnapshot(db, user, user.profile)
    record_history(db, user, updated, get_active_plan(db, user))
    db.commit()
    return {
        "mastery": updated.mastery_of(kp_id),
        "minutes": minutes,
        "quality": payload.quality,
        "autoMistake": captured,
    }
