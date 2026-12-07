# Security review and controls

## Implemented and retained

- Django 5.2.18 and Next.js 16.4.2 pinned with locked frontend dependencies. Release dependency audits found no known vulnerabilities in the checked dependency set; this is a point-in-time result, not a guarantee against undisclosed issues.
- Argon2 password hashing, minimum 12-character password validation, no default administrator password and unique generated secrets.
- HTTP-only session cookies, SameSite=Lax, CSRF tokens for mutations and explicit trusted origins. Local testing uses one browser origin through Next.js. No wildcard CORS or CSRF exemption was introduced.
- Production fails closed for weak/missing secrets, missing MFA encryption key, wildcard/default host configuration, HTTP base URL, root/blank DB credentials or SQLite.
- TOTP with replay protection, one-use hashed recovery codes and mandatory privileged-role MFA in production.
- Database-backed login/MFA throttling and a separate limit on sensitive account changes. Nginx adds request-rate and body limits. Only signed internal proxy metadata is trusted.
- Explicit tenant and location scoping, server-side role checks and a new restriction on company-wide audit history for location-restricted members. Cross-company record/download tests are retained.
- Django ORM parameterization and server-side form/service validation. No unsafe dynamic SQL or user-controlled shell execution was introduced.
- React escapes business text. No `dangerouslySetInnerHTML`/template injection is used. Browser CSP uses script nonces; `unsafe-eval` is allowed only by the development CSP. Inline styles remain permitted for React/component styling.
- Explicit API field allowlists exclude hashes, MFA ciphertext/recovery hashes, internal storage names and unit-cost internals from document lines. Error responses are JSON and private pages are not cached.
- PDF/PNG/JPEG attachments only; size limits, basic PDF structure checks, image format/pixel checks and image re-encoding. Files are stored under randomized names outside public paths and downloaded with authentication as attachments. CSV exports retain spreadsheet-formula injection protection.
- Financial posting remains transactional, posted history is immutable, approval/reversal checks are preserved and posting keys prevent duplicate posting. Frontend buttons are disabled while a request is pending; stale edit versions are rejected server-side.

## Remaining operational responsibilities

This was an application review and regression exercise, not an independent penetration test or guarantee against hacking. Antivirus scanning/content-disarm for uploaded PDFs is not implemented. Treat downloaded attachments as untrusted. Browser-in-the-loop tests, production-engine concurrency tests, container launch/TLS checks and load testing must be completed on your machine/staging because the available runtime could not execute them.

Use HTTPS, private database networking, non-root processes, least-privilege runtime DB grants, monitored backups and a patching process. The frontend proxy must stay behind the supplied gateway whenever `TRUST_PROXY=true`; do not publish its internal port directly. Keep deployment secrets and private keys out of source control and the ZIP.

Run `python manage.py cleanup_security` daily and review logs. Never rotate `MFA_ENCRYPTION_KEY` casually: existing encrypted authenticator secrets need an explicit migration/reset plan. Preserve the original key during this upgrade.

## Dependency references checked

- https://www.djangoproject.com/weblog/2026/oct/06/security-releases/
- https://nextjs.org/blog/nextjs-security-update-october-14-2026

The latter identifies 16.4.1 as the October security fix; this build uses 16.4.2 from the package registry. Audit again immediately before production deployment.
