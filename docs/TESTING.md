# Tests

See `QA_REPORT.md` for what was actually run for this delivery.

## Backend regression and security tests

After setup, run `python scripts/test_local.py`. The suite uses a separate test database. It covers posting, tax snapshots, returns/reversals, stock constraints, allocations, aging, approvals, stale edits, tenant/location/role boundaries, MFA replay/recovery, uploads, CSRF, proxy trust, JSON schema/secret exclusion and exports.

SQLite skips the three `ConcurrentPostingTests` because it has no `SELECT FOR UPDATE`. To run them, configure a dedicated MySQL/MariaDB test database using `DB_ENGINE=mysql`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` and `TEST_DB_NAME`. Install `backend/requirements-mysql.txt` and grant the test user permission to create/drop only the dedicated test database. Run the suite from `backend/`. Never point the test database name at the production schema.

## Frontend build

Inside `frontend/`:

```bash
npm ci
npm run typecheck
npm run build
npm audit
```

## Live HTTP smoke test

With backend development dependencies installed and the frontend built, stop any app processes using ports 3000/8000, then run:

```bash
.venv/bin/python tests/http_smoke.py
```

On Windows use `.venv\Scripts\python.exe tests\http_smoke.py`. This creates an isolated temporary SQLite database, a randomly credentialed demo owner and private temporary upload storage, starts both services, checks 71 live HTTP behaviors and stops them. It does not use your normal application database or account passwords. This validates HTTP integration, not browser interaction.

## Desktop and mobile browser tests

Start the app with an isolated demo owner whose password is already changed and whose local account does not require MFA. The browser tests create/post a quotation, so use demo data only. Set environment variables `LEDGER_TEST_EMAIL`, `LEDGER_TEST_PASSWORD` and optionally `LEDGER_TEST_URL` (default `http://localhost:3000`). Then, in `frontend/`:

```bash
npx playwright install chromium
npm run test:e2e
```

The suite runs both desktop and mobile layouts, navigates core screens, creates/edits/posts a quotation and downloads a report. It fails explicitly if credentials are missing. Trace files can contain private data; keep them out of shared archives. These tests were supplied but could not run in the delivery sandbox because Chrome's required Unix socket creation was denied.

## Deployment checks still required

Build/start the containers, validate real TLS and secure cookies, run `manage.py check --deploy`, run row-lock concurrency tests using the target database engine, test restoration from encrypted backups, and measure expected concurrent users/export size on staging. Windows launchers were inspected but not executed on a Windows host.
