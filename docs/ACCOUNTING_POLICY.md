# Version-one accounting policy

Ledger ERP Lite stores monetary values in company base currency with two decimal places and quantities to three decimal places. Tax rates and product prices are snapshotted on each line. Inventory uses perpetual moving weighted-average cost. A full stock issue uses the remaining carrying value so a zero quantity cannot leave an unvalued balance.

Goods received debit Inventory (including non-recoverable tax) and credit GRNI. A supplier bill clears GRNI, debits recoverable input tax, posts any receipt-vs-bill difference to Purchase Price Variance, and credits Accounts Payable. A delivery debits COGS and credits Inventory. An invoice debits Accounts Receivable and credits Sales/Output Tax. Receipts and supplier payments move cash/bank and are allocated to subledger documents without a second receivable/payable journal.

Returns before billing clear GRNI; returns after billing use the supplier-return clearing account until a linked supplier credit. Customer stock returns use the original issued cost when accepted back into stock. A damaged/non-restockable return leaves stock unchanged and needs an explicit disposition. A sales credit reverses revenue/tax; a refund is a separate cash transaction and cannot exceed valid remaining credit.

Opening entries are controlled. Opening cash/AR/AP/journals require balanced debit/credit lines; opening stock posts Inventory against Owner Capital. Manual journals cannot use control accounts as a shortcut around subledgers. A transfer changes warehouses at the same value and creates no income/expense. Stock adjustments require a reason and use Stock Adjustments.

Each company must keep a financial period covering the transaction date. Closed periods reject posting and reversal. This policy is not a statutory tax filing or professional accounting opinion; configure the chart of accounts and tax treatment with the business's accountant.
