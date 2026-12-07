-- Run as a MySQL administrator once. Replace CHANGE_ME values before execution.
-- Keep MySQL on 127.0.0.1 or a private network; never expose this account publicly.
CREATE DATABASE IF NOT EXISTS ledger_erp_lite
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER IF NOT EXISTS 'ledger_erp_app'@'127.0.0.1'
  IDENTIFIED BY 'CHANGE_ME_LONG_RANDOM_PASSWORD';
-- Re-running this file does not reset an existing account's password.
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, INDEX, REFERENCES
  ON ledger_erp_lite.* TO 'ledger_erp_app'@'127.0.0.1';

-- Migrations need CREATE/ALTER/DROP/INDEX/REFERENCES. After migrations, a stricter
-- runtime account can be used if your change process separates migration users.
