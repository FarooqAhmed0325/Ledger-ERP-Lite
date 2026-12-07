# Troubleshooting

## The ZIP does not run by double-clicking a page

Extract everything and run setup. Next.js requires Node.js; the Django API requires Python. This is an application, not a standalone HTML document.

## Node or Python not found

Install Python 3.12 and Node.js 22/24 LTS and reopen the terminal. On Windows, enable Python's PATH option. Run `node --version` and `python --version` (or `py -3 --version`).

## Login / credentials

Use the owner email/password entered during setup. No hardcoded demo password is included. `setup_local.cmd --demo` populates demo workspaces under that owner. Existing databases keep their users. To reset your own installation account interactively, use `reset_admin_password.cmd`.

## Request origin or security-token error

Open `http://localhost:3000`, not port 8000. The backend is an API. Keep the same hostname for the whole session. The root `.env` should contain:

```dotenv
BASE_URL=http://localhost:3000
ALLOWED_HOSTS=localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
```

Restart both services after editing settings and reload the login page. Do not disable CSRF or add wildcard origins. If using a different port/domain, explicitly configure that origin. Production needs HTTPS and secure cookies.

## Port already in use / backend unavailable

The launcher checks ports 3000 and 8000 before starting. Stop another Ledger instance or the identified conflicting application. Keep the terminal open. Check errors there. Do not run two setups against the same test database at once.

## Blank/new workspace when old data was expected

The default `DB_ENGINE=sqlite` creates a new local test database. For existing MySQL data, set `DB_ENGINE=mysql` and restore the original DB configuration; see `MIGRATION.md`. Do not delete either database to fix this.

## MySQL driver install fails on Windows

Local SQLite testing needs no MySQL driver. If deliberately connecting MySQL, install a supported compiler/client library for `mysqlclient`, or use the provided Docker backend image which installs build dependencies. Do not replace the production DB engine with SQLite.

## Permission denied / MFA required

The API enforces your active membership, role and branch/warehouse scope. Production privileged roles must enable MFA in Account security. An owner can review team access; superuser status alone does not grant silent access to all tenant data.

## Too many attempts

Wait the indicated 15-minute window. Sensitive account operations and repeated sign-in failures are limited. Do not remove throttling to make a test pass.

## PDF or file upload issues

Use PDF, PNG or JPEG under 5 MB; company logos must be under 2 MB. Images are limited to 16 million pixels. Verify the private media directory exists and is writable by the backend service, without publishing it as a static directory. Restore missing fonts under `backend/assets/fonts/` if PDFs cannot render.
