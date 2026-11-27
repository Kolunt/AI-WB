# Архитектура

## Слои

1. **SQLite** — снимки бюджетов, статистика, **аномалии** (очередь разметки), **инциденты** (подтверждённые, операции WB), `case_reviews`, **`case_messages`** (переписка в UI), `explanations`, черновики, `crew_runs`, очередь `memory_index_queue`.
2. **Detect** — правила без LLM (`burn`, `periods`) → строки в `anomalies` (`open` → crew → `explained` → пользователь → `confirmed`/`rejected`).
3. **Flow queue** — события → handlers → CrewAI `kickoff`.
4. **CrewAI** — review (Analyst + Explainer), launch (Planner + Critic); персоны и тексты Task задаются в `agents.yaml` (+ SQLite override из настроек); сборка через `crews/builder.py`. LLM через `get_crew_llm()` (CrewAI `LLM` + OpenRouter) по `llm_route` сценария. Прямой HTTP без crew — `llm/openrouter.py`; эмбеддинги — `llm/embeddings.py`. Подробно: [llm-crewai.md](llm-crewai.md).
5. **Qdrant** — эмбеддинги размеченных кейсов (`labeled_case`: метрики + текст агента + вердикт и комментарий продавца), инцидентов и черновиков; tool `search_similar_cases`.
6. **UI** — сайдбар + списки; чат кейса: `GET/POST /api/anomalies|incidents/{id}` и `/messages`; переобъяснение — событие `case_reexplain`; разметка аномалии и действия по инциденту в том же экране; запись в WB через `wb/execute.py` и `policy.wb_write`.

## Граница LLM

Модель не опрашивает WB и не пишет в кабинет. Tools crew — только read (+ semantic search). Цифры для решений — из SQLite.
