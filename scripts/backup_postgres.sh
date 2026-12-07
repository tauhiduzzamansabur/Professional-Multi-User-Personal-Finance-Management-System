#!/usr/bin/env bash
set -Eeuo pipefail

: "${BACKUP_ENCRYPTION_PASSPHRASE:?Set BACKUP_ENCRYPTION_PASSPHRASE in the protected backup environment}"
: "${POSTGRES_DB:?Set POSTGRES_DB}"
: "${POSTGRES_USER:?Set POSTGRES_USER}"

backup_dir="${BACKUP_DIR:-./backups}"
retention_days="${BACKUP_RETENTION_DAYS:-30}"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$backup_dir"
output="$backup_dir/${POSTGRES_DB}-${timestamp}.sql.gz.gpg"
temporary="$output.partial"
trap 'rm -f "$temporary"' EXIT

docker compose exec -T db pg_dump --no-owner --no-acl -U "$POSTGRES_USER" "$POSTGRES_DB" \
  | gzip -9 \
  | gpg --batch --yes --pinentry-mode loopback --symmetric --cipher-algo AES256 \
      --passphrase-fd 3 --output "$temporary" 3<<<"$BACKUP_ENCRYPTION_PASSPHRASE"
mv "$temporary" "$output"
find "$backup_dir" -type f -name "${POSTGRES_DB}-*.sql.gz.gpg" -mtime "+$retention_days" -delete
printf 'Encrypted database backup written: %s\n' "$output"
