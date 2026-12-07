#!/usr/bin/env bash
set -Eeuo pipefail

: "${BACKUP_ENCRYPTION_PASSPHRASE:?Set BACKUP_ENCRYPTION_PASSPHRASE in the protected restore environment}"
: "${POSTGRES_DB:?Set POSTGRES_DB}"
: "${POSTGRES_USER:?Set POSTGRES_USER}"

if [ "$#" -ne 1 ] || [ ! -f "$1" ]; then
  printf 'Usage: BACKUP_ENCRYPTION_PASSPHRASE=... %s <backup.sql.gz.gpg>\n' "$0" >&2
  exit 2
fi

printf 'WARNING: this replaces the current %s database. Type RESTORE to continue: ' "$POSTGRES_DB" >&2
read -r confirmation
if [ "$confirmation" != "RESTORE" ]; then
  printf 'Restore cancelled.\n' >&2
  exit 1
fi

gpg --batch --pinentry-mode loopback --decrypt --passphrase-fd 3 "$1" 3<<<"$BACKUP_ENCRYPTION_PASSPHRASE" \
  | gunzip \
  | docker compose exec -T db psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" "$POSTGRES_DB"
printf 'Restore completed from %s\n' "$1"
