"""学习路径规划：掌握度驱动 + 先修拓扑 + 每日时间预算 + 科目均衡。"""
from __future__ import annotations

import time
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import (
    REPLAN_CHANGE_LIMIT,
    REPLAN_MAX_KEEP,
    REPLAN_MIN_CHANGE,
    REPLAN_MIN_KEEP,
    TARGET_PASS,
)
from ..models import Plan, PlanDay, PlanItem, User
from .mastery import LearnerSnapshot, clamp

TYPE_NAME = {"new": "新学", "prac": "强化", "rev": "复盘"}

# 启发式搜索参数：先筛前 BEAM_SCAN 个可行任务，取宽度 BEAM_WIDTH，
# 再对每个候选做 LOOKAHEAD_SCAN 规模的两步前瞻，兼顾序列质量与求解耗时。
BEAM_SCAN = 8
BEAM_WIDTH = 4
LOOKAHEAD_SCAN = 16
LOOKAHEAD_DISCOUNT = 0.35
# 平滑约束：旧计划中已排入的知识点在重排时获得小幅加成，减少无谓改排
STABILITY_BONUS = 0.03


def _js_weekday(d: date) -> int:
    """与前端 JS getDay() 对齐：0=周日 ... 6=周六。"""
    return (d.weekday() + 1) % 7


def build_plan(
    snap: LearnerSnapshot,
    keep_days: int = 0,
    old_days: dict[date, list[dict]] | None = None,
) -> dict:
    profile = snap.profile
    daily_min = profile.daily_min
    rest_day = profile.rest_day
    target = profile.target_mastery
    subject_cap = profile.subject_cap
    horizon = profile.horizon or 60

    span = max(7, min(snap.days_left(), horizon))
    dates: list[date] = []
    for i in range(span):
        d = snap.today + timedelta(days=i)
        if i == 0 or _js_weekday(d) != rest_day:
            dates.append(d)

    learn_count = max(1, int(len(dates) * 0.88))  # 后 12% 留给真题冲刺
    days = [
        {"date": d, "items": [], "load": 0, "per": {}, "sprint": i >= learn_count}
        for i, d in enumerate(dates)
    ]

    # 练习会持续推进掌握度：用"投影掌握度"驱动多轮排程（新学 → 强化 → 复盘）
    proj = dict(snap.mastery)
    next_at: dict[str, int] = {}
    kept_ids: set[str] = set()
    old_ids = {
        it["kp_id"] for items in (old_days or {}).values() for it in items
    }
    evals = 0
    started = time.perf_counter()

    if keep_days > 0 and old_days:
        for i in range(min(keep_days, len(days))):
            old_items = old_days.get(days[i]["date"])
            if old_items is None:
                continue
            days[i]["items"] = [dict(it) for it in old_items]
            for it in days[i]["items"]:
                kp = snap.kp_map.get(it["kp_id"])
                if not kp:
                    continue
                days[i]["load"] += it["minutes"]
                subject_id = snap.subject_of[kp.id]
                days[i]["per"][subject_id] = days[i]["per"].get(subject_id, 0) + it["minutes"]
                gain = 0.42 if it["type"] == "new" else 0.26 if it["type"] == "prac" else 0.14
                proj[kp.id] = clamp(proj[kp.id] + gain * (1 - proj[kp.id]), 0, 0.97)
                kept_ids.add(kp.id)
            days[i]["sprint"] = False

    active = [d for d in days if not d["sprint"]]
    di = 0
    while di < len(active):
        day = active[di]
        guard = 0
        while day["load"] < daily_min * 0.96 and guard < 80:
            guard += 1
            eligible = []
            for kp in snap.kps_ordered:
                if proj[kp.id] >= target or kp.id in kept_ids:
                    continue
                if kp.id in next_at and next_at[kp.id] > di:
                    continue
                if not all(proj[p] >= TARGET_PASS for p in snap.pre.get(kp.id, [])):
                    continue
                eligible.append(kp)
            if not eligible:
                break
            scored = [
                (
                    snap.priority(kp.id, proj[kp.id])["s"]
                    + (STABILITY_BONUS if kp.id in old_ids and kp.id not in kept_ids else 0.0),
                    kp,
                )
                for kp in eligible
            ]
            scored.sort(key=lambda item: item[0], reverse=True)
            eligible = [kp for _, kp in scored]
            eligible_subjects = {snap.subject_of[kp.id] for kp in eligible}
            subjects_used = len([k for k, v in day["per"].items() if v > 0])
            cap_applies = subjects_used >= 2 or len(eligible_subjects) >= 2

            def fit_minutes(kp, load: int) -> int | None:
                nonlocal evals
                evals += 1
                minutes = snap.duration(kp.id, proj[kp.id])
                if load + minutes > daily_min:
                    return None
                subject_id = snap.subject_of[kp.id]
                used = day["per"].get(subject_id, 0)
                if cap_applies and used + minutes > daily_min * subject_cap / 100:
                    return None
                return minutes

            # 启发式搜索：对可行候选做两步前瞻择优，而不是只看当前得分
            candidates: list[tuple[float, object, int]] = []
            for score, kp in scored[:BEAM_SCAN]:
                minutes = fit_minutes(kp, day["load"])
                if minutes is None:
                    continue
                candidates.append((score, kp, minutes))
                if len(candidates) >= BEAM_WIDTH:
                    break

            pick: tuple | None = None
            best_value = -1.0
            for score, kp, minutes in candidates:
                lookahead = 0.0
                for nxt_score, nxt in scored[:LOOKAHEAD_SCAN]:
                    if nxt.id == kp.id:
                        continue
                    if fit_minutes(nxt, day["load"] + minutes) is not None:
                        lookahead = max(lookahead, nxt_score)
                value = score + LOOKAHEAD_DISCOUNT * lookahead
                if value > best_value:
                    best_value = value
                    pick = (kp, minutes)
            if pick is None:
                break

            kp, minutes = pick
            m0 = proj[kp.id]
            task_type = snap.task_type(kp.id, m0)
            score = snap.priority(kp.id, m0)["s"]
            day["items"].append({
                "kp_id": kp.id,
                "minutes": minutes,
                "type": task_type,
                "score": round(score, 3),
                "round": 1 if kp.id not in next_at else 2,
            })
            day["load"] += minutes
            subject_id = snap.subject_of[kp.id]
            day["per"][subject_id] = day["per"].get(subject_id, 0) + minutes
            gain = 0.42 if task_type == "new" else 0.26 if task_type == "prac" else 0.14
            proj[kp.id] = clamp(m0 + gain * (1 - m0), 0, 0.97)
            next_at[kp.id] = di + (4 if task_type == "new" else 3)
        di += 1

    last_idx = -1
    for i, d in enumerate(days):
        if d["items"]:
            last_idx = i
    # 本轮目标提前完成后，剩余天数自动转入真题 / 错题复盘阶段
    for i, d in enumerate(days):
        if i > last_idx:
            d["sprint"] = True

    covered = {it["kp_id"] for d in days for it in d["items"]}
    left = sum(1 for kp in snap.kps_ordered if proj[kp.id] < target)
    total_min = sum(d["load"] for d in days)
    new_ids = covered - kept_ids
    return {
        "at": snap.today,
        "days": days,
        "left": left,
        "covered": len(covered),
        "horizon": span,
        "sprint_days": sum(1 for d in days if d["sprint"]),
        "total_min": total_min,
        "total_items": sum(len(d["items"]) for d in days),
        "coverage_rate": len(covered) / max(1, len(snap.kps_ordered)),
        "utilization": total_min / max(1, len(days) * daily_min),
        "smoothed": len(new_ids & old_ids),
        "search": {
            "beamScan": BEAM_SCAN,
            "beamWidth": BEAM_WIDTH,
            "lookahead": LOOKAHEAD_SCAN,
            "discount": LOOKAHEAD_DISCOUNT,
            "evals": evals,
            "ms": round((time.perf_counter() - started) * 1000, 1),
        },
    }


