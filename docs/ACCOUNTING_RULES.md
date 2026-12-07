# Posting and valuation rules

Amounts use Python Decimal and MySQL DECIMAL, with half-up cent rounding. Quantities use three decimals and unit prices/cost snapshots use up to six decimals. Floating-point browser totals are previews; the server computes posted amounts. Each company has one base currency. No foreign-exchange revaluation is implied.

| Event | Debit | Credit |
|---|---|---|
| Goods receipt | Inventory, including nonrecoverable tax | GRNI |
| Supplier bill | GRNI; recoverable input tax; price variance when positive | Accounts payable; negative variance when applicable |
| Delivery | Cost of goods sold | Inventory |
| Sales invoice | Accounts receivable | Sales; output tax |
| Customer receipt | Cash/bank | Accounts receivable |
| Supplier payment | Accounts payable | Cash/bank |
| Accepted customer stock return | Inventory at original issue cost | COGS |
| Customer credit note | Sales returns; output tax reversal | Accounts receivable |
| Customer refund | Accounts receivable | Cash/bank |
| Supplier return before billing | GRNI | Inventory |
| Supplier return after billing | Supplier returns awaiting credit | Inventory |
| Supplier credit | Accounts payable | Return clearing; input tax reversal; variance if required |
| Supplier refund | Cash/bank | Accounts payable |
| Cash expense | Expense; eligible input tax | Cash/bank |
| Unpaid expense | Expense; eligible input tax | Accounts payable |
| Opening stock | Inventory | Owner capital |
| Positive stock adjustment | Inventory | Stock adjustment expense |

Quotations and orders have no stock or financial effect. Transfers create paired warehouse movements of identical value without a financial journal. Negative adjustments reverse the positive-adjustment directions. Manual journal lines must balance and cannot use control accounts to bypass operational records. Opening AR/AP requires the corresponding party.

Inventory is perpetual moving weighted average per product/warehouse. A complete issue removes the remaining carrying value exactly. Negative quantity/value and value without quantity are rejected. Supplier receipt/bill discrepancies go to price variance; previously issued stock is not retroactively revalued. Partial GRNI clearings use a final residual calculation so cent rounding does not strand a balance.

Return quantities cannot exceed their source. Accepted sales returns use original issue cost, including a final rounding residual; damaged returns consume returnable quantity but do not restore inventory or reduce COGS. Costs assigned to damaged returns are retained in return metadata, so later accepted returns cannot take their value. Credits and refunds separately affect debt and cash. Refunds and subsequent allocations share the same remaining-credit calculation.

Tax is snapshotted per line, including inclusive/exclusive and recoverability flags. Changing a tax master does not rewrite history. Editing a draft preserves its existing snapshot unless an explicit tax code is selected. Nonrecoverable purchase tax forms part of receipt cost. Tax reports reflect recorded ledger entries and do not submit statutory returns.

Financial posting takes a company row lock and runs in a single database transaction. Counter numbering, stock, journals, allocations, idempotency and audit commit together. Each journal balances; duplicate request keys cannot create duplicate value. This serializes writes per company, an intentional small-business correctness/performance tradeoff.

Closed periods, dates before the configured opening date, future postings, source dates after child dates, and backdated stock movements preceding later movements are rejected. Corrections use append-only, current-date reversals and preserve originals. Dependent documents and bank matches must be unwound first.

Aging uses dated invoices, credit journals, reversals and allocations. Allocations created while posting a payment take its document date; later allocation of advances takes the current company date. Older pre-release allocations migrated by migration 0003 inherit payment date because no separate allocation timestamp existed. This migration is intended for pre-release/demo databases; review legacy allocation history before importing real records.

Financial reports include original and reversal journals through their selected dates. Registers display original invoice amounts and current status; their Open now column is deliberately a current balance. The balance sheet includes accumulated ledger earnings. Year-end closing journals and statutory reporting remain the accountant's controlled process.

The automated acceptance case ends at 82 units / PKR 41,000 inventory, PKR 14,400 net sales, PKR 9,000 COGS, PKR 5,400 profit, PKR 4,400 receivables, PKR 20,000 payables and PKR 80,000 bank. Assets of PKR 125,400 equal liabilities plus capital and earnings.
