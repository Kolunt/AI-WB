# Эксплуатация

## Первые 7 дней

Команда launch не создаёт черновики, пока в `stat_days` нет данных за 7 суток.

## Две недели без записи в WB

Держите все `wb_write.*: false`. Сверяйте инциденты с кабинетом, затем включите `pause` и `daily_limit`.

## Лимит OpenRouter

При достижении `openrouter_daily_cap_usd` LLM не вызывается; в UI остаются цифры правил.

## Данные в UI

- **Навигация**: слева тёмный сайдбар (Инциденты, Аномалии, …); справа список; клик по строке — **чат по кейсу** (`/anomalies/{id}` или `/incidents/{id}`): лента сообщений (объяснения агента, ваши реплики, системные действия WB), поле ввода, **Переобъяснить** (очередь `case_reexplain`, учёт `operator_notes` в crew).
- **Аномалии** (`/anomalies`): подозрения по порогам policy. В чате — до решения: подтвердить инцидент или отклонить с комментарием → `case_reviews` + `labeled_case` в Qdrant. При 429 — «OpenRouter на паузе» ([llm-crewai.md](llm-crewai.md#circuit-breaker-429--rate-limit)).
- **Инциденты** (`/`): только подтверждённые (и legacy); в чате — пауза/лимит/закрыть в WB; переобъяснение без повторного email.
- **Настройки** (`/settings`): четыре вкладки. **Подключения** — все API-ключи и пароли в `.env` (WB, OpenRouter, GigaChat, MAX, Qdrant key, SMTP) + проверки; **Агенты и LLM** — лимит USD и маршруты `llm.yaml`, сценарии crew (без полей ключей); **Данные и слив** — backfill и пороги; **Инфраструктура** — URL Qdrant и `APP_PUBLIC_URL`. После ключей — **restart** `ai-wb`. MAX: [max-bot.md](max-bot.md), GigaChat: [gigachat.md](gigachat.md).
- **Кампании** (`/campaigns`): общий график трат по дням (`chart_default_days` в настройках); таблица с поиском, фильтром статуса (9 / 11) и сортировкой. Метрики из `stat_days` в `stats_today` и `stats_7d`: показы, CTR (`clicks/views`), заказы, DRR (`spend/order_sum` — доля затрат к выручке заказов; пусто, если нет знаменателя). Плюс траты за 7 д / сегодня, окно слива, лимит, маржа, баланс. Клик по строке — intraday (`spend_intraday_snapshots`, нужен свежий `poll_stats`) и график баланса (`poll_budgets`). Если в шапке «статистика устарела», CTR/заказы могут быть пустыми до успешного опроса. Глубина дневного графика — backfill (см. выше).
- **Статус** (`/status`): `coverage` (периоды бюджета и stat_days), `readiness` (burn / аномалии / launch), человекочитаемые ошибки jobs.
- **Бюджетные снимки** копятся с момента работы агента (~5 мин). **Статистика** — окно `stats_poll_window_days`; глубже — **backfill** (`/settings` → «Загрузить историю», `POST /api/backfill/stats`, или **автостарт** при `stats_backfill_auto_on_startup`). Прогресс: `/status` (блок backfill), `GET /api/status` → `backfill`, `GET /api/backfill/stats`. Чанки `stats_backfill_chunk_days`, глубина `stats_backfill_max_days`. При `api_limit` (WB не отдаёт старые даты) — сброс курсора: `POST /api/settings/backfill/reset`. Не перезапускайте контейнер пачкой, пока `backfill.job.state === running`.

Инцидентов может не быть при жёстких порогах (например `burn_share_threshold: 0.45`) — см. `coverage.detection` в `/api/status`.

### Метрики в UI (DRR, CTR, маржа)

В API и `policy.yaml` доли хранятся как число **0–1** (например `target_drr: 0.25` = 25% рекламных расходов от выручки заказов). В React UI те же поля показываются **в процентах** (`frontend/src/format.js`, `fmtRatioPct`): DRR и CTR на `/campaigns`, DRR в карточке burn на `/anomalies`, маржа в `BurnSummary`. Если выручки заказов за день нет (`order_sum_rub = 0`), DRR в API — `null`, в UI — «—» (раньше в burn-пейлоаде могла подставляться доля `1.0` только для внутренней логики детекта).

**DRR** = `SUM(spend_rub) / SUM(order_sum_rub)` за день по `stat_days`. **CTR** = `clicks / views`. Сравнивайте с порогами policy, переводя проценты в долю (24% → 0.24) или наоборот.

## Опрос бюджетов и детект «слива» (v2)

Два потока данных:

| Поток | Интервал (дефолт) | Таблицы | Назначение |
|-------|-------------------|---------|------------|
| `poll_budgets` | 5 мин (`poll_budgets_interval_minutes`) | `budget_snapshots`, `daily_limit_snapshots` | баланс, дневной лимит WB |
| `poll_stats` | 15 мин (`poll_stats_interval_minutes`, в **Настройках**) | `stat_days`, `spend_intraday_snapshots` | накопительные траты за сегодня |

После каждого `poll_budgets`: `run_burn_detection()` (фаза `detect`). Учитываются только кампании со статусом **9** (идут показы).

**Окно слива** (`burn_window_minutes`, по умолчанию 15): разница накопительного `spend_cumulative_rub` в `spend_intraday_snapshots` между снимками статистики. Это не минутная детализация WB API, а дельта дневного агрегата между опросами.

Сигналы инцидента `burn` (любой из):

- траты за окно ≥ `burn_min_spend_window_rub` и ≥ `burn_daily_limit_pct_window` от дневного лимита;
- баланс скоро закончится (`hours_to_empty`);
- всплеск скорости относительно лимита/24;
- плохой DRR / нет заказов при тратах за день;
- маржа ниже `min_margin_ratio` при достаточном покрытии `sku.csv` (`margin_sku_coverage_min`).

Доля кабинета (`burn_share_threshold`) считается по сумме `spend_window` активных кампаний.

Снимки старше 48 ч в `spend_intraday_snapshots` / `daily_limit_snapshots` удаляются автоматически.

Инциденты `burn` требуют свежий `last_budget_poll_at` (< 10 мин) и успешную фазу `detect`. На `/status` в `coverage` — фактические интервалы опроса и окно слива.

Если в `poll_budgets.last_error` SQL на фазе `detect` — смотрите логи и обновите образ (`docker compose up -d --build`).

## Qdrant

Клиент `qdrant-client` ≥ 1.19 использует `query_points` вместо устаревшего `search` — в коде [`qdrant_store.py`](../src/ai_wb/memory/qdrant_store.py) поддержаны оба API. Если в логах было `QdrantClient has no attribute search`, обновите монтированный `src` и перезапустите `ai-wb`.

`docker compose up -d` поднимает Qdrant и агент. Опрос бюджетов раз в 5 минут; полный список кампаний WB — не чаще чем раз в 30 минут (остальные циклы — бюджеты по id из SQLite). Ответ API бюджетов: поле `adverts` в JSON. При `memory.enabled: false` индексация и search отключены. После `docker compose restart qdrant` контейнер `ai-wb` перезапускается через общий `docker compose restart` или `depends_on` при полном `up`.

## CrewAI

Review/launch — несколько шагов LLM на событие (`review_anomaly`, `review_incident`, `launch`). Мониторинг: таблица `crew_runs`, поле `last_crew_run_at` в `/health`.

- Сборка агентов использует **CrewAI `LLM`**, не LangChain `ChatOpenAI` — иначе crew не стартует, аномалии зависают в `open`. См. [llm-crewai.md](llm-crewai.md).
- После деплоя правок в `src/ai_wb`: `docker compose restart ai-wb` (volume с кодом; образ пересобирать не обязательно).
- При старте до 20 открытых аномалий без explanation снова попадают в очередь `anomaly_opened` (bootstrap).
- Очередь flow **однопоточная** — пачка аномалий разбирается по одной.

### Аномалии «Агент анализирует…» без прогресса

1. SQL: `SELECT status, COUNT(*) FROM anomalies GROUP BY status` — много `open`, нет `explained`.
2. `SELECT ok, substr(output_json,1,200) FROM crew_runs ORDER BY id DESC LIMIT 3` — validation `Agent.llm` или ошибка OpenRouter.
3. Логи контейнера: `docker compose logs ai-wb --tail 100`.
4. Убедитесь, что UI смотрит на тот же инстанс (Docker на 8080, а не старый локальный `python -m ai_wb.main`).
5. Лимит **OpenRouter free** (`429 free-models-per-day`, ~50 запросов/день): по умолчанию `anomaly_review_lite: true` и малый bootstrap — для тестов без платных моделей. Если лимит исчерпан, дождитесь сброса; не гоняйте `docker compose restart` на всей пачке аномалий (см. [llm-crewai.md](llm-crewai.md)).

Чеклист аномалий и памяти: [verification.md](verification.md) п. 7.

## Резервная копия

Ежедневно копируйте файл SQLite (см. `deployment.md`).
