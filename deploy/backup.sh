#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
: "${BACKUP_DIR:?Set BACKUP_DIR}"
: "${MYSQL_DATABASE:?Set MYSQL_DATABASE}"
: "${MYSQL_USER:?Set MYSQL_USER}"
: "${MYSQL_PASSWORD:?Set MYSQL_PASSWORD}"
: "${PRIVATE_MEDIA_ROOT:?Set PRIVATE_MEDIA_ROOT}"
: "${BACKUP_RECIPIENTS_FILE:?Set the age public recipients file}"
[[ "$MYSQL_DATABASE" =~ ^[a-zA-Z0-9_]+$ ]] || { echo "Invalid database name."; exit 2; }
[[ -s "$BACKUP_RECIPIENTS_FILE" && -d "$PRIVATE_MEDIA_ROOT" ]] || { echo "Recipients or media directory missing."; exit 2; }
MYSQL_DUMP_BIN="${MYSQL_DUMP_BIN:-mysqldump}"
command -v "$MYSQL_DUMP_BIN" >/dev/null
command -v age >/dev/null
mkdir -p "$BACKUP_DIR"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
target="$BACKUP_DIR/ledger-${stamp}-${MYSQL_DATABASE}"
[[ ! -e "$target" ]] || { echo "Backup already exists for this second."; exit 2; }
temp="$(mktemp -d "$BACKUP_DIR/.ledger-backup-XXXXXXXX")"
trap 'rm -rf -- "$temp"; unset MYSQL_PWD' EXIT
export MYSQL_PWD="$MYSQL_PASSWORD"
encrypt() {
  age --encrypt --recipients-file "$BACKUP_RECIPIENTS_FILE" --output "$1"
}
gtid_options=()
dump_help="$("$MYSQL_DUMP_BIN" --help 2>/dev/null)"
if [[ "$dump_help" == *set-gtid-purged* ]]; then gtid_options=(--set-gtid-purged=OFF); fi
"$MYSQL_DUMP_BIN" --single-transaction --quick --no-tablespaces "${gtid_options[@]}" \
  --triggers --hex-blob --default-character-set=utf8mb4 \
  -h "${MYSQL_HOST:-127.0.0.1}" -P "${MYSQL_PORT:-3306}" \
  -u "$MYSQL_USER" "$MYSQL_DATABASE" | gzip -9 | encrypt "$temp/database.sql.gz.age"
unset MYSQL_PWD
tar -C "$PRIVATE_MEDIA_ROOT" -czf - . | encrypt "$temp/private-media.tar.gz.age"
(cd "$temp" && sha256sum database.sql.gz.age private-media.tar.gz.age > SHA256SUMS)
mv -- "$temp" "$target"
trap - EXIT
echo "Encrypted backup completed: $target"
echo "Copy this complete directory off-server; verify a restore before applying retention."
