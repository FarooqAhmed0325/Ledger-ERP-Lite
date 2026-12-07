# Ledger ERP Lite 2.0 — Next.js + Django

Start with **README_FIRST.md**. The product now uses Next.js App Router, React and TypeScript for every browser screen. Django serves authenticated JSON and downloadable files. Its existing accounting services, tenant model, transaction boundaries and schema history are retained.

## Repository layout

| Folder | Responsibility |
| --- | --- |
| `frontend/` | Next.js app, React screens, same-origin API proxy, TypeScript types, Playwright tests and locked npm dependencies |
| `backend/` | Django settings, API presentation, validation, authentication, permissions, accounting services and tests |
| `database/` | Local SQLite location and external MySQL setup reference |
| `storage/` | Private attachments/logos; never publicly served |
| `scripts/` | Cross-platform setup, process launcher and test command |
| `deploy/` | Separate container builds, Compose, HTTPS gateway, Gunicorn and backup/restore helpers |
| `docs/` | Migration, architecture, security, accounting rules, deployment and troubleshooting |

Django migrations remain under `backend/erp/migrations/` so existing migration history continues to work. PDF fonts are under `backend/assets/fonts/`. The old HTML templates and standalone frontend CSS/JavaScript are removed; component styles are in TypeScript/JSX.

## Features

Sales and purchase document chains; inventory and warehouse movements; receipts, payments, credit allocation and bank reconciliation; double-entry journals; financial and operational reports; CSV/PDF exports; private attachments; CSV preview/commit imports; configurable company information; role and location access; approvals and audit history; multi-company workspaces; password and TOTP/recovery flows.

The backend remains the authority for totals and permissions. React does not execute raw user HTML. Sessions use HTTP-only cookies with CSRF protection. Production requires HTTPS and MySQL/MariaDB. See `docs/SECURITY.md` for the implemented controls and limits.

## Testing

- Backend: `python scripts/test_local.py`.
- Frontend types/build: in `frontend`, run `npm run typecheck` and `npm run build`.
- Desktop/mobile browser tests: see `docs/TESTING.md`.
- Dependency audits: `npm audit` in `frontend`; `.venv` Python `-m pip_audit -r backend/requirements.txt`.

See `QA_REPORT.md` for this delivery's measured results. This release is not a claim of being unhackable or load-certified. Validate the target deployment and backups before using real financial data.
