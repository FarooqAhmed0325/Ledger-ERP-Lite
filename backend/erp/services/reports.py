import csv
import io
from datetime import timedelta,date
from decimal import Decimal
from django.db.models import Sum, Q
from erp.models import *
from erp.permissions import documents,warehouses
from .core import ZERO,money,today,outstanding,party_balance

def signed(qs):
    result=qs.aggregate(d=Sum("debit"),c=Sum("credit"))
    return (result["d"] or ZERO)-(result["c"] or ZERO)

def financial(company,start=None,end=None):
    end=end or today(company)
    qs=JournalLine.objects.filter(company=company,journal__date__lte=end)
    period=qs.filter(journal__date__gte=start) if start else qs
    sales=-signed(period.filter(account__code__in=["4000","4100"]))
    cogs=signed(period.filter(account__code="5000"))
    income=-signed(period.filter(account__kind="income"))
    expenses=signed(period.filter(account__kind="expense"))
    return {
        "sales":money(sales),"cogs":money(cogs),"gross_profit":money(sales-cogs),
        "expenses":money(expenses),"profit":money(income-expenses),
        "cash":money(signed(qs.filter(account__cash=True))),
        "receivables":money(signed(qs.filter(account__code="1200"))),
        "payables":money(-signed(qs.filter(account__code="2000"))),
        "inventory":money(signed(qs.filter(account__code="1300"))),
    }

def trial_balance(company,end=None):
    end=end or today(company)
    qs=JournalLine.objects.filter(company=company,journal__date__lte=end)
    grouped={x["account_id"]:x for x in qs.values("account_id").annotate(d=Sum("debit"),c=Sum("credit"))}
    rows=[]
    for account in Account.objects.filter(company=company):
        totals=grouped.get(account.pk,{})
        balance=(totals.get("d") or ZERO)-(totals.get("c") or ZERO)
        rows.append({"account":account,"debit":max(balance,ZERO),"credit":max(-balance,ZERO),"balance":balance})
    return rows

def aging(company,kind,end=None):
    end=end or today(company)
    code="1200" if kind=="customer" else "2000"
    # Calculate each document as of the requested date, including dated reversals.
    rows=[]
    for party in Party.objects.filter(company=company,kind=kind).order_by("name"):
        open_docs=Document.objects.filter(company=company,party=party,date__lte=end,posted_at__isnull=False,
                                          kind__in=["invoice","opening"] if kind=="customer" else ["bill","expense","opening"])
        buckets=[ZERO,ZERO,ZERO,ZERO,ZERO]
        for doc in open_docs:
            amount=signed(JournalLine.objects.filter(journal__document=doc,journal__date__lte=end,account__code=code))
            if kind=="supplier": amount=-amount
            allocations=Allocation.objects.filter(invoice=doc,date__lte=end,payment__date__lte=end,payment__posted_at__isnull=False).select_related("payment")
            for allocation in allocations:
                if allocation.payment.status=="reversed":
                    if allocation.payment.journals.filter(reversal=True,date__lte=end).exists(): continue
                amount-=allocation.amount
            if kind=="customer":
                for credit in doc.derived.filter(kind="credit",date__lte=end,posted_at__isnull=False):
                    amount+=signed(JournalLine.objects.filter(journal__document=credit,journal__date__lte=end,account__code=code))
            if amount<=0: continue
            days=(end-(doc.due_date or doc.date)).days
            bucket=0 if days<=0 else 1 if days<=30 else 2 if days<=60 else 3 if days<=90 else 4
            buckets[bucket]+=amount
        balance=party_balance(company,party,end)
        gross=sum(buckets,ZERO)
        credits=gross-balance
        if gross or balance:
            rows.append({"party":party,"buckets":buckets,"open":gross,"credits":credits,"balance":balance})
    return rows

def ledger_rows(company,account=None,party=None,start=None,end=None):
    qs=JournalLine.objects.filter(company=company).select_related("account","journal__document","party")
    if account: qs=qs.filter(account=account)
    if party: qs=qs.filter(party=party,account__code="1200" if party.kind=="customer" else "2000")
    opening=signed(qs.filter(journal__date__lt=start)) if start else ZERO
    if start: qs=qs.filter(journal__date__gte=start)
    if end: qs=qs.filter(journal__date__lte=end)
    balance=opening
    rows=[]
    for line in qs.order_by("journal__date","journal__id","id"):
        balance+=line.debit-line.credit
        rows.append({"line":line,"balance":balance})
    return opening,rows,balance

def refresh_notifications(company):
    Notification.objects.filter(company=company).update(active=False)
    for balance in StockBalance.objects.filter(company=company,product__active=True).select_related("product","warehouse"):
        if balance.quantity<=balance.product.reorder_level:
            Notification.objects.update_or_create(company=company,key=f"stock:{balance.pk}",defaults={
                "title":f"{balance.product.name}: {balance.quantity:g} {balance.product.unit} left",
                "url":"/inventory/","permission":"inventory.view","active":True})
    for doc in Document.objects.filter(company=company,status="submitted"):
        Notification.objects.update_or_create(company=company,key=f"approval:{doc.pk}",defaults={
            "title":f"{doc.number} needs approval","url":f"/documents/{doc.pk}/","permission":"approvals","active":True})
    for doc in Document.objects.filter(company=company,status="posted",kind__in=["invoice","bill"],due_date__lt=today(company)):
        amount=outstanding(doc)
        if amount>0:
            Notification.objects.update_or_create(company=company,key=f"due:{doc.pk}",defaults={
                "title":f"{doc.number}: {company.currency} {amount:,.2f} overdue",
                "url":f"/documents/{doc.pk}/","permission":"sales.view" if doc.kind=="invoice" else "purchases.view","active":True})

def safe_csv(value):
    result=str(value if value is not None else "")
    if result.lstrip().startswith(("=","+","-","@","\t","\r")) and not isinstance(value,(int,float,Decimal)):
        return "'"+result
    return result

def csv_content(headers,rows):
    buffer=io.StringIO(newline="")
    writer=csv.writer(buffer);writer.writerow(headers)
    for row in rows: writer.writerow([safe_csv(x) for x in row])
    return "\ufeff"+buffer.getvalue()
