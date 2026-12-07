# Architecture and operating boundaries

The browser talks only to Next.js. The `/api/` route forwards approved path segments to a fixed backend origin, preserves cookies/CSRF headers and downloads, caps request bodies at 6 MB, disables caching and normalizes redirects. It is not an arbitrary-URL proxy. A nonce-based content security policy protects browser scripts.

Django performs session authentication, CSRF/origin validation, company membership checks, location and role authorization, form validation and database transactions. A versioned JSON presentation layer serializes only explicit public fields and typed form descriptions. Password fields are never reflected. Each React screen handles its own UI, while monetary totals and posting decisions remain server-authoritative.

The accounting service locks each company before posting and enforces immutable posted journals, balanced entries, stock constraints, unique numbers and idempotent posting keys. That conservative lock trades maximum per-company write throughput for accounting consistency. Multiple companies can be served independently. SQLite is for convenient local evaluation; production rejects it.

In production, Nginx terminates TLS and overwrites forwarding headers. Only Nginx publishes host ports. Next.js and Gunicorn are separate private services. A shared random token authenticates proxy metadata forwarded from Next.js to Django. User cookies and permissions are still validated independently; the token is never a user-login credential.

Database-backed sessions and throttling work across backend workers. Health and readiness endpoints distinguish a running process from a usable database connection. Gunicorn has graceful shutdown, bounded worker recycling and explicit request timeouts. Containers restart after failure and data persists in named volumes.

## Scaling limitations

- Increase worker count/instances only after measuring database connections, slow queries and transaction contention.
- Use a managed production database with tested backups and recovery. The supplied single-host Compose topology is not a high-availability cluster.
- All replicas must share the same `SECRET_KEY`, MFA key and database. Keep these keys in a secret manager and back them up securely.
- Single-host replicas may share the private-media volume. Multi-host deployments require shared private storage or an implemented authenticated object-store adapter; do not use separate local disks.
- List screens are paginated. Form option lists and exports are synchronous; very large catalogs/reports will need asynchronous searchable selectors/export jobs before operating at that scale.
- Keep sessions and throttle buckets tidy with the daily `cleanup_security` management command. Add monitoring and alerts for failed health checks, error rates, database/storage usage and backup age.
- Load testing and production-engine race tests are required on staging. This delivery does not establish a throughput or uptime SLA.
