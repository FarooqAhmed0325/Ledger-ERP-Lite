# Version 2.0 — Next.js migration

- Replaced the Django HTML interface with Next.js 16.4.2, React and TypeScript screens.
- Added an explicit JSON contract and same-origin authenticated proxy while preserving Django accounting/validation services and migrations.
- Organized frontend, backend, database, storage, scripts, deployment and documentation.
- Added repeatable Windows/Linux/macOS local setup, generated unique keys, local SQLite defaults and separate production-engine requirements.
- Updated Django to 5.2.18, added proxy trust verification, sensitive-operation throttling, API field allowlists, JSON errors, image pixel limits and safer file errors.
- Added real PDF exports to reports alongside existing document/statement PDFs and CSV exports.
- Added independent production service images, persistent data, readiness/liveness checks, HTTPS gateway configuration and documented scaling limits.
- Added API/security regression coverage and supplied desktop/mobile Playwright tests.
- Removed old templates, static scripts/styles, outdated screenshots and obsolete deployment launchers from the release.

Existing installations must follow `docs/MIGRATION.md`; no live customer data or server was modified during this task. See `QA_REPORT.md` for verified results and environmental limitations.
