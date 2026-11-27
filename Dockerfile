FROM node:22-bookworm-slim AS frontend

WORKDIR /app

COPY frontend ./frontend

WORKDIR /app/frontend

RUN npm install && npm run build



FROM python:3.12-slim-bookworm



WORKDIR /app



RUN apt-get update \

    && apt-get install -y --no-install-recommends curl ca-certificates \

    && rm -rf /var/lib/apt/lists/*



COPY pyproject.toml README.md ./

COPY src ./src

COPY policy.yaml llm.yaml agents.yaml ./



RUN pip install --no-cache-dir .



COPY --from=frontend /app/src/ai_wb/api/static/spa /usr/local/lib/python3.12/site-packages/ai_wb/api/static/spa
COPY --from=frontend /app/src/ai_wb/api/static/spa ./src/ai_wb/api/static/spa



COPY data/sku.csv.example /defaults/sku.csv.example

COPY docker/entrypoint.sh /entrypoint.sh

RUN sed -i 's/\r$//' /entrypoint.sh && chmod +x /entrypoint.sh



ENV PYTHONUNBUFFERED=1 \

    APP_HOST=0.0.0.0 \

    APP_PORT=8080 \

    DATABASE_PATH=./data/ai_wb.sqlite \

    POLICY_PATH=./policy.yaml \

    LLM_ROUTES_PATH=./llm.yaml \

    SKU_CSV_PATH=./data/sku.csv \

    QDRANT_URL=http://qdrant:6333



EXPOSE 8080



HEALTHCHECK --interval=30s --timeout=10s --start-period=90s --retries=3 \

    CMD curl -f http://127.0.0.1:8080/health || exit 1



ENTRYPOINT ["/entrypoint.sh"]

