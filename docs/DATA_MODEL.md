# Data model and code map

| Records | Purpose and relationships |
|---|---|
| User, Membership | Email-based login; user/company role, extra permissions and location scopes |
| Company, Branch, Warehouse | Tenant, business configuration, operational locations |
| Account, Party, TaxCode, Product, Period | Company-scoped masters and posting controls |
| Document, DocumentLine | Shared workflow header/lines, source document/line links, status, totals, snapshots and version |
| Counter | Company + document kind + year numbering; serialized under company lock |
| Journal, JournalLine | Balanced double-entry postings and linked reversals, dated for reporting |
| StockBalance | Current product/warehouse quantity, carrying value and last movement date |
| StockMovement | Immutable dated quantity/value changes, including reversals |
| Allocation | Payment/credit to invoice amount and effective date; no duplicate money journal |
| Idempotency | Company request key, payload fingerprint and result document |
| Audit | Actor, action, object and safe structured detail; append-only |
| Attachment | Company/document owner, random private file path, original display name |
| BankStatementRow | Imported dated bank amount/reference, duplicate fingerprint and optional unique journal match |
| Notification, NotificationRead | Company alerts and per-user read markers |
| LoginBucket, MFAProfile | Throttling state, encrypted TOTP secret, replay counter and hashed recovery codes |

Foreign keys protect referenced history. Company/code, SKU, document number, supplier invoice reference, request key and appropriate import/match identities have database uniqueness constraints. Check constraints enforce positive allocations and valid dates/amount ranges where appropriate. Service validation enforces cross-row business invariants and tenant consistency.

backend/config/settings contains common, local, test and production settings. backend/erp/services/core.py owns posting, valuation, numbering, reversals and period controls. operations.py owns edits, allocations, quick sale and statement matching. reports.py calculates read models. permissions.py is shared by services and views. forms.py limits selectable records and validates user input. views.py and report_views.py expose authenticated API routes through erp/api.py. frontend contains the Next.js App Router, React/TypeScript screens, component styles and same-origin API proxy; it has its own locked dependencies and production build. Database migrations remain in backend/erp/migrations.

Document states are draft, submitted, approved, rejected, posted, reversed and cancelled. Draft revisions increment version and invalidate previous approval. Posted lines/journals/movements are immutable through supported application operations. Reversal writes compensating records rather than deleting the original.

Migrations 0001–0003 are included. A fresh install runs them in order. Never edit applied production migrations; create a new migration and include backup/rollback planning. Use the test database settings for automated tests, never a live database name.