def plan_items_by_date(plan: Plan | None) -> dict[date, list[dict]]:
    if not plan:
        return {}
    return {
        day.date: [
            {
                "kp_id": it.kp_id,
                "minutes": it.minutes,
                "type": it.task_type,
                "score": it.score,
                "round": it.round_no,
            }
            for it in day.items
        ]
        for day in plan.days
        if day.items
    }


def get_active_plan(db: Session, user: User) -> Plan | None:
    return db.scalar(
        select(Plan)
        .where(Plan.user_id == user.id, Plan.status == "active")
        .order_by(Plan.id.desc())
    )


def save_plan(db: Session, user: User, snap: LearnerSnapshot, data: dict) -> Plan:
    for old in db.scalars(
        select(Plan).where(Plan.user_id == user.id, Plan.status == "active")
    ).all():
        old.status = "archived"

    plan = Plan(
        user_id=user.id,
        status="active",
        created_at=data["at"],
        horizon=data["horizon"],
        target_mastery=snap.profile.target_mastery,
        left_count=data["left"],
        covered_count=data["covered"],
        total_items=data["total_items"],
        total_min=data["total_min"],
        sprint_days=data["sprint_days"],
    )
    db.add(plan)
    db.flush()
    for index, day_data in enumerate(data["days"]):
        day = PlanDay(
            plan_id=plan.id,
            date=day_data["date"],
            day_index=index,
            load_min=day_data["load"],
            sprint=day_data["sprint"],
        )
        db.add(day)
        db.flush()
        for sort, it in enumerate(day_data["items"]):
            db.add(PlanItem(
                plan_day_id=day.id,
                kp_id=it["kp_id"],
                minutes=it["minutes"],
                task_type=it["type"],
                score=it["score"],
                round_no=it["round"],
                sort=sort,
            ))
    db.commit()
    db.refresh(plan)
    return plan


def generate_plan(db: Session, user: User, snap: LearnerSnapshot) -> tuple[Plan, dict]:
    data = build_plan(snap)
    return save_plan(db, user, snap, data), data


