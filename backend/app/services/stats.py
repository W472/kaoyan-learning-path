"""统计与业务编排：完成率、打卡快照、预警、看板/画像/复盘数据。"""
from __future__ import annotations

import math
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import DailyHistory, Plan, ReplanLog, TaskCheck, User
from .mastery import LearnerSnapshot, clamp
from .planner import get_active_plan, plan_to_dict, TYPE_NAME


def pct(v: float) -> int:
    return int(round(v * 100))


def phase_of(snap: LearnerSnapshot) -> dict:
    left = snap.days_left()
    if left >= 180:
        return {"key": "基础期", "index": 0, "note": "以新学与概念理解为主，重在铺满知识面"}
    if left >= 90:
        return {"key": "强化期", "index": 1, "note": "以专项题组与错因归因为主，压缩薄弱模块"}
    return {"key": "冲刺期", "index": 2, "note": "以真题套卷、错题复盘与背诵默写为主"}


def profile_dict(profile) -> dict:
    return {
        "name": profile.name,
        "school": profile.school,
        "major": profile.major,
        "combo": profile.combo,
        "examDate": profile.exam_date.isoformat(),
        "dailyMin": profile.daily_min,
        "restDay": profile.rest_day,
        "targetMastery": profile.target_mastery,
        "horizon": profile.horizon,
        "subjectCap": profile.subject_cap,
        "weights": profile.weights or {},
        "baseline": profile.baseline or {},
    }


def completion_of(
    db: Session, user: User, plan: Plan | None, target_date: date
) -> float | None:
    if not plan:
        return None
    day = next((d for d in plan.days if d.date == target_date), None)
    if not day or not day.items:
        return None
    kp_ids = {it.kp_id for it in day.items}
    checked = set(db.scalars(
        select(TaskCheck.kp_id).where(
            TaskCheck.user_id == user.id, TaskCheck.check_date == target_date
        )
    ).all())
    return len(checked & kp_ids) / len(kp_ids)


def checks_of_day(db: Session, user: User, target_date: date) -> list[TaskCheck]:
    return list(db.scalars(
        select(TaskCheck).where(
            TaskCheck.user_id == user.id, TaskCheck.check_date == target_date
        )
    ).all())


def record_history(
    db: Session, user: User, snap: LearnerSnapshot, plan: Plan | None, day: date | None = None
) -> DailyHistory:
    target = day or snap.today
    completion = completion_of(db, user, plan, target)
    minutes = sum(c.minutes for c in checks_of_day(db, user, target))
    history = db.scalar(
        select(DailyHistory).where(
            DailyHistory.user_id == user.id, DailyHistory.history_date == target
        )
    )
    if not history:
        history = DailyHistory(user_id=user.id, history_date=target)
        db.add(history)
    history.avg_mastery = snap.avg_mastery()
    history.completion = max(0.0, completion or 0.0)
    history.minutes = minutes
    db.flush()
    return history


def streak(
    db: Session, user: User, snap: LearnerSnapshot, plan: Plan | None
) -> int:
    rows = db.execute(
        select(DailyHistory.history_date, DailyHistory.completion).where(
            DailyHistory.user_id == user.id
        )
    ).all()
    history = {d: c for d, c in rows}
    today_completion = completion_of(db, user, plan, snap.today)
    if today_completion is not None:
        history[snap.today] = max(history.get(snap.today, 0), today_completion)

    count = 0
    for i in range(200):
        d = snap.today - timedelta(days=i)
        value = history.get(d)
        if value is None:
            if i == 0:
                continue
            break
        if value >= 0.8:
            count += 1
        else:
            break
    return count


