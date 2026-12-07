# Migration to the Next.js edition

The frontend is now Next.js App Router with React and TypeScript. The old Django HTML templates and standalone browser JavaScript/CSS assets have been removed. Component styling lives in `frontend/components/Theme.tsx`; browsers still use HTML and CSS as part of rendering React.

Django remains the authoritative backend for permissions, tenant boundaries, validation, decimal arithmetic, document lifecycle, journal posting and inventory. The JSON presentation layer reuses the existing forms and services; it does not render or inject old HTML. Next.js has a same-origin, bounded API proxy and explicit React screens. All browser requests use port 3000 locally. Private PDF fonts remain backend assets.

## Existing installation / database

1. Back up the database, `.env`, the exact MFA encryption key and the complete private upload directory. Test a restore before modifying a real installation.
2. Extract this release into a new directory. Do not overlay it on the old directory. Keep the old installation available for rollback.
3. Copy the existing `.env` to the new project root. Preserve `SECRET_KEY`, `MFA_ENCRYPTION_KEY`, DB credentials and any email configuration. Add `DB_ENGINE=mysql` to continue using the existing MySQL database. Do not accidentally use the new SQLite default for existing data.
4. Set `BASE_URL=http://localhost:3000` and `CSRF_TRUSTED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000` for local testing. Keep `ALLOWED_HOSTS=localhost,127.0.0.1` locally.
5. Copy private uploads into `storage/private_uploads/`, or configure `PRIVATE_MEDIA_ROOT` with their absolute existing path. The original ZIP did not contain an actual database or private uploads; no existing customer records were migrated during this task.
6. Run setup without creating another owner (`python scripts/setup_local.py --skip-owner`). Existing accounts and memberships stay in the database. On Windows, MySQL development may require the vendor C client build tools if no driver wheel is available; the Docker production build includes those dependencies.
7. Run `start_local.cmd`, open `http://localhost:3000`, and use the existing credentials. Use one hostname consistently within a session.
8. Verify stock balances, trial balance, document links, PDFs, attachments and company switching against the old system before making it live.

The original Django migration names and accounting tables are retained. No destructive data migrations or schema reset commands are run. Local test data used to validate this release is excluded from the ZIP.

## Retained workflows

- Dashboard, notifications, global search and help.
- Quotations, sales orders, deliveries, invoices, receipts, returns, credit notes and refunds.
- Purchase orders, goods receipts, bills, payments, supplier returns, credits and refunds.
- Quick sale, opening stock/balances, transfers, adjustments, expenses and journals.
- Draft editing, approval, posting, cancellation, reversal, credit allocation and attachment downloads.
- Products, customers, suppliers, warehouses, branches, tax codes, accounts and financial periods.
- Trial balance, general ledger, balance sheet, profit/loss, aging, registers, stock valuation, tax and expenses; CSV/PDF exports and statements.
- CSV import preview/commit and bank statement reconciliation.
- Company settings and logo, team access, password changes, MFA/recovery, tenant switching and installation support controls.

## Intentional security behavior

Invalid form submissions return HTTP 422 with field errors. API errors are JSON. Password fields never return submitted secrets. Company-wide audit history is restricted to unrestricted location access. Sensitive account operations are limited to eight attempts per 15 minutes per account/IP bucket. Production requires MySQL/MariaDB, explicit HTTPS origins, random secrets and MFA for privileged roles.
