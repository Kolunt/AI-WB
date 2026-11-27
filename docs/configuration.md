# Конфигурация

## `.env`

См. [`.env.example`](../.env.example). Для памяти: `QDRANT_URL`, `QDRANT_COLLECTION`, `EMBED_MODEL`.

В **Docker Compose** сервис `ai-wb` получает `QDRANT_URL=http://qdrant:6333` и `APP_HOST=0.0.0.0` из [`docker-compose.yml`](../docker-compose.yml); секреты — из `.env` на хосте.

## Overrides в SQLite

Страница **Настройки** (`/settings`) и API `PATCH /api/settings/policy`, `PATCH /api/settings/llm`, `PATCH /api/settings/agents` пишут частичные изменения в таблицу `config_overrides` (ключи `policy`, `llm_routes`, `agents`). Эффективная конфигурация = **deep-merge** файлов `policy.yaml` / `llm.yaml` / `agents.yaml` с overrides. `DELETE /api/settings/policy|llm|agents` сбрасывает соответствующий override. Файлы yaml в Docker остаются `:ro`.

### Вкладки в UI «Настройки»

| Вкладка | Содержимое |
|---------|------------|
| **Подключения** | все секреты `.env`: WB, **OpenRouter**, **GigaChat**, **MAX** (webhook, коды), **QDRANT_API_KEY**, SMTP user/password; после сохранения под каждым полем — «В .env …last4», badge «Настроено» (поля паролей пустые намеренно); кнопка «Сохранить все ключи»; проверки API. В Docker после сохранения — `docker compose restart ai-wb` |
| **Агенты и LLM** | подвкладка **Модели**: суточный лимит USD, override маршрутов `llm.yaml`; подвкладка **Сценарии и промпты**: crew — rules, role/goal/backstory, Task (см. [gigachat.md](gigachat.md), [llm-crewai.md](llm-crewai.md)) |
| **Данные и слив** | интервалы опроса, пороги burn, backfill, графики |
| **Инфраструктура** | `QDRANT_URL`, `APP_PUBLIC_URL` (не секреты), сброс policy override |

Секреты `.env` после сохранения требуют **restart** агента; интервалы `poll_*` из policy применяются через reschedule планировщика без рестарта.

Секреты (`WB_TOKEN`, `OPENROUTER_API_KEY`, `GIGACHAT_CREDENTIALS`, `GIGACHAT_SCOPE`, `MAX_BOT_TOKEN`, `MAX_WEBHOOK_SECRET`, SMTP, Qdrant, `TZ`, `APP_PUBLIC_URL`) — только через `PATCH /api/settings/env` (whitelist) с записью в `.env`. После сохранения **обязательно перезапустите** агент (`docker compose restart ai-wb` или `python -m ai_wb.main`).

## `policy.yaml`

- `poll_stats_interval_minutes` (15) — интервал `poll_stats`; меняется в UI **Настройки**, планировщик пересоздаёт job без рестарта
- `poll_budgets_interval_minutes` (5) — интервал `poll_budgets`
- `burn_window_minutes` (15) — окно детекта слива по дельте накопительных трат
- `burn_min_spend_window_rub` (500), `burn_daily_limit_pct_window` (0.15) — пороги «слива» за окно
- `stats_stale_multiplier` (1.5) — устаревание stats/budget в UI: `интервал × 60 × multiplier`
- `margin_sku_coverage_min` (0.8) — доля выручки с известной себестоимостью для правила маржи
- `stats_poll_window_days` (7) — окно регулярного `poll_stats`
- `chart_default_days` (90) — дефолт графика трат на `/campaigns`
- `stats_backfill_chunk_days` (по умолчанию 31), `stats_backfill_max_days` (365; `0` = до 730 дней с остановкой по API), `stats_backfill_auto_on_startup` (`true` — через ~45 с после старта `ai-wb` поставить backfill, если история не дотянута до `max_days` и нет `api_limit`)
- `openrouter_daily_cap_usd` — суточный лимит трат LLM
- `memory.enabled`, `similar_limit`, `min_score`
- `crew.launch_max_retries`, `daily_anomaly_explain_limit`, `bootstrap_anomaly_explain_limit`, `anomaly_review_lite`, `kickoff_timeout_sec`
- `max.enabled`, `notify_anomaly_explained`, `notify_incident_on_confirm`, `notify_incident_on_crew_explain`, `notify_incident_on_reexplain`, `cooldown_minutes` — уведомления в мессенджер MAX
- пороги детекта и `wb_write.*`

