# Новая команда

1. Схемы в [`src/ai_wb/crews/schemas.py`](../src/ai_wb/crews/schemas.py).
2. Crew в `src/ai_wb/crews/` + маршрут в `llm.yaml`. LLM для `build_crew` — только [`get_crew_llm()`](../src/ai_wb/llm/openrouter_chat.py), см. [llm-crewai.md](llm-crewai.md).
3. Handler в [`flow.py`](../src/ai_wb/flow.py) через `register_handler`.
4. Read-tools в [`crew_tools.py`](../src/ai_wb/crews/crew_tools.py); write — только `wb/execute.py`.
5. Новый `source_type` в Qdrant: enqueue в [`persist.py`](../src/ai_wb/crews/persist.py) или [`anomalies/review.py`](../src/ai_wb/anomalies/review.py) + текст в [`index_memory.py`](../src/ai_wb/jobs/index_memory.py). Пример: `labeled_case` (разметка аномалии продавцом).
6. Тест с mock `Crew.kickoff`.
