#!/bin/sh
set -e

mkdir -p /app/data

# GigaChat OAuth (ngw.devices.sberbank.ru) needs Russian trusted CAs — drop *.pem into ./certs on the host.
if [ -z "${SSL_CERT_FILE}" ] && [ -d /app/certs ]; then
  extra=""
  for f in /app/certs/*.pem; do
    [ -f "$f" ] || continue
    extra="${extra} ${f}"
  done
  if [ -n "${extra}" ]; then
    bundle=/app/data/ca-bundle.pem
    # Host-mounted .pem may be CRLF (Windows); strip \r for OpenSSL.
    { cat /etc/ssl/certs/ca-certificates.crt ${extra}; } | sed 's/\r$//' > "${bundle}"
    export SSL_CERT_FILE="${bundle}"
    export REQUESTS_CA_BUNDLE="${bundle}"
    echo "TLS: merged system CA + /app/certs/*.pem -> ${bundle}"
  fi
fi

if [ ! -f /app/data/sku.csv ] && [ -f /defaults/sku.csv.example ]; then
  cp /defaults/sku.csv.example /app/data/sku.csv
fi

if [ -n "${QDRANT_URL}" ]; then
  qhost="${QDRANT_URL#http://}"
  qhost="${qhost#https://}"
  qhost="${qhost%%/*}"
  qport="${qhost##*:}"
  qhost="${qhost%%:*}"
  if [ -z "${qport}" ] || [ "${qport}" = "${qhost}" ]; then
    qport=6333
  fi
  echo "Waiting for Qdrant at ${qhost}:${qport}..."
  for _ in $(seq 1 45); do
    if curl -sf "http://${qhost}:${qport}/readyz" >/dev/null 2>&1; then
      echo "Qdrant is ready."
      break
    fi
    sleep 2
  done
fi

exec python -m ai_wb.main
