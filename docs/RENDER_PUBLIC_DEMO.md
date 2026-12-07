# Public demonstration deployment (Render Free)

This is a **demo-only** deployment profile. It does not replace the production
Docker Compose deployment in `docs/DEPLOYMENT.md`.

## What it runs

- One Render Free Docker web service in Singapore.
- Next.js standalone frontend and Django/Gunicorn backend in the same container.
- SQLite stored under `/tmp` and recreated on every service start.
- Two fabricated workspaces (`PakTrade Demo` and `Crescent Demo`).
- A shared `auditor` login. It can browse records and reports but cannot create,
  edit, post, delete, change its password, or alter account security settings.
- HTTPS is terminated by Render. The Next.js-to-Django hop uses an internal
  generated proxy token.

## Public demo login

- Email: `demo@ledger-erp.invalid`
- Password: `LedgerDemo-ReadOnly-2026!`

These are intentionally public demo-only credentials. Never reuse them for a
real account or real data.

## Deploy

1. Push the Render demo files to the repository's `main` branch.
2. Create a free account at <https://render.com/> and connect GitHub. Render's
   free Docker web services do not require a payment card.
3. In the Render Dashboard choose **New → Blueprint** and select
   `FarooqAhmed0325/Ledger-ERP-Lite` on branch `main`.
4. Render reads `render.yaml`. Review that it creates exactly one web service,
   `ledger-erp-lite-public-demo-farooq`, with the **Free** plan and **Singapore** region.
5. Apply the Blueprint and follow the build/deploy logs. The first deployment
   builds the Next.js app, installs the Django dependencies, runs migrations,
   then seeds the two sample workspaces.
6. Open the generated `https://...onrender.com` URL and sign in with the demo
   login above. The health check is `/api/health/`.

## Free-tier behavior

- The free web service sleeps after 15 minutes without inbound traffic. The
  first request after sleep can take around a minute to wake the service.
- Render's free filesystem is ephemeral. The startup script intentionally
  deletes and recreates the SQLite demo DB, migrations and sample records on
  every restart/cold start. Visitor changes are blocked; no uploaded files or
  visitor-entered records are intended to persist.
- Render grants 750 free web-service instance hours per workspace per month.
  One service is the intended configuration; adding a second always-on free
  service can exhaust the shared allowance.
- Render may restart free services at any time. This demo is not suitable for
  real business records, financial operations, production use, or uptime
  commitments.

## Production is separate

For actual ERP usage, use `docs/DEPLOYMENT.md`: MySQL/MariaDB, persistent
private media, backups, verified HTTPS, monitoring and a tested restore process.
The free demo intentionally does not provide those guarantees.