def plan_to_dict(snap: LearnerSnapshot, plan: Plan | None) -> dict | None:
    if not plan:
        return None
    days = []
    for day in plan.days:
        items = []
        for it in day.items:
            kp = snap.kp_map.get(it.kp_id)
            if not kp:
                continue
            subject = snap.subject_map.get(snap.subject_of.get(kp.id, ""))
            items.append({
                "kpId": kp.id,
                "name": kp.name,
                "subjectId": subject.id if subject else "",
                "subjectName": subject.name if subject else "",
                "subjectColor": subject.color if subject else "#2b5ce6",
                "type": it.task_type,
                "typeName": TYPE_NAME.get(it.task_type, "任务"),
                "minutes": it.minutes,
                "mastery": snap.mastery_of(kp.id),
                "score": it.score,
                "round": it.round_no,
            })
        days.append({
            "date": day.date.isoformat(),
            "load": day.load_min,
            "sprint": day.sprint,
            "items": items,
        })
    minutes_by_subject: dict[str, int] = {}
    covered_by_subject: dict[str, set[str]] = {}
    for day in plan.days:
        for it in day.items:
            sid = snap.subject_of.get(it.kp_id)
            if not sid:
                continue
            minutes_by_subject[sid] = minutes_by_subject.get(sid, 0) + it.minutes
            covered_by_subject.setdefault(sid, set()).add(it.kp_id)
    planned_total = sum(minutes_by_subject.values()) or 1
    linkage = []
    for subject in snap.subjects:
        kps = snap.subject_kps(subject.id)
        planned = minutes_by_subject.get(subject.id, 0)
        linkage.append({
            "id": subject.id,
            "name": subject.name,
            "color": subject.color,
            "mastery": snap.avg_mastery(kps),
            "confidence": snap.avg_confidence(kps),
            "plannedMin": planned,
            "share": planned / planned_total,
            "covered": len(covered_by_subject.get(subject.id, set())),
            "total": len(kps),
        })
    return {
        "id": plan.id,
        "at": plan.created_at.isoformat(),
        "horizon": plan.horizon,
        "targetMastery": plan.target_mastery,
        "left": plan.left_count,
        "covered": plan.covered_count,
        "totalItems": plan.total_items,
        "totalMin": plan.total_min,
        "sprintDays": plan.sprint_days,
        "coverageRate": plan.covered_count / max(1, len(snap.kps_ordered)),
        "utilization": plan.total_min / max(
            1, len(plan.days) * snap.profile.daily_min
        ),
        "linkage": linkage,
        "days": days,
    }


def replan(
    db: Session,
    user: User,
    snap: LearnerSnapshot,
    plan: Plan | None,
    reason: str,
) -> dict:
    """按最新掌握度重排：保留 2–5 天 + 稳定性平滑 + 调整阈值控制计划反复。"""
    if not plan:
        data = build_plan(snap)
        new_plan = save_plan(db, user, snap, data)
        return {
            "plan": new_plan,
            "changed": 0,
            "keep": REPLAN_MIN_KEEP,
            "ratio": 0.0,
            "smoothed": data["smoothed"],
            "solveMs": data["search"]["ms"],
            "skipped": False,
        }

    threshold = snap.today + timedelta(days=REPLAN_MIN_KEEP)
    before: set[str] = set()
    for day in plan.days:
        if day.date >= threshold:
            before.update(it.kp_id for it in day.items)

    old_days = plan_items_by_date(plan)
    max_keep = min(REPLAN_MAX_KEEP, max(REPLAN_MIN_KEEP, len(plan.days) - 1))
    best: tuple[dict, int, int, float] | None = None
    for keep in range(REPLAN_MIN_KEEP, max_keep + 1):
        data = build_plan(snap, keep_days=keep, old_days=old_days)
        after: set[str] = {
            it["kp_id"] for d in data["days"]
            if d["date"] >= threshold for it in d["items"]
        }
        symmetric = len(before.symmetric_difference(after))
        union = max(1, len(before | after))
        ratio = symmetric / union
        candidate = (data, symmetric, keep, ratio)
        if best is None or symmetric < best[1]:
            best = candidate
        if ratio <= REPLAN_CHANGE_LIMIT:
            best = candidate
            break

    data, symmetric, keep, ratio = best or (
        build_plan(snap, keep_days=REPLAN_MIN_KEEP, old_days=old_days),
        0, REPLAN_MIN_KEEP, 0.0,
    )
    # 调整阈值：变化低于噪声水平时维持原计划，避免计划反复
    if ratio < REPLAN_MIN_CHANGE:
        return {
            "plan": plan,
            "changed": 0,
            "keep": keep,
            "ratio": round(ratio, 4),
            "smoothed": 0,
            "solveMs": data["search"]["ms"],
            "skipped": True,
        }
    new_plan = save_plan(db, user, snap, data)
    return {
        "plan": new_plan,
        "changed": (symmetric + 1) // 2,
        "keep": keep,
        "ratio": round(ratio, 4),
        "smoothed": data["smoothed"],
        "solveMs": data["search"]["ms"],
        "skipped": False,
    }
