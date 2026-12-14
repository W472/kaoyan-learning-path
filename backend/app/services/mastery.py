"""掌握度估计与画像快照。

两层估计：
1. 难度加权基线（静态聚合）：
    M0 = (κ·p + Σ w·x) / (κ + Σ w) × exp(-τ·Δt)
   其中 p 为学科先验，w = 1.5 × 难度，x 为单次作答质量，τ 为遗忘衰减系数。
2. 知识追踪（时序）：按作答时间顺序做 BKT 式追踪，滑移/猜测/学习率随难度变化，
   事件间按遗忘曲线衰减，最终与静态基线按事件量加权融合：
    M = (1-w)·M0 + w·M_kt，w = clamp(0.30 + 0.05n, 0.30, 0.66)
练习记录按事件存储，聚合后即可增量更新，撤销打卡天然可回滚。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..config import DECAY, KAPPA, MASTERED, TARGET_PASS, WK
from ..models import (
    Chapter,
    KnowledgePoint,
    KpQuestionType,
    Prerequisite,
    PracticeRecord,
    Profile,
    QuestionType,
    Subject,
    User,
)
from ..seed_data import TYPE_NAME

DEFAULT_WEIGHTS = {"gap": 0.40, "freq": 0.28, "fit": 0.20, "pre": 0.12}

# 冷启动探索：证据不足且考频高的知识点获得固定小幅加成，用于主动采集诊断数据
EXPLORE_WEIGHT = 0.10
COLD_CONF_DENOM = 4.0


def clamp(v: float, low: float, high: float) -> float:
    return max(low, min(high, v))


@dataclass
class KpStat:
    n: int = 0
    s: float = 0.0    # Σw：难度权重和
    sd: float = 0.0   # Σw·x：难度加权质量分和
    correct: int = 0
    minutes: int = 0
    last: date | None = None


class LearnerSnapshot:
    """一次请求内的全量学习状态视图（只读）。"""

    def __init__(self, db: Session, user: User, profile: Profile):
        self.db = db
        self.user = user
        self.profile = profile
        self.today = date.today()

        self.subjects: list[Subject] = list(
            db.scalars(select(Subject).order_by(Subject.sort)).all()
        )
        self.subject_map = {s.id: s for s in self.subjects}
        self.chapters: list[Chapter] = list(
            db.scalars(select(Chapter).order_by(Chapter.sort)).all()
        )
        self.chapter_map = {c.id: c for c in self.chapters}
        self.kps_ordered: list[KnowledgePoint] = list(
            db.scalars(select(KnowledgePoint).order_by(KnowledgePoint.order_index)).all()
        )
        self.kp_map = {k.id: k for k in self.kps_ordered}
        self.kps_by_chapter: dict[str, list[KnowledgePoint]] = {}
        for kp in self.kps_ordered:
            self.kps_by_chapter.setdefault(kp.chapter_id, []).append(kp)
        self.subject_of: dict[str, str] = {
            k.id: self.chapter_map[k.chapter_id].subject_id
            for k in self.kps_ordered
            if k.chapter_id in self.chapter_map
        }

        self.pre: dict[str, list[str]] = {k.id: [] for k in self.kps_ordered}
        for kp_id, pre_id in db.execute(
            select(Prerequisite.kp_id, Prerequisite.pre_id).order_by(Prerequisite.id)
        ).all():
            if kp_id in self.pre and pre_id in self.kp_map:
                self.pre[kp_id].append(pre_id)

        # 四级图谱：题型作为独立节点，通过关联表挂到知识点上
        type_rows = list(db.scalars(select(QuestionType)).all())
        self.type_names: dict[str, str] = {
            row.code: row.name for row in type_rows
        } or dict(TYPE_NAME)
        self.type_order: dict[str, int] = {
            row.code: row.sort for row in type_rows
        } or {code: i for i, code in enumerate(TYPE_NAME)}
        self.kp_type_codes: dict[str, list[str]] = {}
        for kp_id, code in db.execute(
            select(KpQuestionType.kp_id, KpQuestionType.type_code).order_by(KpQuestionType.id)
        ).all():
            self.kp_type_codes.setdefault(kp_id, []).append(code)

        self.stats = self._load_stats()
        self.events = self._load_events()
        base_map = profile.baseline or {}
        self.prior_map = {
            s.id: clamp((base_map.get(s.id, s.base) or s.base) / 100, 0.05, 0.95)
            for s in self.subjects
        }
        # 难度加权基线 → BKT 时序校正 → 融合掌握度
        self.baseline: dict[str, float] = {
            k.id: self._baseline_mastery(k) for k in self.kps_ordered
        }
        self.kt: dict[str, float] = {
            k.id: self._trace_kt(k, self.events[k.id])
            for k in self.kps_ordered if self.events.get(k.id)
        }
        self.mastery: dict[str, float] = {
            k.id: self._blend(k.id) for k in self.kps_ordered
        }
        weights = dict(DEFAULT_WEIGHTS)
        weights.update(profile.weights or {})
        self.weights = weights

    # ---------- 基础数据 ----------
    def _load_stats(self) -> dict[str, KpStat]:
        rows = self.db.execute(
            select(
                PracticeRecord.kp_id,
                func.count(PracticeRecord.id),
                func.coalesce(func.sum(PracticeRecord.weight), 0.0),
                func.coalesce(func.sum(PracticeRecord.weight * PracticeRecord.quality), 0.0),
                func.coalesce(
                    func.sum(case((PracticeRecord.quality >= 0.6, 1), else_=0)), 0
                ),
                func.coalesce(func.sum(PracticeRecord.minutes), 0),
                func.max(PracticeRecord.practiced_on),
            )
            .where(PracticeRecord.user_id == self.user.id)
            .group_by(PracticeRecord.kp_id)
        ).all()
        result: dict[str, KpStat] = {}
        for kp_id, n, s, weighted, correct, minutes, last in rows:
            result[kp_id] = KpStat(
                n=int(n), s=float(s), sd=float(weighted), correct=int(correct),
                minutes=int(minutes), last=last,
            )
        return result

    def _compute_mastery(self, kp: KnowledgePoint) -> float:
        """兼容旧的静态基线口径（保留供对照）。"""
        return self._baseline_mastery(kp)

    def _baseline_mastery(self, kp: KnowledgePoint) -> float:
        prior = self.prior_map.get(self.subject_of[kp.id], 0.45)
        stat = self.stats.get(kp.id)
        if not stat or stat.n == 0:
            return prior
        denominator = KAPPA + stat.s
        if denominator <= 0:
            return prior
        m_hat = (KAPPA * prior + stat.sd) / denominator
        gap = max(0, (self.today - stat.last).days) if stat.last else 0
        return clamp(m_hat * math.exp(-DECAY * gap), 0.02, 0.98)

    def _load_events(self) -> dict[str, list[tuple[date, float, bool]]]:
        """按时间顺序加载作答事件，供知识追踪模型使用。"""
        rows = self.db.execute(
            select(
                PracticeRecord.kp_id,
                PracticeRecord.practiced_on,
                PracticeRecord.quality,
                PracticeRecord.correct,
            )
            .where(PracticeRecord.user_id == self.user.id)
            .order_by(PracticeRecord.practiced_on, PracticeRecord.id)
        ).all()
        events: dict[str, list[tuple[date, float, bool]]] = {}
        for kp_id, day, quality, correct in rows:
            events.setdefault(kp_id, []).append((day, float(quality), bool(correct)))
        return events

    def _trace_kt(self, kp: KnowledgePoint, events: list[tuple[date, float, bool]]) -> float:
        """BKT 式知识追踪：先验 → 逐次作答贝叶斯更新 → 学习转移 → 遗忘。"""
        p = self.prior_map.get(self.subject_of[kp.id], 0.45)
        slip = clamp(0.06 + 0.10 * kp.difficulty, 0.04, 0.30)
        guess = 0.20
        learn = clamp(0.30 - 0.12 * kp.difficulty, 0.10, 0.30)
        prev: date | None = None
        for day, quality, correct in events:
            if prev is not None:
                gap = max(0, (day - prev).days)
                if gap:
                    p = p * math.exp(-DECAY * gap)
            if correct:
                num = p * (1 - slip)
                den = num + (1 - p) * guess
            else:
                num = p * slip
                den = num + (1 - p) * (1 - guess)
            p = num / den if den > 0 else p
            p = p + (1 - p) * learn * clamp(quality, 0.05, 1.0)
            prev = day
        gap = max(0, (self.today - prev).days) if prev else 0
        return clamp(p * math.exp(-DECAY * gap), 0.02, 0.98)

    def _blend(self, kp_id: str) -> float:
        base = self.baseline.get(kp_id, 0.0)
        kt = self.kt.get(kp_id)
        if kt is None:
            return base
        stat = self.stats.get(kp_id)
        n = stat.n if stat else 0
        w = clamp(0.30 + 0.05 * n, 0.30, 0.66)
        return clamp((1 - w) * base + w * kt, 0.02, 0.98)

    def baseline_of(self, kp_id: str) -> float:
        return self.baseline.get(kp_id, 0.0)

    def kt_of(self, kp_id: str) -> float | None:
        return self.kt.get(kp_id)

    def confidence_of(self, kp_id: str) -> float:
        """估计置信度：先验折算 κ 与已积累证据量共同决定，冷启动时明显偏低。"""
        stat = self.stats.get(kp_id)
        evidence = KAPPA + (stat.s if stat else 0.0)
        return clamp(evidence / (evidence + COLD_CONF_DENOM), 0.10, 0.97)

    def avg_confidence(self, kps: list[KnowledgePoint] | None = None) -> float:
        items = self.kps_ordered if kps is None else kps
        if not items:
            return 0.0
        return sum(self.confidence_of(k.id) for k in items) / len(items)

    def estimate_info(self, kp_id: str) -> dict:
        """可解释的估计依据：来源、样本量、置信度与两层估计值。"""
        stat = self.stats.get(kp_id)
        n = stat.n if stat else 0
        if n == 0:
            source = "初始测评先验"
        elif n < 3:
            source = "冷启动增量更新"
        else:
            source = "基线 + 知识追踪融合"
        return {
            "source": source,
            "samples": n,
            "confidence": self.confidence_of(kp_id),
            "baseline": self.baseline_of(kp_id),
            "kt": self.kt_of(kp_id),
        }

    # ---------- 查询助手 ----------
    def days_left(self) -> int:
        return max(0, (self.profile.exam_date - self.today).days)

    def mastery_of(self, kp_id: str) -> float:
        return self.mastery.get(kp_id, 0.0)

    def types_of(self, kp: KnowledgePoint) -> list[str]:
        codes = self.kp_type_codes.get(kp.id)
        if not codes:
            codes = [t for t in (kp.types or "").split(",") if t]
        codes = sorted(codes, key=lambda t: self.type_order.get(t, 99))
        return [self.type_names.get(t, t) for t in codes]

    def subject_kps(self, subject_id: str) -> list[KnowledgePoint]:
        return [k for k in self.kps_ordered if self.subject_of.get(k.id) == subject_id]

    def avg_mastery(self, kps: list[KnowledgePoint] | None = None) -> float:
        items = self.kps_ordered if kps is None else kps
        if not items:
            return 0.0
        return sum(self.mastery[k.id] for k in items) / len(items)

    def subject_stats(self, subject: Subject) -> dict:
        kps = self.subject_kps(subject.id)
        n = sum(self.stats[k.id].n for k in kps if k.id in self.stats)
        correct = sum(self.stats[k.id].correct for k in kps if k.id in self.stats)
        minutes = sum(self.stats[k.id].minutes for k in kps if k.id in self.stats)
        practiced = sum(1 for k in kps if self.stats.get(k.id) and self.stats[k.id].n > 0)
        kt_values = [self.kt[k.id] for k in kps if k.id in self.kt]
        groups: list[str] = []
        for chapter in self.chapters:
            if chapter.subject_id == subject.id and chapter.group_name not in groups:
                groups.append(chapter.group_name)
        return {
            "id": subject.id,
            "name": subject.name,
            "short": subject.short,
            "color": subject.color,
            "soft": subject.soft,
            "base": subject.base,
            "mastery": self.avg_mastery(kps),
            "accuracy": (correct / n) if n else None,
            "speed": (minutes / n) if n else None,
            "practiced": practiced,
            "total": len(kps),
            "ktMastery": (sum(kt_values) / len(kt_values)) if kt_values else None,
            "confidence": self.avg_confidence(kps),
            "groups": groups,
            "modules": self.module_stats(subject),
            "chapters": len([c for c in self.chapters if c.subject_id == subject.id]),
        }

    def module_stats(self, subject: Subject) -> list[dict]:
        """按章节模块聚合能力属性：掌握度 / 正确率 / 作答速度。"""
        grouped: dict[str, dict] = {}
        for chapter in self.chapters:
            if chapter.subject_id != subject.id:
                continue
            entry = grouped.setdefault(chapter.group_name, {
                "name": chapter.group_name,
                "chapters": 0,
                "kps": [],
            })
            entry["chapters"] += 1
            entry["kps"].extend(self.kps_by_chapter.get(chapter.id, []))

        modules: list[dict] = []
        for entry in grouped.values():
            kps = entry["kps"]
            n = sum(self.stats[k.id].n for k in kps if k.id in self.stats)
            correct = sum(self.stats[k.id].correct for k in kps if k.id in self.stats)
            minutes = sum(self.stats[k.id].minutes for k in kps if k.id in self.stats)
            practiced = sum(1 for k in kps if self.stats.get(k.id) and self.stats[k.id].n > 0)
            kt_values = [self.kt[k.id] for k in kps if k.id in self.kt]
            modules.append({
                "name": entry["name"],
                "chapters": entry["chapters"],
                "mastery": self.avg_mastery(kps),
                "accuracy": (correct / n) if n else None,
                "speed": (minutes / n) if n else None,
                "practiced": practiced,
                "total": len(kps),
                "kt": (sum(kt_values) / len(kt_values)) if kt_values else None,
                "confidence": self.avg_confidence(kps),
            })
        return modules

    def accuracy_of(self, subject_id: str) -> float | None:
        n = 0
        correct = 0
        for kp in self.subject_kps(subject_id):
            stat = self.stats.get(kp.id)
            if stat:
                n += stat.n
                correct += stat.correct
        return correct / n if n else None

    def speed_of(self, subject_id: str) -> float | None:
        n = 0
        minutes = 0
        for kp in self.subject_kps(subject_id):
            stat = self.stats.get(kp.id)
            if stat:
                n += stat.n
                minutes += stat.minutes
        return minutes / n if n else None

    def practiced_of(self, subject_id: str) -> int:
        return sum(
            1 for kp in self.subject_kps(subject_id)
            if self.stats.get(kp.id) and self.stats[kp.id].n > 0
        )

    def total_practices(self) -> int:
        return sum(stat.n for stat in self.stats.values())

    def total_minutes(self) -> int:
        return sum(stat.minutes for stat in self.stats.values())

    # ---------- 调度口径 ----------
    def task_type(self, kp_id: str, m: float | None = None) -> str:
        value = self.mastery_of(kp_id) if m is None else m
        if value < 0.45:
            return "new"
        if value < MASTERED:
            return "prac"
        return "rev"

    def duration(self, kp_id: str, m: float | None = None) -> int:
        kp = self.kp_map[kp_id]
        value = self.mastery_of(kp_id) if m is None else m
        if value < 0.45:
            base = 30 + 40 * kp.difficulty
        elif value < MASTERED:
            base = 25 + 30 * kp.difficulty
        else:
            base = 15 + 15 * kp.difficulty
        return int(math.floor(base / 5 + 0.5)) * 5

    def priority(self, kp_id: str, m: float | None = None) -> dict:
        kp = self.kp_map[kp_id]
        value = self.mastery_of(kp_id) if m is None else m
        gap = 1 - value
        fit = 1 - min(1, abs(kp.difficulty - clamp(value + 0.15, 0.05, 0.95)))
        pre_ready = 1.0 if all(
            self.mastery_of(p) >= TARGET_PASS for p in self.pre.get(kp_id, [])
        ) else 0.0
        total = sum(self.weights.values()) or 1
        conf = self.confidence_of(kp_id)
        explore = (1 - conf) * kp.frequency
        parts = {
            "gap": self.weights["gap"] * gap / total,
            "freq": self.weights["freq"] * kp.frequency / total,
            "fit": self.weights["fit"] * fit / total,
            "pre": self.weights["pre"] * pre_ready / total,
            "explore": EXPLORE_WEIGHT * explore,
        }
        return {
            "s": sum(parts.values()),
            "m": value,
            "gap": gap,
            "fit": fit,
            "pre": bool(pre_ready),
            "conf": conf,
            "parts": parts,
            "dur": self.duration(kp_id, value),
        }

    def pre_ready(self, kp_id: str) -> bool:
        return all(self.mastery_of(p) >= TARGET_PASS for p in self.pre.get(kp_id, []))

    def tags(self) -> list[dict]:
        ranked = sorted(
            ({"s": s, "m": self.avg_mastery(self.subject_kps(s.id))} for s in self.subjects),
            key=lambda x: x["m"], reverse=True,
        )
        tags: list[dict] = []
        if ranked:
            tags.append({"t": f"{ranked[0]['s'].short} 相对优势", "c": "ok"})
            if ranked[-1]["m"] < 0.5:
                tags.append({"t": f"{ranked[-1]['s'].short} 短板", "c": "bad"})
        completions = [h for h in self.history_completions() if h > 0]
        avg_comp = sum(completions) / len(completions) if completions else 0
        if avg_comp >= 0.85:
            tags.append({"t": "执行稳健型", "c": ""})
        elif avg_comp >= 0.6:
            tags.append({"t": "执行波动型", "c": "warn"})
        elif completions:
            tags.append({"t": "执行偏弱", "c": "warn"})
        if len(self.stats) / max(1, len(self.kps_ordered)) < 0.3:
            tags.append({"t": "冷启动阶段", "c": "grey"})
        if self.days_left() < 90:
            tags.append({"t": "冲刺期", "c": "warn"})
        mean = self.avg_mastery()
        if mean >= 0.7:
            tags.append({"t": "整体达标", "c": "ok"})
        elif mean >= 0.5:
            tags.append({"t": "整体中等", "c": "grey"})
        else:
            tags.append({"t": "基础待夯实", "c": "grey"})
        return tags

    def history_completions(self) -> list[float]:
        from ..models import DailyHistory

        return list(self.db.scalars(
            select(DailyHistory.completion).where(DailyHistory.user_id == self.user.id)
        ).all())
