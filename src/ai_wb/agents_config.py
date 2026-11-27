from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from ai_wb.crews.crew_tools import (
    get_anomaly_details,
    get_campaign_stats_7d,
    get_incident_details,
    search_similar_cases_tool,
)

KNOWN_TOOLS = frozenset(
    {
        "get_incident_details",
        "get_anomaly_details",
        "get_campaign_stats_7d",
        "search_similar_cases",
    }
)

TOOL_REGISTRY: dict[str, Any] = {
    "get_incident_details": get_incident_details,
    "get_anomaly_details": get_anomaly_details,
    "get_campaign_stats_7d": get_campaign_stats_7d,
    "search_similar_cases": search_similar_cases_tool,
}

OutputSchemaName = Literal["AnalysisBrief", "ExplanationOut", "DraftOut", "CriticVerdict"]
LlmRouteName = Literal["review", "launch"]

PLACEHOLDER_BY_CREW: dict[str, set[str]] = {
    "review_incident": {"incident_id", "operator_notes"},
    "review_anomaly": {"anomaly_id", "advert_id", "operator_notes"},
    "review_anomaly_lite": {"anomaly_id", "advert_id", "operator_notes"},
    "launch": {"context_blob"},
}

OUTPUT_SCHEMA_MAP = {
    "AnalysisBrief": "AnalysisBrief",
    "ExplanationOut": "ExplanationOut",
    "DraftOut": "DraftOut",
    "CriticVerdict": "CriticVerdict",
}


class AgentDef(BaseModel):
    role: str = Field(max_length=200)
    goal: str = Field(max_length=500)
    backstory: str = Field(max_length=2000)
    tools: list[str] = Field(default_factory=list)

    @field_validator("tools")
    @classmethod
    def validate_tools(cls, v: list[str]) -> list[str]:
        for name in v:
            if name not in KNOWN_TOOLS:
                raise ValueError(f"unknown tool: {name}")
        return v


class TaskDef(BaseModel):
    agent: str
    description: str = Field(max_length=8000)
    expected_output: str = Field(max_length=500)
    context: list[str] = Field(default_factory=list)
    output_schema: OutputSchemaName

    @field_validator("description")
    @classmethod
    def strip_description(cls, v: str) -> str:
        return v.strip()


class CrewDef(BaseModel):
    label: str = Field(max_length=200)
    description: str = Field(max_length=2000)
    llm_route: LlmRouteName
    rules_can: list[str] = Field(default_factory=list, max_length=20)
    rules_cannot: list[str] = Field(default_factory=list, max_length=20)
    agents: dict[str, AgentDef]
    tasks: dict[str, TaskDef]

    @model_validator(mode="after")
    def agents_tasks_consistent(self) -> CrewDef:
        for task_id, task in self.tasks.items():
            if task.agent not in self.agents:
                raise ValueError(f"task {task_id} references unknown agent {task.agent}")
            for ctx in task.context:
                if ctx not in self.tasks:
                    raise ValueError(f"task {task_id} references unknown context task {ctx}")
        return self

    def validate_placeholders(self, crew_id: str) -> None:
        allowed = PLACEHOLDER_BY_CREW.get(crew_id, set())
        for task in self.tasks.values():
            found = set(re.findall(r"\{(\w+)\}", task.description))
            for agent in self.agents.values():
                found |= set(re.findall(r"\{(\w+)\}", agent.goal))
            extra = found - allowed
            if extra:
                raise ValueError(
                    f"crew {crew_id}: unknown placeholders {extra}, allowed {allowed}"
                )


class AgentsConfig(BaseModel):
    crews: dict[str, CrewDef]

    def validate_all_placeholders(self) -> None:
        for crew_id, crew in self.crews.items():
            crew.validate_placeholders(crew_id)


def load_agents_config(path: Path) -> AgentsConfig:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cfg = AgentsConfig.model_validate(data)
    cfg.validate_all_placeholders()
    return cfg


def get_agents_config() -> AgentsConfig:
    from ai_wb.config_overrides import deep_merge, get_agents_override
    from ai_wb.settings import get_settings

    base = load_agents_config(get_settings().agents_path).model_dump()
    override = get_agents_override()
    if not override:
        cfg = AgentsConfig.model_validate(base)
        cfg.validate_all_placeholders()
        return cfg
    merged = deep_merge(base, override)
    cfg = AgentsConfig.model_validate(merged)
    cfg.validate_all_placeholders()
    return cfg


def agents_config_to_dict(cfg: AgentsConfig) -> dict[str, Any]:
    return cfg.model_dump()
