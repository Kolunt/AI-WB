# AI-WB

Автономный агент для рекламы Wildberries: опрос бюджетов и статистики, детект слива бюджета по окну трат и дневным лимитам (с маржой по `sku.csv`), разбор периодов (**GigaChat** для crew, OpenRouter для эмбеддингов), черновики кампаний, почта, уведомления в **MAX**, веб-UI и MCP для Goose.

## Быстрый старт (Docker)

Нужны Docker и Docker Compose.

```bash
cd AI-WB
cp .env.example .env
# Заполните WB_TOKEN, OPENROUTER_API_KEY, SMTP_*
docker compose up -d --build
```

Откройте http://127.0.0.1:8080 — React UI (сайдбар, списки аномалий/инцидентов, чат по кейсу, кампании, **Настройки**, статус). Сборка UI встроена в `docker compose build`.

Перезапуск всего стека: `docker compose restart`

## Разработка без контейнера агента

Python 3.11+. Qdrant можно поднять через `docker compose up -d qdrant`.

```bash
uv sync --extra dev
cp .env.example .env
cp data/sku.csv.example data/sku.csv
uv run ai-wb
```

Стек: **SQLite** (факты), **CrewAI** (review/launch), **Qdrant** (похожие кейсы), **OpenRouter** (LLM + embeddings).

```bash
cd frontend && npm install && npm run build
uv run ai-wb
```

Откройте http://127.0.0.1:8080 — полоска статуса и разделы **Кампании** / **Настройки** / **Статус**. JSON: `GET /api/status`, `GET /api/settings`.

## Токены Wildberries

- **Продвижение** — реклама (`advert-api.wildberries.ru`).
- **Аналитика** — остатки на складах WB (`seller-analytics-api.wildberries.ru`). Если один JWT покрывает обе категории, достаточно `WB_TOKEN`; иначе задайте `WB_ANALYTICS_TOKEN`.

## OpenRouter

Все вызовы LLM идут на `https://openrouter.ai/api/v1`. По умолчанию в [`llm.yaml`](llm.yaml): `review` / `launch` / `draft_copy` — `openrouter/free`, `embed` — `nvidia/nemotron-3-embed-1b:free`. У ключа OpenRouter должен быть ненулевой лимит (даже при $0 списаниях).

Суточный лимит USD: `openrouter_daily_cap_usd` в [`policy.yaml`](policy.yaml).

CrewAI-сценарии используют `get_crew_llm()` (нативный `crewai.llm.LLM`), не LangChain — иначе разбор аномалий не запускается. Подробно: [docs/llm-crewai.md](docs/llm-crewai.md).

## Запись в кабинет

По умолчанию все `wb_write.*` в `policy.yaml` — `false`. Две недели наблюдайте инциденты и почту, затем включайте `pause` и `daily_limit`, позже `create_campaign`.

## Документация

- [docs/architecture.md](docs/architecture.md)
- [docs/llm-crewai.md](docs/llm-crewai.md)
- [docs/configuration.md](docs/configuration.md)
- [docs/operations.md](docs/operations.md)
- [docs/deployment.md](docs/deployment.md)
- [docs/docker-maintenance.md](docs/docker-maintenance.md) — очистка Docker и сжатие диска
- [docs/mcp-goose.md](docs/mcp-goose.md)
- [docs/extending.md](docs/extending.md)
- [docs/verification.md](docs/verification.md)

## Тесты

```bash
uv run pytest
```