def detect_issues(
    db: Session, user: User, snap: LearnerSnapshot, plan: Plan | None
) -> list[dict]:
    issues: list[dict] = []
    c1 = completion_of(db, user, plan, snap.today - timedelta(days=1))
    c2 = completion_of(db, user, plan, snap.today - timedelta(days=2))
    if c1 is not None and c2 is not None and c1 < 0.6 and c2 < 0.6:
        issues.append({
            "key": "执行偏离",
            "text": f"连续两天任务完成率低于 60%（{pct(c1)}%、{pct(c2)}%）",
        })

    deviation = 0
    for kp in snap.kps_ordered:
        stat = snap.stats.get(kp.id)
        if not stat or stat.n < 2 or stat.last == snap.today:
            continue
        if snap.mastery_of(kp.id) >= 0.6 and stat.correct / stat.n < 0.4:
            deviation += 1
    if deviation >= 3:
        issues.append({
            "key": "测评偏离",
            "text": f"{deviation} 个知识点掌握度被高估（实测正确率 < 40%）",
        })

    if plan and plan.left_count > 0 and plan.horizon >= snap.days_left():
        issues.append({
            "key": "预算不足",
            "text": (
                f"剩余 {snap.days_left()} 天无法把全部知识点推到目标掌握度，"
                f"仍有 {plan.left_count} 个待强化"
            ),
        })

    today_completion = completion_of(db, user, plan, snap.today)
    if today_completion is not None and 0 < today_completion < 0.6:
        issues.append({
            "key": "任务未完成",
            "text": f"今日完成率 {pct(today_completion)}%，低于 60%，建议缩减后续负荷或重规划",
        })

    cold = sum(1 for kp in snap.kps_ordered if not snap.stats.get(kp.id))
    if snap.kps_ordered and cold / len(snap.kps_ordered) >= 0.6:
        issues.append({
            "key": "冷启动",
            "text": (
                f"{pct(cold / len(snap.kps_ordered))}% 知识点仅有先验估计，"
                "建议先完成初始测评或诊断练习，再用增量数据校正"
            ),
        })
    return issues


def today_payload(
    db: Session, user: User, snap: LearnerSnapshot, plan: Plan | None
) -> dict:
    day = next((d for d in plan.days if d.date == snap.today), None) if plan else None
    plan_items = [
        {
            "kpId": it.kp_id,
            "minutes": it.minutes,
            "type": it.task_type,
            "typeName": TYPE_NAME.get(it.task_type, "任务"),
        }
        for it in (day.items if day else [])
    ]
    checks = {c.kp_id: c for c in checks_of_day(db, user, snap.today)}
    items = []
    for it in plan_items:
        kp = snap.kp_map.get(it["kpId"])
        if not kp:
            continue
        subject = snap.subject_map.get(snap.subject_of.get(kp.id, ""))
        check = checks.get(kp.id)
        items.append({
            **it,
            "name": kp.name,
            "subjectId": subject.id if subject else "",
            "subjectName": subject.name if subject else "",
            "subjectColor": subject.color if subject else "#2b5ce6",
            "mastery": snap.mastery_of(kp.id),
            "difficulty": kp.difficulty,
            "frequency": kp.frequency,
            "types": snap.types_of(kp),
            "check": (
                {"quality": check.quality, "minutes": check.minutes} if check else None
            ),
        })
    done = sum(1 for it in items if it["check"])
    total_minutes = sum(it["minutes"] for it in items)
    done_minutes = sum(it["check"]["minutes"] for it in items if it["check"])
    issues = detect_issues(db, user, snap, plan)
    triggers = {issue["key"] for issue in issues}
    return {
        "date": snap.today.isoformat(),
        "items": items,
        "doneCount": done,
        "total": len(items),
        "completion": (done / len(items)) if items else 0.0,
        "planMinutes": total_minutes,
        "doneMinutes": done_minutes,
        "streak": streak(db, user, snap, plan),
        "alerts": issues,
        "triggers": {
            "execution": "执行偏离" in triggers,
            "deviation": "测评偏离" in triggers,
            "budget": "预算不足" in triggers,
            "incomplete": "任务未完成" in triggers,
            "cold": "冷启动" in triggers,
        },
    }


def recent_completion(
    db: Session, user: User, snap: LearnerSnapshot, plan: Plan | None, days: int = 7
) -> list[dict]:
    history_rows = db.scalars(
        select(DailyHistory).where(DailyHistory.user_id == user.id)
    ).all()
    history = {h.history_date: h.completion for h in history_rows}
    result = []
    for i in range(days - 1, -1, -1):
        d = snap.today - timedelta(days=i)
        completion = completion_of(db, user, plan, d)
        if completion is None and history.get(d) is not None:
            completion = history[d]
        result.append({"date": d.isoformat(), "value": completion})
    return result


