# Проверка

## Автоматически

```bash
python -m pip install -e ".[dev]"
cd frontend && npm install && npm run build && cd ..
python -m pytest
```

Docker:

```bash
cp .env.example .env
docker compose up -d --build
curl -s http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8080/api/status
```

## Ручной чеклист

1. `/` — сайдбар, список инцидентов, клик → `/incidents/{id}` (чат + пауза/лимит); `/anomalies` → `/anomalies/{id}` (чат, переобъяснить, confirm/reject); `/status`, `/campaigns` как раньше.
2. `GET /api/status` содержит `coverage`, `readiness`, `pipelines`, `labels`.
3. `/settings` — **Подключения**: сохранить `GIGACHAT_CREDENTIALS` → сразу под полем «В .env …», badge «Настроено»; F5 — то же из `GET /api/settings`; **Проверить** WB / OpenRouter / GigaChat / MAX; **Агенты и LLM** — только маршруты и лимит USD.
4. Backfill: при `stats_backfill_auto_on_startup` после рестарта `ai-wb` в логах `auto stats backfill` или `skipped`; иначе на `/settings` «Загрузить историю». `GET /api/status` → `backfill.pending`, `backfill.job`; рост `coverage.stats.min_day`; при лимите WB `backfill.api_limit === true`.
5. `/health` — `qdrant_ok: true`, `memory_queue_pending` число; поля без регрессии.
6. Во время `poll_budgets` (каждые 5 мин) на полоске: `running`, фазы `list` / `budgets` / `detect`; в `/status` у job нет `last_error`, `state` снова `idle`.
7. Аномалия → `explained` → в чате POST `/api/anomalies/{id}/messages`, при необходимости `reexplain: true` → `case_reexplain` → новая строка в `explanations`. Review: POST `/api/anomalies/{id}/review` → `case_messages` + `case_reviews` + Qdrant; при `confirmed` — переход на `/incidents/{id}`. DRR в **процентах** ([operations.md](operations.md#метрики-в-ui-drr-ctr-маржа)). При 429: `llm_circuit.paused`.
8. Инцидент: чат, POST `/incidents/{id}/pause` или `daily_limit` → `case_messages` (system) + `actions`; dismissed — read-only лента.
9. Повторный похожий кейс — Analyst tool / MCP `search_similar_cases` возвращает hits.
10. Launch crew — `llm_calls.response_model` для auto-маршрута.
11. Qdrant остановлен — агент стартует, `qdrant_ok: false`, crew без падения.
12. `wb_write.*: false` — POST pause/create → 403.
13. MAX (при токене и HTTPS webhook): код в боте → подписчик; аномалия `explained` → сообщение в MAX; confirm → сообщение про инцидент.
14. GigaChat: `connections.gigachat`, test/gigachat → ok; одна аномалия → `explained` без 429 на chat (embed OpenRouter по-прежнему нужен для памяти).
