#!/usr/bin/env bash
set -euo pipefail

SITE_URL="${SITE_URL:-http://127.0.0.1:8080}"
LOGIN_URL="${SITE_URL%/}/login/"

echo "[smoke] checking ${LOGIN_URL}"
for attempt in $(seq 1 30); do
    if curl --fail --silent --show-error --location --max-time 5 "${LOGIN_URL}" >/dev/null; then
        echo "[smoke] site responded on attempt ${attempt}"
        break
    fi
    if [[ "${attempt}" == "30" ]]; then
        echo "[smoke] site did not become ready" >&2
        exit 1
    fi
    sleep 2
done

if command -v docker >/dev/null 2>&1 && [[ -f compose.yaml ]]; then
    echo "[smoke] checking Compose service state"
    docker compose -f compose.yaml ps
fi

if [[ -n "${PROMETHEUS_URL:-}" ]]; then
    echo "[smoke] checking Prometheus readiness"
    curl --fail --silent --show-error "${PROMETHEUS_URL%/}/-/ready" >/dev/null
fi

if [[ -n "${GRAFANA_URL:-}" ]]; then
    echo "[smoke] checking Grafana health"
    curl --fail --silent --show-error "${GRAFANA_URL%/}/api/health" >/dev/null
fi

echo "[smoke] all checks passed"
