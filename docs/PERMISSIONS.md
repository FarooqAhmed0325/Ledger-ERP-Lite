# Roles and company isolation

| Role | Default responsibilities | Default restrictions |
|---|---|---|
| Owner | All workspace operations, settings and team | Company membership still required; historical guards remain |
| Manager | Operational sales, purchasing, inventory, masters, approvals, reports, imports and audit | No team, settings or accounting writes |
| Accountant | Sales/purchase financial documents, receipts/payments, journals, periods, approvals and financial reports | No physical stock writes, master writes, imports, settings or team |
| Sales | Customers, quotations, orders, invoices and credits; operational reads and exports | No stock posting or cash collections without additional permissions |
| Purchasing | Suppliers, purchase orders, bills and supplier credits; operational reads and exports | No goods receipt posting or bank payments without additional permissions |
| Warehouse | Receipts, deliveries, returns, transfers, adjustments; operational reads | No financial reports, bank entries, master edits or exports |
| Auditor | Operational and financial reads, exports, audit | No business mutations |

erp/permissions.py is the exact permission catalogue. Additional permissions are additive to the selected role. An owner can combine duties for a small team, for example sales.write + inventory.write + accounting.write for a cashier who uses paid quick sales. The grantor cannot grant a permission or location outside their own authority. The last active owner cannot be removed or demoted.

Membership scopes every request to one company. All relationships submitted to services and forms must belong to that company. Optional branch and warehouse lists narrow access; both constraints apply, including transfer destinations. Company-wide financial reports and complete party statements require unrestricted location scope. Warehouse management also requires unrestricted location access so users cannot move locations outside their assignment.

Role defaults distinguish physical fulfilment, commercial documents and cash posting. Approvals have their own permission; a manager can approve a journal submitted by an accountant without permission to post it. Approval does not bypass stock, credit, period or source validation.

Installation administration is available only to explicitly created Django superusers. Creating an ordinary owner does not make them installation administrators. Support access requires the administrator's password, a reason, and explicit read/write mode; grants expire after 30 minutes and are audited. Never create a shared support password.

Permission checks apply on the server to document URLs, mutations, exports, private attachments and notifications. Hidden UI controls are only a convenience. Authentication, CSRF, TOTP replay prevention, suspension, and scope denial are covered by the test suite. Database administrators and people with OS access remain trusted operators; ORM append-only checks are not a defense against a database administrator issuing arbitrary SQL.
