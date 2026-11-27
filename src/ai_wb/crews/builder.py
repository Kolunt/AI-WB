from __future__ import annotations

from string import Formatter
from typing import Any

from crewai import Agent, Crew, Process, Task

from ai_wb.agents_config import PLACEHOLDER_BY_CREW, TOOL_REGISTRY, get_agents_config
from ai_wb.agents_config import CrewDef
from ai_wb.crews.llm_factory import get_crew_llm
from ai_wb.crews.schemas import AnalysisBrief, CriticVerdict, DraftOut, ExplanationOut

SCHEMA_CLASSES = {
    "AnalysisBrief": AnalysisBrief,
    "ExplanationOut": ExplanationOut,
    "DraftOut": DraftOut,
    "CriticVerdict": CriticVerdict,
}


def _safe_format(template: str, kwargs: dict[str, Any]) -> str:
    formatter = Formatter()
    used = {field_name for _, field_name, _, _ in formatter.parse(template) if field_name}
    if not used:
        return template
    missing = used - set(kwargs.keys())
    if missing:
        raise KeyError(f"missing format keys: {missing}")
    return template.format(**{k: kwargs[k] for k in used})


def _rules_block(crew: CrewDef) -> str:
    parts: list[str] = []
    if crew.rules_can:
        parts.append("Можно:\n" + "\n".join(f"- {r}" for r in crew.rules_can))
    if crew.rules_cannot:
        parts.append("Нельзя:\n" + "\n".join(f"- {r}" for r in crew.rules_cannot))
    if not parts:
        return ""
    return "\n\n".join(parts) + "\n\n"


def build_agent(
    crew: CrewDef, agent_id: str, llm: Any, format_kwargs: dict[str, Any]
) -> Agent:
    adef = crew.agents[agent_id]
    tools = [TOOL_REGISTRY[n] for n in adef.tools]
    goal = _safe_format(adef.goal, format_kwargs)
    return Agent(
        role=adef.role,
        goal=goal,
        backstory=adef.backstory,
        llm=llm,
        tools=tools,
        verbose=False,
    )


def build_tasks(
    crew: CrewDef,
    agents: dict[str, Agent],
    format_kwargs: dict[str, Any],
) -> dict[str, Task]:
    rules = _rules_block(crew)
    task_objs: dict[str, Task] = {}
    for task_id, tdef in crew.tasks.items():
        desc = _safe_format(tdef.description, format_kwargs)
        description = rules + desc
        schema_cls = SCHEMA_CLASSES[tdef.output_schema]
        task_objs[task_id] = Task(
            description=description,
            expected_output=tdef.expected_output,
            agent=agents[tdef.agent],
            output_json=schema_cls,
        )
    for task_id, tdef in crew.tasks.items():
        if tdef.context:
            task_objs[task_id].context = [task_objs[c] for c in tdef.context]
    return task_objs


def build_crew(
    crew_id: str, format_kwargs: dict[str, Any]
) -> tuple[Crew, dict[str, Task], CrewDef]:
    cfg = get_agents_config()
    if crew_id not in cfg.crews:
        raise ValueError(f"unknown crew_id {crew_id}")
    fk = dict(format_kwargs)
    allowed = PLACEHOLDER_BY_CREW.get(crew_id, set())
    if "operator_notes" in allowed and "operator_notes" not in fk:
        fk["operator_notes"] = "нет"
    format_kwargs = fk
    crew = cfg.crews[crew_id]
    llm = get_crew_llm(crew.llm_route)
    agents = {aid: build_agent(crew, aid, llm, format_kwargs) for aid in crew.agents}
    tasks = build_tasks(crew, agents, format_kwargs)
    ordered_tasks = list(tasks.values())
    crew_obj = Crew(
        agents=list(agents.values()),
        tasks=ordered_tasks,
        process=Process.sequential,
    )
    return crew_obj, tasks, crew
