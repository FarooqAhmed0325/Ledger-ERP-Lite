# Ledger ERP Lite — Next.js edition

## Start on Windows

Install **Python 3.12** and **Node.js 22 or 24 LTS**. Restart the terminal after installing them. Internet access is needed once to download dependencies.

1. Extract the ZIP completely to a normal folder, for example `D:\Ledger_ERP_Lite`.
2. Open a terminal in that folder and run `setup_local.cmd --demo`.
3. Enter your owner email, name, a strong password and company details when prompted. Setup generates unique application/MFA secrets, installs locked dependencies, creates the local database, adds isolated demo workspaces and builds Next.js.
4. Run `start_local.cmd`. Leave that window open.
5. Open **http://localhost:3000** and sign in with the account you created. Choose **PakTrade Demo** in the sidebar to explore populated records.
6. Press **Ctrl+C** in the terminal to stop both services.

To start with a blank company, omit `--demo`. There are no shared/default administrator credentials. The ZIP deliberately contains no passwords, personal database, `.venv`, `node_modules` or temporary test uploads; setup creates what your machine needs.

Linux/macOS: `python3 scripts/setup_local.py --demo`, then `python3 scripts/start_local.py`.

For development with hot reload: `python scripts/start_local.py --dev`.

## Existing data

Read `docs/MIGRATION.md` before connecting an existing installation. Preserve your database, private uploads, `SECRET_KEY` and `MFA_ENCRYPTION_KEY`. Set `DB_ENGINE=mysql` to use your existing MySQL database; the new SQLite default creates a separate local test database.

## Live deployment

Use `docs/DEPLOYMENT.md` and the Docker definitions in `deploy/`. Production needs your domain, TLS certificate, database passwords and private environment values. The repository is prepared for deployment; it has not been deployed to your live server.

## What was checked

See `QA_REPORT.md` for the actual local test results and remaining checks. Browser automation and MySQL/MariaDB concurrency execution were blocked by the execution environment's Unix-socket restriction. Their test definitions are included so they can be run on your machine or staging server before go-live.
