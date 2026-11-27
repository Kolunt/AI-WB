# Сертификаты для GigaChat (Docker)

OAuth GigaChat ходит на `ngw.devices.sberbank.ru` с цепочкой **российских УЦ**. В образе Debian их нет — без них «Проверить GigaChat» падает с `OAuth TLS failed`.

## Шаги

1. Скачайте корневые сертификаты Минцифры (архив `.pem` / `.cer`):  
   https://www.gosuslugi.ru/crt

2. Положите **файлы `.pem`** в эту папку (`certs/`), например (можно скопировать `.cer` с gosuslugi — это тот же PEM):
   - `russian_trusted_root_ca.pem`
   - `russian_trusted_sub_ca.pem`  
   (имена могут отличаться — главное расширение `.pem`)

3. Пересоздайте контейнер:

   ```bash
   docker compose up -d --force-recreate ai-wb
   ```

4. В логах `ai-wb` должна быть строка:  
   `TLS: merged system CA + /app/certs/*.pem -> /app/data/ca-bundle.pem`

5. **Настройки → Подключения → Проверить GigaChat**.

Файлы должны быть в **Unix (LF)** и с переводом строки после `-----END CERTIFICATE-----` — иначе OpenSSL в контейнере выдаёт `PEM lib` / `bad end line`.

При старте entrypoint **склеивает** системные CA из образа и все `certs/*.pem`. Переменные `SSL_CERT_FILE` / `REQUESTS_CA_BUNDLE` в `.env` имеют приоритет, если заданы вручную.

`.pem` в git не коммитятся (см. `.gitignore`).