## `llm.yaml`

- `provider` — `gigachat` или `openrouter` (по умолчанию `openrouter`, если поле не задано)
- `embed` — обычно `provider: openrouter`, модель для векторов
- `review`, `launch`, `draft_copy` — по умолчанию **GigaChat** (`provider: gigachat`, `model: GigaChat` / `GigaChat-Pro`); для OpenRouter: `provider: openrouter`, `mode: free` и т.д. — см. [llm-crewai.md](llm-crewai.md), [gigachat.md](gigachat.md)
- Платные варианты: `mode: model` или `mode: auto` + `allow_free: false`

## `agents.yaml`

CrewAI-сценарии (не путать с маршрутами LLM): для каждого `crew_id` — `label`, `description`, `llm_route` (`review` | `launch`), списки `rules_can` / `rules_cannot`, блоки `agents` (role, goal, backstory, `tools` из белого списка) и `tasks` (description, expected_output, context, `output_schema`).

Плейсхолдеры в description/goal:

| crew_id | плейсхолдеры |
|---------|----------------|
| `review_incident` | `{incident_id}`, `{operator_notes}` |
| `review_anomaly` / `review_anomaly_lite` | `{anomaly_id}`, `{advert_id}`, `{operator_notes}` |
| `launch` | `{context_blob}` (в task `plan`) |

Пороги детекта аномалий в `policy.yaml`: `burn_*`, `target_drr`, `cpc_spike_vs_7d`, `min_spend_no_orders_rub`, `min_margin_ratio` и др. — срабатывание создаёт строку в `anomalies` с полем `rule` (`burn`, `cpc_spike`, `drr`, `spend_up`).

При сборке crew блок rules добавляется к description задач. Override через UI → `config_overrides.agents`. Каталог для UI: `GET /api/settings/agents/catalog` (tools, crews, `recommended_actions` с учётом `policy.wb_write`). Маршруты `embed` и `draft_copy` в `llm.yaml` без crew.

## Статус UI

- Веб: React SPA (`frontend/`, сборка в `src/ai_wb/api/static/spa`), маршруты `/`, `/status`, `/campaigns`, `/settings`, …
- Полоска опроса: `GET /api/status` каждые 8 с; в ответе `coverage`, `readiness`, `pipelines`, `labels`.
- JSON: `GET /api/status`, `GET /api/settings`, `GET /api/campaigns`, `GET /api/charts/*`, `POST /api/backfill/stats`, `POST /api/settings/test/wb`, `POST /api/settings/test/openrouter`.
- `GET /health` — краткий снимок (поле `ok` = бюджеты в норме).

Ключи в таблице `job_meta` (прогресс фоновых задач):

| Префикс | Примеры ключей | Значения |
|---------|----------------|----------|
| `poll_budgets_` | `state`, `phase`, `chunk`, `chunks_total`, `started_at`, `finished_at`, `last_error` | `state`: idle / running / error; `phase`: list / budgets / detect |
| `poll_stats_` | `state`, `started_at`, `finished_at`, `last_error` | running / idle / error |
| `poll_stocks_` | то же | running / idle / error |

Также: `last_budget_poll_at`, `last_stats_poll_at`, `last_stocks_poll_at`, `last_crew_run_at`, `sku_imported_at`.
