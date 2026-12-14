"""请求 / 响应数据结构（Pydantic v2）。"""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class CredentialsIn(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=6, max_length=64)


class RegisterIn(CredentialsIn):
    display_name: str = Field(default="", max_length=32)


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str | None = None
    school: str | None = None
    major: str | None = None
    combo: str | None = None
    exam_date: date | None = Field(None, alias="examDate")
    daily_min: int | None = Field(None, alias="dailyMin", ge=60, le=900)
    rest_day: int | None = Field(None, alias="restDay", ge=0, le=6)
    target_mastery: float | None = Field(None, alias="targetMastery", ge=0.5, le=0.98)
    horizon: int | None = Field(None, ge=7, le=180)
    subject_cap: int | None = Field(None, alias="subjectCap", ge=30, le=100)
    weights: dict[str, float] | None = None
    baseline: dict[str, float] | None = None


class PracticeIn(BaseModel):
    quality: float = Field(ge=0, le=1)
    minutes: int | None = Field(None, ge=5, le=300)


class CheckIn(BaseModel):
    quality: float = Field(ge=0, le=1)
    minutes: int | None = Field(None, ge=5, le=300)


class MistakeIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    kp_id: str = Field(min_length=1, max_length=40, alias="kpId")
    reason: str = Field("概念不清", max_length=32)
    note: str = Field("", max_length=500)
    source: str = Field("manual", max_length=16)


class MistakeUpdate(BaseModel):
    reason: str | None = Field(None, max_length=32)
    note: str | None = Field(None, max_length=500)
    status: str | None = Field(None, pattern="^(open|mastered)$")


class TrialIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    participant: str = Field(min_length=1, max_length=32)
    group_name: str = Field("A组", alias="groupName", max_length=16)
    version: str = Field("v2.0", max_length=16)
    satisfaction: int = Field(ge=1, le=5)
    usability: int = Field(ge=1, le=5)
    workload: int = Field(ge=1, le=5)
    completion: float = Field(ge=0, le=1)
    mastery_gain: float = Field(0.0, alias="masteryGain", ge=0, le=1)
    comment: str = Field("", max_length=500)
