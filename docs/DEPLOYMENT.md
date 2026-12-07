# Production deployment

This package contains deployment definitions; no live server has been changed. Docker is not available in the delivery runtime, so image builds, Compose startup, HTTPS and concurrency must be verified on staging.

## Prerequisites

A Linux server with Docker Engine/Compose, a domain pointing to it, a trusted TLS certificate, private production secrets, a backup destination and monitoring. Open only the gateway's HTTP/HTTPS ports. Do not publish backend, frontend or database ports.

## Configure and start

Run commands from the project root. First back up any existing installation and read `MIGRATION.md`.

1. Copy `.env.production.example` to `.env.production`. Set every blank secret. Use independent random passwords for the database app and root accounts. `SECRET_KEY` needs at least 50 random characters and `INTERNAL_PROXY_TOKEN` at least 32. Generate a Fernet key for `MFA_ENCRYPTION_KEY` using the cryptography library. For an existing installation, preserve its actual application and MFA keys instead of generating replacements.
2. Set `BASE_URL=https://your-domain`, `ALLOWED_HOSTS=your-domain,backend,localhost` and `CSRF_TRUSTED_ORIGINS=https://your-domain`. Keep `DEBUG=false`, `DB_ENGINE=mysql`, `TRUST_PROXY=true`, and `REQUIRE_PRIVILEGED_MFA=true`.
3. Place the certificate chain in `deploy/tls/fullchain.pem` and the private key in `deploy/tls/privkey.pem`. Restrict the private key's permissions. Replace both `server_name _;` entries in `deploy/nginx.conf` with your domain. Arrange certificate renewal and gateway reloads.
4. Validate and build:

   ```bash
   docker compose --env-file .env.production -f deploy/compose.yaml config --quiet
   docker compose --env-file .env.production -f deploy/compose.yaml build
   docker compose --env-file .env.production -f deploy/compose.yaml up -d database
   docker compose --env-file .env.production -f deploy/compose.yaml run --rm backend python manage.py migrate --noinput
   docker compose --env-file .env.production -f deploy/compose.yaml run --rm backend python manage.py check --deploy --fail-level WARNING
   ```

5. On a new database, create an owner interactively:

   ```bash
   docker compose --env-file .env.production -f deploy/compose.yaml run --rm backend python manage.py create_owner
   ```

   Existing installations keep their existing users. Do not run the demo seeder against real production data.

6. Start the services:

   ```bash
   docker compose --env-file .env.production -f deploy/compose.yaml up -d
   docker compose --env-file .env.production -f deploy/compose.yaml ps
   ```

7. Open your HTTPS domain, sign in, change any temporary password and enable MFA. Check sales/purchase chains, reports, stock, uploads, tenant permissions, logout and backup restore. Run the browser suite and MySQL/MariaDB race suite on a separate staging database before real use.

## Updates and operations

Build the new images, back up, run migrations once as a release job, then roll/restart the application services. Never use `down -v` as an update command; it deletes persistent volumes. Keep the prior code release for rollback, and plan data rollback separately when schema changes exist.

Configure a daily job to run `python manage.py cleanup_security` and refresh notifications with `python manage.py refresh_notifications`. These are explicit administrative jobs; none are scheduled automatically by this archive. Preserve production keys outside the deployment directory as part of a tested recovery procedure.

`/api/health/` checks the application process. `/api/ready/` also checks database connectivity. Monitor these plus application error logs, DB/storage capacity and backup age. Plain development servers in `start_local.cmd` are for local testing only; production uses Gunicorn and the standalone Next.js server.

The Compose database/image tags are maintained release lines. Pin tested image digests in your deployment process and update them deliberately after vulnerability review. Multi-host scaling requires shared private storage and a managed database, as described in `ARCHITECTURE.md`.

## Existing external database

Instead of the bundled database service, configure the backend's DB host/port/name/user/password for the restored existing database on a private network. Remove its Compose `DB_HOST: database` override and dependency only after reviewing the infrastructure change. Enable verified DB TLS using `DB_SSL_CA` when the connection crosses a trust boundary. Use a non-root account; prefer a separate migration role and a runtime role limited to needed data operations.