def calendar_payload(
    db: Session, user: User, snap: LearnerSnapshot, weeks: int = 16
) -> dict:
    """近 N 周学习热力图：任务打卡分钟与历史快照合并，按周对齐（周一起始）。"""
    weekday = snap.today.weekday()
    start = snap.today - timedelta(days=weekday + (weeks - 1) * 7)
    check_rows = db.execute(
        select(
            TaskCheck.check_date,
            func.coalesce(func.sum(TaskCheck.minutes), 0),
        )
        .where(TaskCheck.user_id == user.id, TaskCheck.check_date >= start)
        .group_by(TaskCheck.check_date)
    ).all()
    minutes = {d: int(m or 0) for d, m in check_rows}
    hist_rows = db.execute(
        select(
            DailyHistory.history_date,
            DailyHistory.minutes,
            DailyHistory.completion,
        ).where(
            DailyHistory.user_id == user.id,
            DailyHistory.history_date >= start,
        )
    ).all()
    completion: dict[date, float] = {}
    for d, m, c in hist_rows:
        minutes[d] = max(minutes.get(d, 0), int(m or 0))
        completion[d] = float(c or 0)

    cells = []
    for i in range((snap.today - start).days + 1):
        d = start + timedelta(days=i)
        m = minutes.get(d, 0)
        level = 0 if m <= 0 else 1 if m < 90 else 2 if m < 180 else 3 if m < 300 else 4
        cells.append({
            "date": d.isoformat(),
            "minutes": m,
            "level": level,
            "completion": completion.get(d),
        })
    return {
        "weeks": weeks,
        "start": start.isoformat(),
        "cells": cells,
        "activeDays": sum(1 for c in cells if c["minutes"] > 0),
        "totalMinutes": sum(c["minutes"] for c in cells),
        "maxMinutes": max((c["minutes"] for c in cells), default=0),
    }


def dashboard_payload(
    db: Session, user: User, snap: LearnerSnapshot, plan: Plan | None
) -> dict:
    day = next((d for d in plan.days if d.date == snap.today), None) if plan else None
    checks = {c.kp_id for c in checks_of_day(db, user, snap.today)}
    today_items = []
    for it in (day.items if day else []):
        kp = snap.kp_map.get(it.kp_id)
        if not kp:
            continue
        subject = snap.subject_map.get(snap.subject_of.get(kp.id, ""))
        today_items.append({
            "kpId": kp.id,
            "name": kp.name,
            "subjectName": subject.name if subject else "",
            "type": it.task_type,
            "typeName": TYPE_NAME.get(it.task_type, "任务"),
            "minutes": it.minutes,
            "done": kp.id in checks,
        })
    done = sum(1 for it in today_items if it["done"])
    subjects = [snap.subject_stats(s) for s in snap.subjects]

    plan_summary = None
    if plan:
        plan_summary = {
            "at": plan.created_at.isoformat(),
            "horizon": plan.horizon,
            "left": plan.left_count,
            "covered": plan.covered_count,
            "totalItems": plan.total_items,
            "totalMin": plan.total_min,
            "sprintDays": plan.sprint_days,
            "days": len(plan.days),
        }

    edges = sum(len(v) for v in snap.pre.values())
    return {
        "today": snap.today.isoformat(),
        "examLeft": snap.days_left(),
        "phase": phase_of(snap),
        "profile": profile_dict(snap.profile),
        "kpi": {
            "done": done,
            "total": len(today_items),
            "completion": (done / len(today_items)) if today_items else 0.0,
            "avgMastery": snap.avg_mastery(),
            "practiced": sum(1 for stat in snap.stats.values() if stat.n > 0),
            "totalPractices": snap.total_practices(),
            "targetMastery": snap.profile.target_mastery,
            "streak": streak(db, user, snap, plan),
        },
        "todayItems": today_items,
        "subjects": subjects,
        "alerts": detect_issues(db, user, snap, plan),
        "recent7": recent_completion(db, user, snap, plan),
        "calendar": calendar_payload(db, user, snap),
        "planSummary": plan_summary,
        "graphStats": {
            "subjects": len(snap.subjects),
            "chapters": len(snap.chapters),
            "nodes": len(snap.kps_ordered),
            "types": len(snap.type_names),
            "edges": edges,
        },
    }


