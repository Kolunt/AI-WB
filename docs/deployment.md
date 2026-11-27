# Деплой



## Docker (рекомендуется)



Стек: **ai-wb** + **Qdrant** в одном `docker compose`. Перезапуск `docker compose restart` поднимает агент и память согласованно.



```bash

cp .env.example .env

# Заполните WB_TOKEN, OPENROUTER_API_KEY и при необходимости SMTP_*



docker compose up -d --build

```



- UI (React SPA, собирается в образе): http://127.0.0.1:8080 — разделы **Кампании**, **Статус**
- В `docker-compose.yml` смонтирован `./src/ai_wb` в пакет в контейнере — после `npm run build` достаточно `docker compose restart ai-wb` (без полного rebuild), если Docker отвечает.
- Если `docker compose` зависает на `Stopping`, перезапустите Docker Desktop, затем `docker rm -f ai-wb-ai-wb-1 && docker compose up -d`.

- JSON: `GET /health`, `GET /api/status`

- Данные SQLite: каталог `./data` на хосте (volume)

- Qdrant: volume `qdrant_data`

- Конфиг: `policy.yaml`, `llm.yaml` смонтированы read-only; правки — на хосте, затем `docker compose restart ai-wb`

- **Место на диске и автоочистка** (build cache, сжатие `docker_data.vhdx`, планировщик): [docker-maintenance.md](docker-maintenance.md)



Полезные команды:



```bash

docker compose logs -f ai-wb

docker compose restart

docker compose down

```



В `.env` для Docker задайте `QDRANT_URL=http://qdrant:6333` (в `docker-compose.yml` уже переопределено для сервиса `ai-wb`). На хосте для отладки Qdrant UI: http://127.0.0.1:6333/dashboard .



Порт **6333** не открывайте в интернет без необходимости; UI агента — через Tailscale/VPN или reverse proxy с auth.



## Без Docker (разработка)



```bash

docker compose up -d qdrant   # только память, опционально

$env:PYTHONPATH="src"       # Windows

python -m ai_wb.main

```



## VPS без Docker для агента



- 2 vCPU, 4 GB RAM, Ubuntu 22.04+

- systemd: [`deploy/ai-wb.service`](../deploy/ai-wb.service)

- Backup: `data/ai_wb.sqlite` и volume `qdrant_data`


