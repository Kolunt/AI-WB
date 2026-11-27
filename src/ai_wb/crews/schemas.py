from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AnalysisBrief(BaseModel):
    facts: list[str] = Field(default_factory=list)
    similar_case_ids: list[str] = Field(default_factory=list)
    advert_id: int | None = None


class ExplanationOut(BaseModel):
    text: str
    action: Literal[
        "lower_daily_limit", "pause", "clean_clusters", "create_campaign", "no_action"
    ]
    suggested_daily_limit_rub: float | None = None


class DraftOut(BaseModel):
    name: str
    nms: list[int] = Field(max_length=50)
    bid_type: Literal["unified", "manual"] = "unified"
    payment_type: Literal["cpm", "cpc"] = "cpm"
    placement_types: list[str] | None = None
    bid: float | None = None
    daily_limit_rub: float
    rationale: str


class CriticVerdict(BaseModel):
    approved: bool
    draft: DraftOut | None = None
    reasons: str = ""
