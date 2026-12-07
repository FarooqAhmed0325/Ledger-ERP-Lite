# Validation report — Next.js migration

Validation and release packaging performed 18 October 2026.

## Result

The source is prepared for local setup/testing, with successful backend, production-build and live HTTP validation. Deployment definitions are included. This is not a declaration of completed production acceptance, independent penetration testing, zero vulnerabilities or guaranteed uptime.

| Check | Observed result |
| --- | --- |
| Backend regression/security suite | **72 passed**, **57 subtests passed**, **3 skipped** |
| Next.js optimized build and TypeScript | Passed with Next.js **16.4.2** |
| Live Next.js → Django integration | **71 checks passed** on localhost |
| React screen rendering against live API payloads | **43 screens rendered**; stored HTML/XSS text escaped |
| Frontend dependency audit | **0 known vulnerabilities** reported by npm audit |
| Backend runtime dependency audit | **No known vulnerabilities** reported by pip-audit |
| Django production configuration check | `check --deploy --fail-level WARNING` passed |
| Unsafe production configuration checks | SQLite, DEBUG=true, weak secret and short proxy token rejected |
| Setup/migrations | Linux local setup, migrations and frontend build succeeded |
| Backup/restore helper syntax | Bash syntax checks passed |
| ZIP | Manifest, excluded-data checks and CRC integrity verified when packaged |

Duplicate imported test-class discovery was removed during cleanup; the final backend count above counts the final suite rather than earlier intermediate runs.

## Live behaviors checked

- Next.js response, matching CSP script nonce and downloadable JS chunks.
- Login via `localhost:3000` and `127.0.0.1:3000`; HTTP-only session cookie forwarding.
- Dashboard; sales/purchases; inventory; master records; accounting; all report types; approvals; team; audit; settings; security; notifications; help; search; document editors; imports; reconciliation.
- Rejection of missing CSRF tokens and an untrusted Origin.
- Real PDF and CSV download bytes through the Next.js proxy.
- Creating a quotation draft, correct decimal total, posting and persistent posted status.
- Rejection of an HTML upload; PDF attachment upload and authorized download.
- Company switching with cross-company record denial.
- Logout and subsequent authentication requirement.

## Backend/security coverage

The retained suite exercises document chains, stock updates, balanced journals, returns, credit allocation, historical aging, reversal behavior, tax snapshots, approvals, stale-edit protection, duplicate posting keys, cross-tenant access, location restrictions, auditor permissions, last-owner protection, unauthorized grants, private attachments, MFA replay/recovery, throttling, safe CSV exports and audited support access.

New tests verify the JSON contracts for 57 routes, exclusion of credential/storage secrets, non-reflection of submitted passwords, CSRF origin enforcement, JSON errors, sensitive-account throttling, password/MFA gates, forged proxy-header rejection, signed proxy address handling and real report downloads.

## Not executed / remaining acceptance checks

1. **Full desktop/mobile browser automation and visual inspection:** Chrome could not start because this execution environment denied required Unix socket creation (`Operation not permitted`). The 43 React render checks are not a replacement for a real browser run. Playwright tests are included in `frontend/tests/`.
2. **Three database concurrency tests:** SQLite correctly skips row-lock race cases. A local MariaDB instance was prepared, but startup was blocked by the same Unix socket restriction. Run `ConcurrentPostingTests` against a dedicated MySQL/MariaDB staging database to verify duplicate-post protection, oversell prevention and concurrent numbering on your target infrastructure.
3. **Docker/HTTPS deployment:** Docker was unavailable here. Container builds/startup, certificate/domain configuration, public host behavior and secure-cookie behavior over real TLS remain to be checked on staging.
4. **Windows execution:** Batch launchers and cross-platform Python paths were reviewed; they were not run on a Windows host.
5. **Load, high availability, backups and independent penetration testing:** no performance SLA, failover certification, complete restore drill or external penetration-test result is claimed.

## Release hygiene

The final ZIP excludes runtime secrets, local databases, temporary credentials, uploaded test files, dependency folders, build output, logs, caches and old frontend assets. It includes source code, lockfiles, migration history, setup scripts, production definitions, accounting documentation, tests and this report. No existing live database or server was changed.
