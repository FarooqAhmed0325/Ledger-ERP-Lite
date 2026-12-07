# Working with Ledger ERP Lite

## First day

Run setup, choose your own owner credentials, and opt into demo data. Use the company selector to choose PakTrade Demo. A green demo banner identifies synthetic data. Your new business is a separate workspace. Switching company changes documents, accounts, stock and reports together.

Open Settings to enter business details, currency, IANA timezone, opening date, approval threshold and numbering prefixes. Currency cannot change after financial posting. Configure tax codes and financial periods before entering live transactions. The starter chart of accounts and three calendar-year periods are created automatically. Financial-year month is a reporting preference; periods are explicit and must cover each posting date.

Create branches and warehouses, products, customers, suppliers, and cash/bank accounts. Product tax is a default; document lines preserve the rate used at entry. Use an explicit zero-rate tax code to remove a previously snapshotted tax. Archive unused master records instead of deleting accounting history. Existing document snapshots retain names, prices and tax amounts.

## Selling and collecting

1. Open Sales, choose Quotations, and add a customer, warehouse and lines. Save a draft to review or Save & post to confirm it.
2. Open the quotation and choose Create sales order. Confirm only the agreed quantities.
3. Open the order and Create delivery. Posting checks physical availability and removes stock at weighted-average cost.
4. Open the delivery and Create invoice. Posting recognizes revenue, output tax and the customer's receivable.
5. Open the invoice and Record payment. Choose cash/bank and an amount. A partial payment leaves the remaining balance visible.

New sale on the dashboard is an atomic quick sale. It creates the order, delivery, invoice and optional receipt together. If stock, permissions or payment validation fails, none of that sale is posted. Staff need sales and inventory write permissions; collecting money also needs accounting write access.

Physical returns start from the delivery's Receive return action. Reduce the line quantity to what was received. Accepted goods restore original issue cost. Uncheck restock for damaged goods; this records the disposition without increasing stock. A separate Issue credit note on the invoice changes the customer's financial balance. A cash refund must reference available credit or an unapplied advance and use a bank account. These are separate operations, so goods, debt and cash remain traceable.

## Purchasing and paying

1. Create and confirm a purchase order for a supplier and warehouse.
2. Receive goods from that order. Partial receipts are supported. Stock and the goods-received-not-invoiced liability update at receipt.
3. Create supplier bill from the receipt. Enter the supplier's invoice number; duplicates are rejected for that company/supplier. The bill clears GRNI and records payable and tax.
4. Pay supplier from the bill. Partial payments leave an outstanding balance.

Return goods from the goods receipt. Before billing, the returned quantity clears GRNI and cannot be billed later. After billing, Record supplier credit from the return clears the return account. Allocate a supplier credit to a bill or record a supplier refund against that credit. Do not use a second bill/payment to imitate a return.

## Advances, stock and corrections

Record a receipt or supplier payment without a source to hold an advance. Open it later and Allocate credit to one or more open invoices for the same party. Allocation does not make another bank journal. Its effective date is the allocation day, preserving historical aging.

Inventory provides quantity, value and low-stock filtering. Transfers require access to both warehouses and preserve total company value. Adjustments need a reason. Opening stock is a separate opening document; opening bank, capital, AR and AP require balanced entries and a party for AR/AP. Enter opening customer/supplier balances separately so collections can be allocated correctly.

Posted records cannot be edited. Reverse a mistaken record with a written reason, starting with dependent documents first. Reversals are dated today, preserve the original record and must fall in an open period. Unmatch bank transactions before reversing them. If a later stock movement makes the original valuation reversal impossible, use a reviewed current adjustment instead of rewriting history.

## Approvals and team

Threshold-controlled purchase orders, journals, openings, adjustments and expenses can require Submit for approval. Another authorized approver reviews them. An owner may override with a reason recorded in audit history. Editing a reviewed record returns it to draft and removes approval. Rejection needs an explanation.

Team & access supports seven roles and additional explicit permissions. Optional branch and warehouse restrictions apply together. See PERMISSIONS.md before granting access. Account security supports password changes, authenticator enrollment and single-use recovery codes. Keep recovery codes offline. Privileged roles must enroll when using production settings.

## Reports and daily close

Review overdue invoices, unpaid suppliers, low stock and pending approvals on the dashboard. Refresh notifications after bulk operations. Reports include sales/purchase registers, inventory, movements, trial balance, P&L, balance sheet, general ledger, aging, expenses and recorded tax. Date filters apply according to each report's displayed note. CSV exports include all matching rows, even when the screen is paginated.

Customer/supplier statements provide a debit-positive running balance; supplier dues usually appear negative. Download PDF or use the print view from a document. Bank reconciliation imports a statement CSV, detects duplicate rows, and matches exact amounts to existing bank entries. It does not create accounting entries or connect to a bank.

At period close, reconcile bank and party balances, verify inventory and trial balance, resolve GRNI/return clearing, back up, then close the period from Accounting. Reopening requires an authorized reason.

## Import, attachments and navigation

Download the CSV template from the relevant import page. Upload, review the preview and confirm before records are written. Private document attachments support PDF, PNG and JPEG up to 5 MB. Every download checks access again.

Use the menu button for the sliding/collapsing sidebar, Escape to close the mobile drawer, and the sun button to switch theme. Tables scroll inside their card on narrow screens. Forms explain validation failures without partially posting transactions.
