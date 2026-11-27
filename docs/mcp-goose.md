# Goose

Goose подключается к HTTP API агента (не к токену WB).

1. Поднимите агент на сервере с Tailscale.
2. В Goose добавьте расширение Streamable HTTP или вызывайте инструменты через `POST /mcp/call`.
3. Список инструментов: `GET /mcp/tools`.

Запись в кабинет: только tools `confirm_*` с `confirmed: true`.

Чтение памяти: `search_similar_cases` с `query` и опционально `advert_id`.

Пример тела:

```json
{"name": "list_incidents", "arguments": {}}
```
