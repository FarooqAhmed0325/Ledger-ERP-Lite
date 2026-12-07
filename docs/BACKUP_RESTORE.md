# Backup and restore

Back up the database, private media and the exact application/MFA keys together. Keep an encrypted off-server copy and test recovery before real financial use. The scripts in `deploy/` were retained and adapted for MySQL/MariaDB clients; a complete backup/restore drill was not executed for this migration.

## Encrypted backup

The Linux helpers require Bash, an appropriate MySQL or MariaDB client, `age`, gzip, tar, sha256sum and Python 3.12+ for safe restore extraction. Use a dedicated backup account with the required read/show-view/trigger permissions. Keep the database private and use verified TLS for remote connections.

Set these environment variables securely without committing/logging them:

- `BACKUP_DIR`: destination directory.
- `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`, and optional `MYSQL_HOST`/`MYSQL_PORT`: backup connection values, corresponding to application `DB_*` settings.
- `PRIVATE_MEDIA_ROOT`: the actual private upload directory or mounted volume location.
- `BACKUP_RECIPIENTS_FILE`: an age public recipient file. Keep the private identity offline.
- Optional `MYSQL_DUMP_BIN`: full path/name of `mysqldump` or `mariadb-dump`.

Run `bash deploy/backup.sh`. It publishes a timestamped directory only after both encrypted database and media archives finish and checksums are written. Copy the whole resulting directory off-server. Application keys are not automatically copied by this script; back them up through your secret-management system.

## Recovery drill

1. Create an empty, isolated recovery database and empty private media directory. Never restore over the live database.
2. Set the matching `MYSQL_*` variables, `RESTORE_DIR`, `PRIVATE_MEDIA_ROOT`, and `BACKUP_IDENTITY_FILE`. Optional `MYSQL_CLIENT_BIN` selects `mysql` or `mariadb`.
3. Run `bash deploy/restore.sh`; review the destination and enter `RESTORE` when asked. Checksums and authenticated decryption are verified before applying SQL or extracting media.
4. Restore the matching code release and original secrets. Run `backend/manage.py check`, migration checks, tenant login, PDF/attachment downloads and financial reconciliation.
5. Compare document counts, trial balance, stock quantities/values and sample files to the original. Only switch traffic after recovery is verified.

The scripts do not snapshot live Docker volumes by name automatically. Run the correct client with private-network connectivity and mount/access the private-media volume, or use your database provider's backup tooling. Set retention and recovery objectives based on a measured drill. Never delete all previous backups merely because a new job reports success.
