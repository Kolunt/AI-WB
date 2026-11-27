# LLM-провайдеры и CrewAI

Chat для crew выбирается по полю `provider` в [`llm.yaml`](../llm.yaml): **gigachat** (по умолчанию для review/launch/draft_copy) или **openrouter**. Эмбеддинги — только OpenRouter.

| Путь | Модуль | Когда |
|------|--------|--------|
| **CrewAI `LLM`** | [`get_crew_llm()`](../src/ai_wb/llm/crew_llm.py) → [`crews/builder.py`](../src/ai_wb/crews/builder.py) | `review_incident`, `review_anomaly`, `launch` |
| **GigaChat** | [`gigachat_chat.py`](../src/ai_wb/llm/gigachat_chat.py), OAuth в [`gigachat_auth.py`](../src/ai_wb/llm/gigachat_auth.py) | `provider: gigachat` — см. [gigachat.md](gigachat.md) |
| **OpenRouter chat** | [`openrouter_chat.py`](../src/ai_wb/llm/openrouter_chat.py) | `provider: openrouter` |
| **HTTP + JSON** | [`openrouter.complete`](../src/ai_wb/llm/openrouter.py) | Прямые вызовы без CrewAI |
| **Эмбеддинги** | [`embeddings.py`](../src/ai_wb/llm/embeddings.py) | маршрут `embed`, probe circuit |

Сборка crew **всегда** идёт через `get_crew_llm(crew.llm_route)`. Имя маршрута (`review`, `launch`, …) задаётся в `agents.yaml` у каждого `crew_id`.

## Почему не LangChain `ChatOpenAI`

В CrewAI 1.15+ поле `Agent.llm` принимает только:

- строку с идентификатором модели, или
- экземпляр **CrewAI** `BaseLLM` (в т.ч. `crewai.llm.LLM` и нативные провайдеры).

Передача `langchain_openai.ChatOpenAI` из `get_chat_llm()` приводит к ошибке валидации **до** `kickoff`. В UI аномалии остаются в статусе `open` («Агент анализирует…»), в `crew_runs` — `ok = 0` и текст вида:

```text
2 validation errors for Agent
llm.str
  Input should be a valid string [type=string_type, input_value=ChatOpenAI(...)]
```

Функция `get_chat_llm()` в репозитории сохранена для совместимости с LangChain (колбэки учёта токенов в `llm_calls`); **в builder она не используется**.

## Как устроен `get_crew_llm`

1. Читается маршрут из `llm.yaml` (+ SQLite override `llm_routes`).
2. Если `provider: gigachat` — OAuth-токен (`GIGACHAT_CREDENTIALS`), `LLM` с `base_url=https://api.giga.chat/v1` и `model` из маршрута.
3. Если `provider: openrouter` — `resolve_openrouter_model()`, `model="openrouter/<slug>"`, `OPENROUTER_API_KEY`, `extra_body` через `build_extra_body()`.

Температура для crew: `0.2`.

Учёт токенов в таблице `llm_calls` для crew сейчас идёт через события CrewAI / ответ API; для не-crew вызовов `complete()` логирование остаётся в `openrouter.py`.

## Маршруты в `llm.yaml`

