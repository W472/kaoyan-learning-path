"""ORM 模型：用户、画像、知识图谱、练习事件、计划、打卡、快照与重规划日志。"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(64), default="同学")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    profile: Mapped[Profile | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    records: Mapped[list[PracticeRecord]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    checks: Mapped[list[TaskCheck]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    plans: Mapped[list[Plan]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    trial_feedbacks: Mapped[list[TrialFeedback]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserSession(Base):
    __tablename__ = "user_sessions"

    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(64), default="冯欢")
    school: Mapped[str] = mapped_column(String(128), default="南京大学")
    major: Mapped[str] = mapped_column(String(128), default="计算机科学与技术")
    combo: Mapped[str] = mapped_column(String(128), default="数学一 + 408 + 英语一 + 政治")
    exam_date: Mapped[date] = mapped_column(Date)
    daily_min: Mapped[int] = mapped_column(Integer, default=360)
    rest_day: Mapped[int] = mapped_column(Integer, default=0)  # 0=周日 ... 6=周六
    target_mastery: Mapped[float] = mapped_column(Float, default=0.78)
    horizon: Mapped[int] = mapped_column(Integer, default=60)
    subject_cap: Mapped[int] = mapped_column(Integer, default=55)
    weights: Mapped[dict] = mapped_column(
        JSON, default=lambda: {"gap": 0.40, "freq": 0.28, "fit": 0.20, "pre": 0.12}
    )
    baseline: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    user: Mapped[User] = relationship(back_populates="profile")


class Subject(Base):
    __tablename__ = "subjects"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    short: Mapped[str] = mapped_column(String(32))
    color: Mapped[str] = mapped_column(String(16))
    soft: Mapped[str] = mapped_column(String(16))
    base: Mapped[float] = mapped_column(Float, default=45)
    sort: Mapped[int] = mapped_column(Integer, default=0)

    chapters: Mapped[list[Chapter]] = relationship(
        back_populates="subject", cascade="all, delete-orphan", order_by="Chapter.sort"
    )


class Chapter(Base):
    __tablename__ = "chapters"

    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(128))
    group_name: Mapped[str] = mapped_column(String(64))
    sort: Mapped[int] = mapped_column(Integer, default=0)

    subject: Mapped[Subject] = relationship(back_populates="chapters")
    kps: Mapped[list[KnowledgePoint]] = relationship(
        back_populates="chapter", cascade="all, delete-orphan", order_by="KnowledgePoint.sort"
    )


class KnowledgePoint(Base):
    __tablename__ = "knowledge_points"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    chapter_id: Mapped[str] = mapped_column(
        ForeignKey("chapters.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    difficulty: Mapped[float] = mapped_column(Float)
    frequency: Mapped[float] = mapped_column(Float)
    types: Mapped[str] = mapped_column(String(32), default="")  # "选,填"
    sort: Mapped[int] = mapped_column(Integer, default=0)
    order_index: Mapped[int] = mapped_column(Integer, default=0, index=True)

    chapter: Mapped[Chapter] = relationship(back_populates="kps")


class Prerequisite(Base):
    __tablename__ = "prerequisites"
    __table_args__ = (UniqueConstraint("kp_id", "pre_id", name="uq_prerequisite"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kp_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_points.id", ondelete="CASCADE"), index=True
    )
    pre_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_points.id", ondelete="CASCADE"), index=True
    )


class QuestionType(Base):
    """图谱第四级：题型节点（选择题 / 解答题 / 阅读 / 写作等）。"""

    __tablename__ = "question_types"

    code: Mapped[str] = mapped_column(String(8), primary_key=True)
    name: Mapped[str] = mapped_column(String(32))
    sort: Mapped[int] = mapped_column(Integer, default=0)


class KpQuestionType(Base):
    """知识点—题型多对多关联，使四级图谱成为显式关系模型。"""

    __tablename__ = "kp_question_types"
    __table_args__ = (UniqueConstraint("kp_id", "type_code", name="uq_kp_type"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kp_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_points.id", ondelete="CASCADE"), index=True
    )
    type_code: Mapped[str] = mapped_column(
        ForeignKey("question_types.code", ondelete="CASCADE"), index=True
    )


class PracticeRecord(Base):
    """一次练习事件；掌握度由事件聚合计算，天然支持撤销。"""

    __tablename__ = "practice_records"
    __table_args__ = (
        Index("ix_practice_user_kp", "user_id", "kp_id"),
        Index("ix_practice_user_day", "user_id", "practiced_on"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kp_id: Mapped[str] = mapped_column(ForeignKey("knowledge_points.id", ondelete="CASCADE"))
    quality: Mapped[float] = mapped_column(Float)          # x ∈ [0,1]
    weight: Mapped[float] = mapped_column(Float)           # w = 1.5 × 难度
    minutes: Mapped[int] = mapped_column(Integer, default=25)
    correct: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(16), default="task")  # task / graph / demo
    practiced_on: Mapped[date] = mapped_column(Date, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[User] = relationship(back_populates="records")


class TaskCheck(Base):
    __tablename__ = "task_checks"
    __table_args__ = (
        UniqueConstraint("user_id", "check_date", "kp_id", name="uq_check_day_kp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    check_date: Mapped[date] = mapped_column(Date, index=True)
    kp_id: Mapped[str] = mapped_column(ForeignKey("knowledge_points.id", ondelete="CASCADE"))
    quality: Mapped[float] = mapped_column(Float)
    minutes: Mapped[int] = mapped_column(Integer, default=25)
    record_id: Mapped[int | None] = mapped_column(
        ForeignKey("practice_records.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[User] = relationship(back_populates="checks")


class Plan(Base):
    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(12), default="active")
    created_at: Mapped[date] = mapped_column(Date)
    horizon: Mapped[int] = mapped_column(Integer)
    target_mastery: Mapped[float] = mapped_column(Float)
    left_count: Mapped[int] = mapped_column(Integer, default=0)
    covered_count: Mapped[int] = mapped_column(Integer, default=0)
    total_items: Mapped[int] = mapped_column(Integer, default=0)
    total_min: Mapped[int] = mapped_column(Integer, default=0)
    sprint_days: Mapped[int] = mapped_column(Integer, default=0)

    user: Mapped[User] = relationship(back_populates="plans")
    days: Mapped[list[PlanDay]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="PlanDay.day_index",
    )


class PlanDay(Base):
    __tablename__ = "plan_days"
    __table_args__ = (UniqueConstraint("plan_id", "date", name="uq_plan_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    day_index: Mapped[int] = mapped_column(Integer)
    load_min: Mapped[int] = mapped_column(Integer, default=0)
    sprint: Mapped[bool] = mapped_column(Boolean, default=False)

    plan: Mapped[Plan] = relationship(back_populates="days")
    items: Mapped[list[PlanItem]] = relationship(
        back_populates="day", cascade="all, delete-orphan", order_by="PlanItem.sort"
    )


class PlanItem(Base):
    __tablename__ = "plan_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_day_id: Mapped[int] = mapped_column(
        ForeignKey("plan_days.id", ondelete="CASCADE"), index=True
    )
    kp_id: Mapped[str] = mapped_column(ForeignKey("knowledge_points.id", ondelete="CASCADE"))
    minutes: Mapped[int] = mapped_column(Integer)
    task_type: Mapped[str] = mapped_column(String(8))  # new / prac / rev
    score: Mapped[float] = mapped_column(Float, default=0)
    round_no: Mapped[int] = mapped_column(Integer, default=1)
    sort: Mapped[int] = mapped_column(Integer, default=0)

    day: Mapped[PlanDay] = relationship(back_populates="items")


class DailyHistory(Base):
    __tablename__ = "daily_history"
    __table_args__ = (UniqueConstraint("user_id", "history_date", name="uq_history_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    history_date: Mapped[date] = mapped_column(Date)
    avg_mastery: Mapped[float] = mapped_column(Float, default=0)
    completion: Mapped[float] = mapped_column(Float, default=0)
    minutes: Mapped[int] = mapped_column(Integer, default=0)


class TrialFeedback(Base):
    """小组试用反馈：用于可用性、负荷与学习增益的验收统计。"""

    __tablename__ = "trial_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    participant: Mapped[str] = mapped_column(String(64))
    group_name: Mapped[str] = mapped_column(String(32), default="A组")
    version: Mapped[str] = mapped_column(String(32), default="v2.0")
    satisfaction: Mapped[int] = mapped_column(Integer, default=4)   # 1–5
    usability: Mapped[int] = mapped_column(Integer, default=4)      # 1–5
    workload: Mapped[int] = mapped_column(Integer, default=3)       # 1–5，越低越好
    completion: Mapped[float] = mapped_column(Float, default=0.0)   # 0–1
    mastery_gain: Mapped[float] = mapped_column(Float, default=0.0) # 0–1
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped[User] = relationship(back_populates="trial_feedbacks")


class ReplanLog(Base):
    __tablename__ = "replan_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    at: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    keep_days: Mapped[int] = mapped_column(Integer, default=2)
    changed: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)


class MistakeNote(Base):
    """错题本：低质量作答自动收录，记录错因、笔记与复盘状态。"""

    __tablename__ = "mistake_notes"
    __table_args__ = (
        Index("ix_mistake_user_status", "user_id", "status"),
        Index("ix_mistake_user_kp", "user_id", "kp_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kp_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_points.id", ondelete="CASCADE")
    )
    reason: Mapped[str] = mapped_column(String(32), default="概念不清")
    note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(12), default="open")  # open / mastered
    source: Mapped[str] = mapped_column(String(16), default="manual")  # manual / task / graph
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