def profile_payload(
    db: Session, user: User, snap: LearnerSnapshot
) -> dict:
    histories = list(db.scalars(
        select(DailyHistory)
        .where(DailyHistory.user_id == user.id)
        .order_by(DailyHistory.history_date)
    ).all())
    avg_completion = (
        sum(h.completion for h in histories) / len(histories) if histories else 0
    )
    plan = get_active_plan(db, user)
    current_streak = streak(db, user, snap, plan)

    # 行为属性：完成率水平 + 执行稳定性 + 连续性共同构成执行分
    history_map = {h.history_date: h.completion for h in histories}
    recent14 = []
    for i in range(13, -1, -1):
        d = snap.today - timedelta(days=i)
        recent14.append({
            "date": d.isoformat(),
            "value": history_map.get(d),
        })
    recent_values = [item["value"] for item in recent14 if item["value"] is not None]
    mean_recent = (
        sum(recent_values) / len(recent_values) if recent_values else 0.0
    )
    std_recent = (
        math.sqrt(sum((v - mean_recent) ** 2 for v in recent_values) / len(recent_values))
        if recent_values else 0.0
    )
    consistency = max(0.0, min(1.0, 1 - std_recent / 0.5))
    behavior_score = clamp(
        0.60 * avg_completion + 0.25 * min(1.0, current_streak / 7) + 0.15 * consistency,
        0.0, 1.0,
    )

    avg_mastery = snap.avg_mastery()
    target = snap.profile.target_mastery
    ability_score = clamp(avg_mastery / max(0.01, target), 0.0, 1.0)
    phase = phase_of(snap)
    behavior = {
        "streak": current_streak,
        "avgCompletion": avg_completion,
        "totalMinutes": snap.total_minutes(),
        "totalPractices": snap.total_practices(),
        "activeDays": sum(1 for h in histories if h.minutes > 0),
        "consistency": consistency,
        "score": behavior_score,
        "recent14": recent14,
    }
    return {
        "profile": profile_dict(snap.profile),
        "subjects": [snap.subject_stats(s) for s in snap.subjects],
        "behavior": behavior,
        "dimensions": {
            "basic": {
                "examLeft": snap.days_left(),
                "dailyMin": snap.profile.daily_min,
                "weeklyMinutes": snap.profile.daily_min * 6,
                "phase": phase["key"],
            },
            "ability": {
                "score": ability_score,
                "mastery": avg_mastery,
                "target": target,
                "confidence": snap.avg_confidence(),
                "practiced": sum(1 for stat in snap.stats.values() if stat.n > 0),
                "total": len(snap.kps_ordered),
            },
            "behavior": {
                "score": behavior_score,
                "completion": avg_completion,
                "consistency": consistency,
                "streak": current_streak,
            },
        },
        "tags": snap.tags(),
        "phase": phase,
        "today": snap.today.isoformat(),
        "examLeft": snap.days_left(),
        "overall": {
            "avgMastery": avg_mastery,
            "targetMastery": target,
            "chainProgress": ability_score,
            "abilityScore": ability_score,
            "behaviorScore": behavior_score,
        },
    }


def replan_payload(db: Session, user: User) -> list[dict]:
    rows = db.scalars(
        select(ReplanLog)
        .where(ReplanLog.user_id == user.id)
        .order_by(ReplanLog.at.desc(), ReplanLog.id.desc())
        .limit(20)
    ).all()
    return [
        {
            "at": r.at.isoformat(),
            "reason": r.reason,
            "keep": r.keep_days,
            "changed": r.changed,
            "total": r.total,
        }
        for r in rows
    ]


def review_payload(
    db: Session, user: User, snap: LearnerSnapshot
) -> dict:
    histories = list(db.scalars(
        select(DailyHistory)
        .where(DailyHistory.user_id == user.id)
        .order_by(DailyHistory.history_date)
    ).all())
    avg_completion = (
        sum(h.completion for h in histories) / len(histories) if histories else 0
    )
    replans = replan_payload(db, user)
    return {
        "history": [
            {
                "date": h.history_date.isoformat(),
                "avg": h.avg_mastery,
                "completion": h.completion,
                "minutes": h.minutes,
            }
            for h in histories[-60:]
        ],
        "subjects": [
            {"id": s.id, "name": s.name, "color": s.color,
             "mastery": snap.avg_mastery(snap.subject_kps(s.id))}
            for s in snap.subjects
        ],
        "avgCompletion": avg_completion,
        "replanCount": len(replans),
        "replans": replans,
        "nodeTotal": len(snap.kps_ordered),
        "today": snap.today.isoformat(),
    }