См. [configuration.md](configuration.md#llmyaml). Кратко:

- `mode: free` → модель `openrouter/free` (дефолт для `review` / `launch`).
- `mode: model` → поле `model: vendor/slug`.
- `mode: auto` → `openrouter/auto` + плагин `auto-router` в `extra_body`.
- `allow_free: false` на маршруте запрещает `mode: free` (как для строгого `review` в тестах).

Суточный потолок трат: `openrouter_daily_cap_usd` в `policy.yaml` — при превышении **любые** LLM-вызовы (включая crew) не выполняются.

## Бесплатный тариф OpenRouter (тесты без платных моделей)

У ключа есть отдельный лимит **~50 запросов/день** на `openrouter/free` (`429 free-models-per-day`). Один полный `review_anomaly` (2 агента + tools + Qdrant) может съесть **10+** запросов; очередь из 15 аномалий и повторный bootstrap при каждом рестарте лимит быстро исчерпывает.

По умолчанию в [`policy.yaml`](../policy.yaml) включено:

| Параметр | Дефолт | Зачем |
|----------|--------|--------|
| `crew.anomaly_review_lite` | `true` | crew `review_anomaly_lite` — один агент, два tool, без `search_similar_cases` |
| `crew.bootstrap_anomaly_explain_limit` | `3` | при старте в очередь не больше N «новых» аномалий |
| `crew.daily_anomaly_explain_limit` | `5` | суточный разбор из `daily_review` |

Bootstrap **не ставит повторно** аномалии, для которых уже есть `crew_runs` с `review_anomaly` / `review_anomaly_lite` и тем же `anomaly_id`.

Полный двухшаговый сценарий с похожими кейсами: `anomaly_review_lite: false` в policy (или override в SQLite). Для ручной проверки одной карточки на `/anomalies` — «Запустить проверку»; не перезапускайте контейнер пачкой, пока не дождётесь `explained`.

После исчерпания дневного free-лимита ждите сброса (заголовок `X-RateLimit-Reset` в ответе 429) — платная модель не обязательна.

## Очередь объяснений аномалий

1. Детект пишет строку в `anomalies` (`status = open`) и ставит событие `anomaly_opened` в flow queue.
2. Handler вызывает `run_review_anomaly` → `build_crew("review_anomaly", …)` → `kickoff`.
3. Успех → `explanations` + `anomalies.status = explained`.
4. При старте приложения [`enqueue_open_anomaly_explains()`](../src/ai_wb/anomalies/bootstrap.py) снова ставит в очередь до **20** открытых аномалий **без** explanation (после рестарта или сбоя).

Воркер flow обрабатывает события **последовательно**; много открытых кейсов — несколько минут до полного разбора.

## Circuit breaker (429 / rate limit)

При **429** или `free-models-per-day` от OpenRouter:

1. **Глобальная пауза** — crew не вызывается (anomaly, incident review, launch). Состояние в `job_meta` (`llm_circuit_*`), видно в `GET /api/status` → `llm_circuit` и в полоске статуса UI.
2. Карточки без explanation попадают в **отложенную очередь** (`llm_circuit_deferred`).
3. Пока пауза активна, job **`openrouter_probe`** (интервал `crew.openrouter_probe_interval_minutes`, по умолчанию **1 мин**) шлёт лёгкий **embedding `ping`** — тот же путь, что тест OpenRouter в настройках.
4. При успешном probe — **снятие паузы** и батч: `enqueue_pending_anomaly_explains` + отложенные id (`crew.openrouter_resume_explain_limit`, по умолчанию 20).

Ручные кнопки «Повторить объяснения» при паузе только накапливают deferred; продолжение — после успешного probe.

## Диагностика

| Симптом | Что проверить |
|---------|----------------|
| Все аномалии «анализирует», нет текста | `SELECT ok, output_json FROM crew_runs ORDER BY id DESC LIMIT 5`. Частая причина: `unknown placeholders … review_anomaly_lite` (старый код) или `ok=0` без повторной очереди — **Повторить объяснения** на `/anomalies` или `POST /api/anomalies/retry-explains` |
| Все аномалии «анализирует», нет текста (LLM) | validation `Agent.llm` → обновить код, `docker compose restart ai-wb` |
| `ok = 0`, ошибка API / 401 | ключ в `.env`, лимит на dashboard OpenRouter, тест в **Настройки → Модели** |
| `ok = 0`, cap | `openrouter_daily_cap_usd`, таблица `llm_calls` за сегодня |
| Долго «анализирует», но `crew_runs` успешные | обновите страницу; смотрите `explanations.anomaly_id` и `anomalies.status` |
| `review_anomaly`, `ok = 0`, `output_json` с `raw_preview` | модель вернула текст, но CrewAI не собрал `ExplanationOut` (обрезанный JSON, неверный `action`) — смените маршрут `review` на `mode: model` или дождитесь сброса лимита |
| `429` / `free-models-per-day` в логах | circuit breaker: пауза + probe раз в мин; дождитесь сброса лимита или credits; `llm_circuit.paused` в `/api/status` |
| После рестарта ничего не двигается | логи: `enqueued N anomaly_opened bootstrap jobs`; очередь flow в одном процессе — убедитесь, что работает контейнер `ai-wb`, а не устаревший `python` на 8080 |

Полезные метки: `last_crew_run_at` в `/health`, события `review_anomaly` / `review` в `crew_runs`.

## Добавление нового crew

1. `llm_route` в `agents.yaml` должен существовать в `llm.yaml`.
2. В [`builder.py`](../src/ai_wb/crews/builder.py) менять фабрику LLM не нужно — уже вызывается `get_crew_llm`.
3. Не подключайте `ChatOpenAI` к `Agent` напрямую; при необходимости LangChain — отдельный код вне CrewAI.

Подробнее: [extending.md](extending.md).
