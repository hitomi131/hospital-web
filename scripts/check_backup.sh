#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${1:-backups}"
LATEST_BACKUP="$(find "${BACKUP_DIR}" -maxdepth 1 -type f -name '*.sql.gz' -printf '%T@ %p\n' 2>/dev/null | sort -nr | head -n 1 | cut -d' ' -f2-)"

if [[ -z "${LATEST_BACKUP}" || ! -f "${LATEST_BACKUP}" ]]; then
    echo "[backup] no .sql.gz backup found in ${BACKUP_DIR}" >&2
    exit 1
fi

gzip -t "${LATEST_BACKUP}"
echo "[backup] valid archive: ${LATEST_BACKUP}"
ls -lh "${LATEST_BACKUP}"
