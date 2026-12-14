"""小组试用反馈与验收统计。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import TrialFeedback, User


def _avg(rows: list[TrialFeedback], attr: str) -> float:
    if not rows:
        return 0.0
    return round(sum(float(getattr(row, attr)) for row in rows) / len(rows), 4)


def _acceptance(rows: list[TrialFeedback]) -> float:
    """满意度 + 可用性 + 低负荷，归一化到 0–1。"""
    if not rows:
        return 0.0
    score = sum(
        row.satisfaction + row.usability + (6 - row.workload) for row in rows
    ) / (15 * len(rows))
    return round(score, 4)


def _summary(rows: list[TrialFeedback]) -> dict:
    return {
        "count": len(rows),
        "satisfaction": _avg(rows, "satisfaction"),
        "usability": _avg(rows, "usability"),
        "workload": _avg(rows, "workload"),
        "completion": _avg(rows, "completion"),
        "masteryGain": _avg(rows, "mastery_gain"),
        "acceptance": _acceptance(rows),
    }


def trial_payload(db: Session, user: User) -> dict:
    rows = list(db.scalars(
        select(TrialFeedback)
        .where(TrialFeedback.user_id == user.id)
        .order_by(TrialFeedback.created_at.desc(), TrialFeedback.id.desc())
    ).all())

    groups: dict[tuple[str, str], list[TrialFeedback]] = {}
    for row in rows:
        groups.setdefault((row.group_name, row.version), []).append(row)

    return {
        "items": [
            {
                "id": row.id,
                "participant": row.participant,
                "group": row.group_name,
                "version": row.version,
                "satisfaction": row.satisfaction,
                "usability": row.usability,
                "workload": row.workload,
                "completion": row.completion,
                "masteryGain": row.mastery_gain,
                "comment": row.comment,
                "createdAt": row.created_at.isoformat(timespec="minutes"),
            }
            for row in rows
        ],
        "summary": _summary(rows),
        "byGroup": [
            {
                "group": group,
                "version": version,
                **_summary(group_rows),
            }
            for (group, version), group_rows in sorted(groups.items())
        ],
    }
