# Database

`local.sqlite3` is created by setup for single-machine testing and is excluded from the release. Production startup rejects SQLite.

Use MySQL 8+ or MariaDB 10.11+ for real multi-user accounting. The included Docker Compose configuration provisions MariaDB 11.4 with persistent volumes and an application account. The database has no public port.

Versioned schema migrations remain in `backend/erp/migrations/` because Django discovers them with the app; moving them here would break migration history. `init_db.sql` is an optional manually reviewed SQL setup reference for an external MySQL installation.

Existing users must preserve their existing database and keys; see `docs/MIGRATION.md`. Do not delete a Docker database volume to update the application. SQLite testing is not a substitute for production-engine concurrency testing.
