"""路径生成、查询与重规划。"""
from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import ReplanLog, User
from ..services.context import snapshot_for
from ..services.mastery import LearnerSnapshot
from ..services.planner import (
    TYPE_NAME,
    generate_plan,
    get_active_plan,
    plan_to_dict,
    replan,
)
from ..services.stats import detect_issues, record_history, replan_payload

router = APIRouter(prefix="/api", tags=["plans"])


@router.get("/plans/current")
def current_plan(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    snap = snapshot_for(db, user)
    plan = get_active_plan(db, user)
    return {"plan": plan_to_dict(snap, plan)}


@router.post("/plans/generate")
def generate(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snap = snapshot_for(db, user)
    plan, data = generate_plan(db, user, snap)
    record_history(db, user, snap, plan)
    db.commit()
    fresh = snapshot_for(db, user)
    return {
        "plan": plan_to_dict(fresh, plan),
        "solveMs": data["search"]["ms"],
        "search": data["search"],
        "message": (
            f"已生成 {plan.total_items} 项任务，仍有 {plan.left_count} 个知识点未能排入"
            f"（求解 {data['search']['ms']} ms）"
            if plan.left_count
            else f"已生成 {len(plan.days)} 天计划，共 {plan.total_items} 项任务"
            f"（求解 {data['search']['ms']} ms）"
        ),
    }


@router.post("/plans/replan")
def do_replan(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    snap = snapshot_for(db, user)
    plan = get_active_plan(db, user)
    if not plan:
        new_plan, data = generate_plan(db, user, snap)
        record_history(db, user, snap, new_plan)
        db.commit()
        return {
            "plan": plan_to_dict(snapshot_for(db, user), new_plan),
            "changed": 0,
            "keep": 2,
            "changeRatio": 0.0,
            "smoothed": 0,
            "solveMs": data["search"]["ms"],
            "skipped": False,
            "reason": "首次生成学习路径",
            "message": "尚无计划，已根据当前画像生成",
        }

    issues = detect_issues(db, user, snap, plan)
    reason = "；".join(i["text"] for i in issues) if issues else "手动触发重规划"
    result = replan(db, user, snap, plan, reason)
    new_plan = result["plan"]
    db.add(ReplanLog(
        user_id=user.id,
        at=date.today(),
        reason=reason,
        keep_days=result["keep"],
        changed=result["changed"],
        total=new_plan.total_items if new_plan else 0,
    ))
    db.commit()

    record_history(db, user, snap, new_plan)
    db.commit()
    if result["skipped"]:
        message = (
            f"变化幅度 {round(result['ratio'] * 100)}% 低于调整阈值 5%，"
            f"维持原计划（保留近 {result['keep']} 天）"
        )
    else:
        message = (
            f"已重规划：保留近 {result['keep']} 天，调整 {result['changed']} 个条目"
            f"（幅度 {round(result['ratio'] * 100)}%，平滑保留 {result['smoothed']} 个已排节点，"
            f"用时 {result['solveMs']} ms）"
        )
    return {
        "plan": plan_to_dict(snapshot_for(db, user), new_plan),
        "changed": result["changed"],
        "keep": result["keep"],
        "changeRatio": result["ratio"],
        "smoothed": result["smoothed"],
        "solveMs": result["solveMs"],
        "skipped": result["skipped"],
        "reason": reason,
        "message": message,
    }


@router.get("/plans/export")
def export_plan(
    format: str = "ics",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """导出当前计划：ICS 可导入手机/日历，Markdown 便于打印与分享。"""
    snap = snapshot_for(db, user)
    plan = get_active_plan(db, user)
    if not plan:
        raise HTTPException(status_code=404, detail="尚未生成学习路径")
    if format == "md":
        return Response(
            content=_plan_markdown(snap, plan),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="kaoyan-plan.md"'},
        )
    return Response(
        content=_plan_ics(snap, plan),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="kaoyan-plan.ics"'},
    )


WEEKDAY = "一二三四五六日"


def _ics_escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _ics_fold(line: str) -> str:
    """RFC 5545 折行：UTF-8 超过 75 字节时分段。"""
    if len(line.encode("utf-8")) <= 75:
        return line
    chunks, buf = [], ""
    for ch in line:
        if len((buf + ch).encode("utf-8")) > 73:
            chunks.append(buf)
            buf = ch
        else:
            buf += ch
    chunks.append(buf)
    return "\r\n ".join(chunks)


def _task_line(snap: LearnerSnapshot, kp, item) -> str:
    chapter = snap.chapter_map.get(kp.chapter_id)
    subject = snap.subject_map.get(chapter.subject_id) if chapter else None
    return (
        f"{subject.name if subject else ''} · {kp.name}"
        f"（{TYPE_NAME.get(item.task_type, '任务')} {item.minutes}′，"
        f"掌握 {round(snap.mastery_of(kp.id) * 100)}%）"
    )


def _plan_ics(snap: LearnerSnapshot, plan) -> str:
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Kaoyan Learning Path//CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    for day in plan.days:
        if not day.items:
            continue
        for idx, item in enumerate(day.items):
            kp = snap.kp_map.get(item.kp_id)
            if not kp:
                continue
            summary = _task_line(snap, kp, item)
            chapter = snap.chapter_map.get(kp.chapter_id)
            subject = snap.subject_map.get(chapter.subject_id) if chapter else None
            desc = (
                f"任务：{TYPE_NAME.get(item.task_type, '任务')}；"
                f"建议 {item.minutes} 分钟；难度 {kp.difficulty:.2f}；"
                f"考频 {kp.frequency:.2f}；科目 {subject.name if subject else ''}"
            )
            lines += [
                "BEGIN:VEVENT",
                f"UID:kp-{item.kp_id}-{day.date.isoformat()}-{idx}@kaoyan-path",
                f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{day.date.strftime('%Y%m%d')}",
                f"SUMMARY:{_ics_escape(summary)}",
                f"DESCRIPTION:{_ics_escape(desc)}",
                "CATEGORIES:考研",
                "END:VEVENT",
            ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_ics_fold(line) for line in lines) + "\r\n"


def _plan_markdown(snap: LearnerSnapshot, plan) -> str:
    lines = [
        "# 考研学习路径",
        "",
        (
            f"> 生成于 {plan.created_at.isoformat()} · 窗口 {plan.horizon} 天 · "
            f"{plan.total_items} 项任务 · 覆盖 {plan.covered_count} 个知识点 · "
            f"总投入约 {round(plan.total_min / 60)} 小时"
        ),
        "",
    ]
    for day in plan.days:
        if not day.items:
            continue
        lines.append(
            f"## {day.date.isoformat()} 周{WEEKDAY[day.date.weekday()]}"
            f"（{len(day.items)} 项 · {day.load_min} 分钟）"
        )
        for item in day.items:
            kp = snap.kp_map.get(item.kp_id)
            if not kp:
                continue
            lines.append(f"- [ ] {_task_line(snap, kp, item)}")
        lines.append("")
    return "\n".join(lines)


@router.get("/replans")
def replans(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return {"replans": replan_payload(db, user)}
