# GigaChat в AI-WB

Chat-маршруты CrewAI (`review`, `launch`, `draft_copy` в [`llm.yaml`](../llm.yaml)) по умолчанию используют **GigaChat** (`provider: gigachat`). **Эмбеддинги** (Qdrant, circuit probe) остаются на **OpenRouter** — ключ `OPENROUTER_API_KEY` всё ещё нужен.

## 1. Ключ авторизации

1. Создайте проект GigaChat API на [developers.sber.ru](https://developers.sber.ru) (физлицо).
2. Скопируйте **Authorization Key** из кабинета (строка Base64, не Client ID / Client Secret в виде UUID).
3. В `.env`: `GIGACHAT_CREDENTIALS=<Authorization Key>`, `GIGACHAT_SCOPE=GIGACHAT_API_PERS` (для OAuth используется схема `Basic`).
4. Перезапустите агент: `docker compose restart ai-wb`.

Проверка: **Настройки → Подключения → Проверить GigaChat** (`POST /api/settings/test/gigachat`).

## 2. Модели в llm.yaml

Пример:

```yaml
review:
  provider: gigachat
  mode: model
  model: GigaChat
launch:
  provider: gigachat
  model: GigaChat-Pro
```

Поле `mode: free|auto` для `provider: gigachat` не используется. Имена моделей сверьте с кабинетом.

## 3. TLS и сертификаты

Запросы идут на `ngw.devices.sberbank.ru` (OAuth) и `api.giga.chat` (chat). На Linux/Docker при ошибках SSL:

- Убедитесь, что установлен пакет `ca-certificates` (в образе AI-WB он есть).
- **Docker (рекомендуется):** скачайте корневые УЦ с [gosuslugi.ru/crt](https://www.gosuslugi.ru/crt), положите `.pem` в каталог [`certs/`](../certs/) в корне репозитория, затем `docker compose up -d --force-recreate ai-wb`. Entrypoint склеит системные CA и `certs/*.pem` в `/app/data/ca-bundle.pem` — подробнее в [`certs/README.md`](../certs/README.md).
- Вручную: `SSL_CERT_FILE` / `REQUESTS_CA_BUNDLE` в `.env` (путь **внутри контейнера**, например `/app/certs/gigachat-ca.pem`) — имеют приоритет над автосборкой.

На Windows без Docker — импорт CA в систему или `SSL_CERT_FILE` для процесса Python.

## 4. Circuit breaker

При 429 от GigaChat срабатывает тот же `llm_circuit`, что и для OpenRouter. Job `openrouter_probe` по-прежнему пингует **embeddings OpenRouter** — при паузе из-за GigaChat probe может снять паузу, если embed доступен.

## 5. Переключение обратно на OpenRouter

В `llm.yaml` для маршрута:

```yaml
review:
  provider: openrouter
  mode: free
  allow_free: true
```

Сохраните override через UI или правьте файл; `DELETE /api/settings/llm` сбрасывает SQLite override.

## Troubleshooting

| Симптом | Действие |
|---------|----------|
| `GIGACHAT_CREDENTIALS not configured` | ключ в `.env` + restart |
| OAuth 401 | проверьте ключ и scope |
| TLS / certificate verify failed | CA, см. раздел 3 |
| Crew `ok=0`, нет JSON | смените модель на Pro/Max; держите `anomaly_review_lite: true` |
| Embed test падает | отдельно настройте `OPENROUTER_API_KEY` |
