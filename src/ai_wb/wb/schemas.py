"""Pydantic models for WB API payloads (subset)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CampaignDraftBody(BaseModel):
    name: str
    nms: list[int] = Field(max_length=50)
    bid_type: str = "unified"
    payment_type: str = "cpm"
    placement_types: list[str] | None = None
    bid: float | None = None
    daily_limit_rub: float | None = None
    rationale: str = ""
