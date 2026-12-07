#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
: "${MYSQL_DATABASE:?Set the EMPTY target database}"
: "${MYSQL_USER:?Set MYSQL_USER}"
: "${MYSQL_PASSWORD:?Set MYSQL_PASSWORD}"
: "${RESTORE_DIR:?Set the backup directory}"
: "${PRIVATE_MEDIA_ROOT:?Set an EMPTY private media directory}"
: "${BACKUP_IDENTITY_FILE:?Set the protected age recovery identity}"
[[ "$MYSQL_DATABASE" =~ ^[a-zA-Z0-9_]+$ ]] || { echo "Invalid database name."; exit 2; }
(cd "$RESTORE_DIR" && sha256sum -c SHA256SUMS)
mkdir -p "$PRIVATE_MEDIA_ROOT"
[[ -z "$(find "$PRIVATE_MEDIA_ROOT" -mindepth 1 -maxdepth 1 -print -quit)" ]] || { echo "Media target is not empty."; exit 2; }
export MYSQL_PWD="$MYSQL_PASSWORD"
MYSQL_CLIENT_BIN="${MYSQL_CLIENT_BIN:-mysql}"
command -v "$MYSQL_CLIENT_BIN" >/dev/null
mysql_args=(-h "${MYSQL_HOST:-127.0.0.1}" -P "${MYSQL_PORT:-3306}" -u "$MYSQL_USER" "$MYSQL_DATABASE")
count="$("$MYSQL_CLIENT_BIN" "${mysql_args[@]}" --batch --skip-column-names --execute='SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE()')"
[[ "$count" == 0 ]] || { echo "Database target is not empty; create a new recovery database."; exit 2; }
temp="$(mktemp -d)"
trap 'rm -rf -- "$temp"; unset MYSQL_PWD' EXIT
decrypt() {
  age --decrypt --identity "$BACKUP_IDENTITY_FILE" --output "$2" "$1"
}
# Authenticate the entire encrypted stream before executing SQL or extracting files.
decrypt "$RESTORE_DIR/database.sql.gz.age" "$temp/database.sql.gz"
decrypt "$RESTORE_DIR/private-media.tar.gz.age" "$temp/private-media.tar.gz"
gzip -t "$temp/database.sql.gz"
tar -tzf "$temp/private-media.tar.gz" >/dev/null
echo "Restore will populate empty database $MYSQL_DATABASE and $PRIVATE_MEDIA_ROOT."
read -r -p "Type RESTORE to continue: " confirm
[[ "$confirm" == RESTORE ]] || { echo "Restore cancelled."; exit 2; }
gzip -dc "$temp/database.sql.gz" | "$MYSQL_CLIENT_BIN" --binary-mode "${mysql_args[@]}"
unset MYSQL_PWD
"${PYTHON_BIN:-python3}" -c 'import sys,tarfile; t=tarfile.open(sys.argv[1]); t.extractall(sys.argv[2],filter="data")' \
  "$temp/private-media.tar.gz" "$PRIVATE_MEDIA_ROOT"
echo "Restore completed. Compare trial balance and uploads before changing the service configuration."
