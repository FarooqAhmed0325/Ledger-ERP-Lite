import hashlib
import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import date
from zoneinfo import ZoneInfo
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum, F
from django.utils import timezone
from erp.models import *
from erp.permissions import require, kind_permission, membership, warehouses

ZERO = Decimal("0")
CENT = Decimal(".01")
QUANTITY = Decimal(".001")

def dec(value):
    try:
        result = Decimal(str(value))
        if not result.is_finite() or abs(result) > Decimal("999999999999"):
            raise ValueError()
        return result
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError("Enter a finite number within the supported range.")

def money(value): return dec(value).quantize(CENT, rounding=ROUND_HALF_UP)
def qty(value): return dec(value).quantize(QUANTITY, rounding=ROUND_HALF_UP)
def today(company): return timezone.now().astimezone(ZoneInfo(company.timezone)).date()

def audit(company,user,action,obj=None,**detail):
    with posting_write():
        return Audit.objects.create(company=company,actor=user,action=action,
            object_type=type(obj).__name__ if obj else "",object_id=str(obj.pk) if obj else "",detail=detail)

COA = [
    ("1000","Cash on hand","asset",False,True),("1100","Operating bank","asset",False,True),
    ("1200","Accounts receivable","asset",True,False),("1300","Inventory","asset",True,False),
    ("1310","Supplier returns awaiting credit","asset",True,False),
    ("1500","Recoverable input tax","asset",True,False),
    ("2000","Accounts payable","liability",True,False),("2100","Goods received, not invoiced","liability",True,False),
    ("2200","Output tax payable","liability",True,False),("3000","Owner capital","equity",False,False),
    ("3100","Retained earnings","equity",False,False),("4000","Sales revenue","income",True,False),
    ("4100","Sales returns","income",True,False),("5000","Cost of goods sold","expense",True,False),
    ("5100","Purchase price variance","expense",True,False),("5200","Stock adjustments","expense",True,False),
    ("6000","Operating expenses","expense",False,False),("6100","Bank fees","expense",False,False),
]

@transaction.atomic
def provision_company(name, code, owner, demo=False):
    company = Company.objects.create(name=name,code=code,demo=demo)
    Membership.objects.create(company=company,user=owner,role="owner")
    branch=Branch.objects.create(company=company,name="Head office")
    Warehouse.objects.create(company=company,branch=branch,name="Main warehouse")
    for code,name,kind,control,cash in COA:
        Account.objects.create(company=company,code=code,name=name,kind=kind,control=control,cash=cash)
    year=today(company).year
    for y in range(year-1,year+2):
        Period.objects.create(company=company,name=str(y),start=date(y,1,1),end=date(y,12,31))
    audit(company,owner,"company.created",company)
    return company

def lock_company(company):
    locked=Company.objects.select_for_update().get(pk=company.pk)
    if not locked.active: raise ValidationError("This company is suspended.")
    return locked

def number(company,kind,docdate):
    key=f"{kind}:{docdate.year}"
    counter,_=Counter.objects.select_for_update().get_or_create(company=company,key=key)
    counter.value+=1
    counter.save(update_fields=["value"])
    prefixes={"invoice":"INV","sales_order":"SO","purchase_order":"PO","supplier_credit":"SCN",
              "sales_return":"SR","purchase_return":"PR","supplier_refund":"SRF"}
    prefix=company.document_prefixes.get(kind,prefixes.get(kind,kind.upper()[:4]))
    return f"{prefix}-{docdate.year}-{counter.value:05d}"

def get_related(model,company,value):
    if value in (None,"",0): return None
    value = value.pk if isinstance(value,models.Model) else value
    try: return model.objects.get(pk=value,company=company)
    except (model.DoesNotExist, ValueError, TypeError): raise ValidationError(f"Invalid {model.__name__.lower()} for this company.")

def calculate_line(line):
    if line.quantity<=0 or line.unit_price<0 or not ZERO<=line.discount<=100 or not ZERO<=line.tax_rate<=100:
        raise ValidationError("Quantity must be positive; prices, discounts and tax must be valid.")
    gross=money(line.quantity*line.unit_price*(1-line.discount/100))
    if line.tax_inclusive:
        line.net=money(gross/(1+line.tax_rate/100))
        line.tax_total=gross-line.net
        line.total=gross
    else:
        line.net=gross
        line.tax_total=money(gross*line.tax_rate/100)
        line.total=line.net+line.tax_total

@transaction.atomic
def create_document(company,user,kind,header,lines):
    company=lock_company(company)
    require(company,user,kind_permission(kind,True))
    if kind not in dict(DOC_KINDS): raise ValidationError("Unknown transaction type.")
    docdate=header.get("date") or today(company)
    if isinstance(docdate,str):
        try: docdate=date.fromisoformat(docdate)
        except ValueError: raise ValidationError("Invalid transaction date.")
    if docdate>today(company): raise ValidationError("Future-dated transactions cannot be created.")
    source=get_related(Document,company,header.get("source"))
    if source: require(company,user,kind_permission(source.kind),source)
    fields={}
    for name,model in [("party",Party),("branch",Branch),("warehouse",Warehouse),("destination",Warehouse),("cash_account",Account)]:
        fields[name]=get_related(model,company,header.get(name))
    if fields["warehouse"]:
        fields["branch"]=fields["warehouse"].branch
    if not fields["branch"]:
        fields["branch"]=Branch.objects.filter(company=company,active=True).first()
    d=Document(company=company,kind=kind,number=number(company,kind,docdate),date=docdate,source=source,
               created_by=user,**fields)
    for name in ["due_date","reference","notes","reason"]:
        if header.get(name): setattr(d,name,header[name])
    if kind=="bill": d.supplier_invoice=str(header.get("supplier_invoice","")).strip() or None
    if d.party:
        if not d.party.active: raise ValidationError("This customer or supplier is archived.")
        if not d.due_date:
            from datetime import timedelta
            d.due_date=d.date+timedelta(days=d.party.terms_days)
    d.metadata=header.get("metadata",{})
    if not isinstance(d.metadata,dict): raise ValidationError("Invalid transaction metadata.")
    require(company,user,kind_permission(kind,True),d)
    d.full_clean(exclude=["number"])
    d.save()
    if len(lines)>200: raise ValidationError("Use at most 200 lines per document.")
    for item in lines:
        product=get_related(Product,company,item.get("product"))
        account=get_related(Account,company,item.get("account"))
        source_line=get_related(DocumentLine,company,item.get("source_line"))
        if source_line and (not source or source_line.document_id!=source.id):
            raise ValidationError("A source line must belong to the linked source document.")
        if product and not product.active: raise ValidationError("An archived product cannot be used.")
        if source_line and product != source_line.product: raise ValidationError("The product differs from the source line.")
        tax=get_related(TaxCode,company,item.get("tax"))
        if not tax and not source_line and product and product.tax_id:
            tax=product.tax
        line=DocumentLine(company=company,document=d,product=product,account=account,source_line=source_line,
            description=str(item.get("description") or (product.name if product else ""))[:250],
            quantity=qty(item.get("quantity",1)),unit_price=dec(item.get("unit_price",0)),
            discount=dec(item.get("discount",0)),debit=money(item.get("debit",0)),credit=money(item.get("credit",0)))
        if tax:
            line.tax_rate=tax.rate; line.tax_inclusive=tax.inclusive; line.tax_recoverable=tax.recoverable
        elif source_line:
            line.tax_rate=source_line.tax_rate; line.tax_inclusive=source_line.tax_inclusive; line.tax_recoverable=source_line.tax_recoverable
        calculate_line(line)
        line.full_clean()
        line.save()
    d.net=sum((x.net for x in d.lines.all()),ZERO)
    d.tax_total=sum((x.tax_total for x in d.lines.all()),ZERO)
    d.total=d.net+d.tax_total
    if kind in FINANCE_AMOUNT:
        d.total=money(header.get("amount",0));d.net=d.total
    if kind in ("journal","opening") and not d.lines.filter(product__isnull=False).exists():
        d.total=sum((x.debit for x in d.lines.all()),ZERO); d.net=d.total
    d.save()
    audit(company,user,"document.created",d,number=d.number,kind=kind)
    return d

FINANCE_AMOUNT={"receipt","payment","refund","supplier_refund"}
NONFINANCIAL={"quote","sales_order","purchase_order"}
SOURCE_KINDS={
    "sales_order":{"quote"}, "delivery":{"sales_order"}, "invoice":{"delivery"},
    "sales_return":{"delivery"}, "credit":{"invoice"},
    "grn":{"purchase_order"}, "bill":{"grn"}, "purchase_return":{"grn"},
    "supplier_credit":{"purchase_return"},
    "refund":{"receipt","credit"}, "supplier_refund":{"payment","supplier_credit"},
}

def effective_documents():
    # Reversals keep the original entries plus reversing entries in reports,
    # but cease consuming source quantities/allocations.
    return Document.objects.filter(status="posted")

def used_quantity(source_line,kinds):
    return DocumentLine.objects.filter(source_line=source_line,document__kind__in=kinds,document__status="posted").aggregate(v=Sum("quantity"))["v"] or ZERO

def original_amount(doc):
    if doc.kind=="opening" and doc.party:
        code="1200" if doc.party.kind=="customer" else "2000"
        debit=JournalLine.objects.filter(journal__document=doc,account__code=code).aggregate(v=Sum("debit"))["v"] or ZERO
        credit=JournalLine.objects.filter(journal__document=doc,account__code=code).aggregate(v=Sum("credit"))["v"] or ZERO
        return debit-credit if doc.party.kind=="customer" else credit-debit
    return doc.total

def outstanding(doc):
    if doc.status!="posted": return ZERO
    if doc.kind=="expense" and doc.cash_account_id:return ZERO
    settled=Allocation.objects.filter(invoice=doc,payment__status="posted").aggregate(v=Sum("amount"))["v"] or ZERO
    credits=doc.derived.filter(kind="credit",status="posted").aggregate(v=Sum("total"))["v"] or ZERO
    return money(original_amount(doc)-settled-credits)

def available_credit(doc):
    allocated=doc.allocations.aggregate(v=Sum("amount"))["v"] or ZERO
    refunded=doc.derived.filter(kind__in=["refund","supplier_refund"],status="posted").aggregate(v=Sum("total"))["v"] or ZERO
    return money(doc.total-allocated-refunded)

def party_balance(company,party,asof=None):
    code="1200" if party.kind=="customer" else "2000"
    qs=JournalLine.objects.filter(company=company,party=party,account__code=code)
    if asof: qs=qs.filter(journal__date__lte=asof)
    row=qs.aggregate(d=Sum("debit"),c=Sum("credit"))
    result=(row["d"] or ZERO)-(row["c"] or ZERO)
    return money(result if party.kind=="customer" else -result)

def account_by_code(company,code):
    try: return Account.objects.get(company=company,code=code,active=True)
    except Account.DoesNotExist: raise ValidationError(f"Posting account {code} is missing or inactive.")

def write_journal(doc, entries, reversal=False, journal_date=None):
    prepared=[]
    for account,debit,credit,party in entries:
        a=account_by_code(doc.company,account) if isinstance(account,str) else account
        if not a or a.company_id!=doc.company_id or not a.active: raise ValidationError("Invalid posting account.")
        if party and party.company_id!=doc.company_id: raise ValidationError("Invalid ledger party.")
        amount=money(debit)-money(credit)
        if amount:
            prepared.append((a,max(amount,ZERO),max(-amount,ZERO),party))
    if not prepared: return None
    if sum((d-c for _,d,c,_ in prepared),ZERO)!=ZERO: raise ValidationError("This posting does not balance. Nothing has been saved.")
    journal=Journal.objects.create(company=doc.company,document=doc,date=journal_date or doc.date,reversal=reversal)
    for a,d,c,p in prepared:
        JournalLine.objects.create(company=doc.company,journal=journal,account=a,debit=d,credit=c,party=p,memo=doc.number)
    return journal

def move_stock(doc,line,warehouse,change,value=None,reversal=False,movement_date=None):
    if not warehouse or warehouse.company_id!=doc.company_id or not line.product:
        raise ValidationError("A valid product and warehouse are required.")
    change=qty(change); stamp=movement_date or doc.date
    balance,_=StockBalance.objects.select_for_update().get_or_create(company=doc.company,warehouse=warehouse,product=line.product)
    if balance.last_date and stamp<balance.last_date:
        raise ValidationError(f"{line.product.name}: later stock movements exist. Use a current-period correction.")
    if change<0:
        amount=-change
        if amount>balance.quantity: raise ValidationError(f"Insufficient stock for {line.product.name}: {balance.quantity} available.")
        if value is None:
            value=balance.value if amount==balance.quantity else money(balance.average_cost*amount)
        value=-money(abs(value))
    else:
        if value is None: raise ValidationError("An incoming movement needs a valuation.")
        value=money(value)
    if balance.value+value<0: raise ValidationError("This movement would create negative inventory value.")
    balance.quantity+=change
    balance.value+=value
    if balance.quantity==0 and balance.value!=0:
        raise ValidationError("This correction would leave inventory value without quantity. Use a valued stock adjustment.")
    balance.last_date=stamp;balance.save()
    StockMovement.objects.create(company=doc.company,document=doc,line=line,warehouse=warehouse,product=line.product,
                                 date=stamp,quantity=change,value=value,reversal=reversal)
    return abs(value)

def check_period(company,docdate):
    if company.opening_date and docdate<company.opening_date:raise ValidationError("This date is before the company's opening date.")
    period=Period.objects.select_for_update().filter(company=company,start__lte=docdate,end__gte=docdate).first()
    if not period: raise ValidationError("Create a financial period covering this date.")
    if period.closed: raise ValidationError("This financial period is closed.")
    if docdate>today(company): raise ValidationError("Future posting dates are not allowed.")

def needs_approval(doc):
    return doc.kind in {"purchase_order","journal","opening","adjustment","expense"} and doc.total>=doc.company.approval_threshold

@transaction.atomic
def transition(doc,user,action,reason=""):
    company=lock_company(doc.company)
    doc=Document.objects.select_for_update().get(pk=doc.pk,company=company)
    member=require(company,user,"approvals" if action in ("approve","reject") else kind_permission(doc.kind,True),doc)
    current=doc.status
    if action=="submit" and current=="draft": doc.status="submitted"
    elif action in ("approve","reject") and current=="submitted":
        require(company,user,"approvals",doc)
        if action=="reject" and not reason.strip():
            raise ValidationError("Give a reason so the author can correct this document.")
        if doc.created_by_id==user.id and (member.role!="owner" or not reason.strip()):
            raise ValidationError("A different approver is required. An owner override needs a written reason.")
        doc.status="approved" if action=="approve" else "rejected"
        doc.approved_by=user;doc.approved_at=timezone.now()
    elif action=="draft" and current in ("submitted","approved","rejected"):
        doc.status="draft";doc.approved_by=None;doc.approved_at=None
    elif action=="cancel" and current in ("draft","submitted","approved","rejected"):
        doc.status="cancelled"
    else: raise ValidationError("That transition is not available for this document.")
    if reason: doc.reason=reason[:250]
    doc.version+=1;doc.save()
    audit(company,user,"document."+action,doc,previous=current,reason=reason)
    return doc

def validate_source(doc,lines):
    allowed=SOURCE_KINDS.get(doc.kind)
    if doc.kind=="sales_order" and not doc.source: return
    if allowed:
        if not doc.source or doc.source.kind not in allowed or doc.source.status!="posted":
            raise ValidationError("Link a confirmed/posted source document first.")
        if doc.party_id != doc.source.party_id: raise ValidationError("The party must match the source document.")
        if doc.date<doc.source.date:raise ValidationError("A linked document cannot be dated before its source.")
        requested={}
        for line in lines:
            if line.source_line_id in requested:raise ValidationError("Use one row per source line; combine repeated quantities.")
            requested[line.source_line_id]=requested.get(line.source_line_id,ZERO)+line.quantity
        for line in lines:
            src=line.source_line
            if not src or src.document_id!=doc.source_id or src.product_id!=line.product_id:
                raise ValidationError("Every line must link to the matching source line.")
            available=src.quantity-used_quantity(src,[doc.kind])
            if doc.kind=="bill":
                returned=DocumentLine.objects.filter(source_line=src,document__kind="purchase_return",document__status="posted")
                before=sum((dec(x.document.metadata.get("return_before",{}).get(str(x.pk),0)) for x in returned.select_related("document")),ZERO)
                available-=before
            if requested[src.pk]>available: raise ValidationError(f"{line.description}: quantity exceeds the remaining source quantity ({available}).")
        if doc.kind in ("delivery","invoice","sales_return","grn","bill","purchase_return"):
            if doc.kind not in ("delivery","grn") and doc.warehouse_id!=doc.source.warehouse_id:
                raise ValidationError("Use the source document's warehouse.")

def validate_post(doc,user,lines,override):
    require(doc.company,user,kind_permission(doc.kind,True),doc)
    check_period(doc.company,doc.date)
    for entity in (doc.party,doc.branch,doc.warehouse,doc.destination):
        if entity and not entity.active:
            raise ValidationError("An archived party or location cannot be used for a new posting.")
    if any(line.product and not line.product.active for line in lines):
        raise ValidationError("An archived product cannot be posted.")
    if doc.status not in ("draft","approved"): raise ValidationError("Only a draft or approved document can be posted.")
    if needs_approval(doc) and doc.status!="approved":
        member=membership(doc.company,user)
        if member.role!="owner" or not override.strip():
            raise ValidationError("This document needs approval before posting.")
        audit(doc.company,user,"approval.owner_override",doc,reason=override)
    if doc.kind not in FINANCE_AMOUNT and not lines: raise ValidationError("Add at least one line.")
    if doc.kind in FINANCE_AMOUNT and doc.total<=0: raise ValidationError("The payment amount must be positive.")
    if doc.kind in {"invoice","bill","credit","supplier_credit","receipt","payment","refund","supplier_refund","delivery","grn","sales_return","purchase_return","quote","sales_order","purchase_order"}:
        if not doc.party: raise ValidationError("Choose a customer or supplier.")
        expected="supplier" if doc.kind in {"bill","supplier_credit","payment","supplier_refund","grn","purchase_return","purchase_order"} else "customer"
        if doc.party.kind!=expected: raise ValidationError(f"This transaction needs a {expected}.")
    if doc.kind=="bill" and not doc.supplier_invoice:
        raise ValidationError("Enter the supplier invoice number before posting.")
    validate_source(doc,lines)
    if doc.cash_account and (not doc.cash_account.cash or not doc.cash_account.active):
        raise ValidationError("Choose an active cash/bank account.")
    if doc.kind in FINANCE_AMOUNT and not doc.cash_account: raise ValidationError("Choose a cash/bank account.")

def allocations_for_payment(doc,user):
    targets=doc.metadata.get("allocations",[])
    if doc.source_id and not targets: targets=[{"invoice":doc.source_id,"amount":str(doc.total)}]
    if not isinstance(targets,list): raise ValidationError("Invalid payment allocations.")
    total=ZERO;seen=set()
    for item in targets:
        invoice=get_related(Document,doc.company,item.get("invoice"))
        amount=money(item.get("amount",0))
        kinds={"invoice","opening"} if doc.kind=="receipt" else {"bill","expense","opening"}
        if not invoice or invoice.kind not in kinds or invoice.status!="posted" or invoice.party_id!=doc.party_id:
            raise ValidationError("Allocate only to this party's posted open documents.")
        if doc.date<invoice.date:raise ValidationError("A payment cannot precede its allocated invoice date.")
        require(doc.company,user,kind_permission(invoice.kind),invoice)
        if invoice.pk in seen or amount<=0 or amount>max(outstanding(invoice),ZERO):
            raise ValidationError("Duplicate, invalid or excessive payment allocation.")
        seen.add(invoice.pk);total+=amount
        if total>doc.total: raise ValidationError("Allocated amount exceeds this payment.")
        Allocation.objects.create(company=doc.company,payment=doc,invoice=invoice,amount=amount,date=doc.date)
    doc.metadata["unapplied"]=str(doc.total-total)

def returned_cost(doc,line):
    src=line.source_line
    original=StockMovement.objects.filter(document=src.document,line=src,quantity__lt=0,reversal=False).first()
    if not original: raise ValidationError("Original issue cost is unavailable.")
    used=used_quantity(src,["sales_return"])
    total=abs(original.value)
    if used+line.quantity==src.quantity:
        prior=ZERO
        for previous in DocumentLine.objects.filter(source_line=src,document__kind="sales_return",document__status="posted").select_related("document"):
            saved=previous.document.metadata.get("return_cost",{}).get(str(previous.pk))
            if saved is not None: prior+=dec(saved)
            elif previous.document.metadata.get("restock",True):
                prior+=StockMovement.objects.filter(line=previous,reversal=False).aggregate(v=Sum("value"))["v"] or ZERO
            else: prior+=money(total*previous.quantity/src.quantity)
        return total-prior
    return money(total*line.quantity/src.quantity)

def receipt_clearing(src,quantity):
    original=StockMovement.objects.get(line=src,document=src.document,reversal=False).value
    consumed_qty=ZERO;consumed_value=ZERO
    prior=DocumentLine.objects.filter(source_line=src,document__status="posted",document__kind__in=["bill","purchase_return"]).select_related("document")
    for line in prior:
        metadata=line.document.metadata
        quantity_used=line.quantity if line.document.kind=="bill" else dec(metadata.get("return_before",{}).get(str(line.pk),0))
        consumed_qty+=quantity_used
        consumed_value+=dec(metadata.get("grni_clearing",{}).get(str(line.pk),money(src.unit_cost*quantity_used)))
    if consumed_qty+quantity==src.quantity:return original-consumed_value
    return money(original*quantity/src.quantity)

@transaction.atomic
def post_document(document,user,key,override=""):
    company=lock_company(document.company)
    doc=Document.objects.select_for_update().select_related("company","party","warehouse","source","cash_account").get(pk=document.pk,company=company)
    require(company,user,kind_permission(doc.kind,True),doc)
    if not key or len(key)>100: raise ValidationError("A valid request key is required.")
    fingerprint=hashlib.sha256(f"post:{doc.pk}:{doc.version}".encode()).hexdigest()
    prior=Idempotency.objects.filter(company=company,key=key).first()
    if prior:
        if prior.fingerprint!=fingerprint or prior.document_id!=doc.pk: raise ValidationError("This request key was already used for another action.")
        return doc
    if doc.status=="posted": return doc
    lines=list(doc.lines.select_related("product","source_line","source_line__document","account"))
    validate_post(doc,user,lines,override)
    entries=[]
    with posting_write():
        p=doc.party
        k=doc.kind
        if k=="grn":
            cost=ZERO
            for line in lines:
                value=line.net+(ZERO if line.tax_recoverable else line.tax_total)
                move_stock(doc,line,doc.warehouse,line.quantity,value)
                line.unit_cost=(value/line.quantity).quantize(Decimal(".000001"));line.save(update_fields=["unit_cost"])
                cost+=value
            entries=[("1300",cost,0,None),("2100",0,cost,None)]
        elif k=="delivery":
            cost=ZERO
            for line in lines:
                value=move_stock(doc,line,doc.warehouse,-line.quantity)
                line.unit_cost=(value/line.quantity).quantize(Decimal(".000001"));line.save(update_fields=["unit_cost"]);cost+=value
            entries=[("5000",cost,0,None),("1300",0,cost,None)]
        elif k=="invoice":
            if p.credit_limit and party_balance(company,p)+doc.total>p.credit_limit:
                if membership(company,user).role not in ("owner","manager") or not override.strip():
                    raise ValidationError("This invoice exceeds the customer credit limit. An authorized override reason is required.")
                audit(company,user,"credit_limit.override",doc,reason=override)
            entries=[("1200",doc.total,0,p),("4000",0,doc.net,None),("2200",0,doc.tax_total,None)]
        elif k=="bill":
            doc.metadata["grni_clearing"]={str(x.pk):str(receipt_clearing(x.source_line,x.quantity)) for x in lines}
            clearing=sum((dec(v) for v in doc.metadata["grni_clearing"].values()),ZERO)
            input_tax=sum((x.tax_total for x in lines if x.tax_recoverable),ZERO)
            variance=doc.total-input_tax-clearing
            entries=[("2100",clearing,0,None),("1500",input_tax,0,None),("5100",variance,0,None),("2000",0,doc.total,p)]
        elif k=="sales_return":
            value=ZERO
            doc.metadata["return_cost"]={str(line.pk):str(returned_cost(doc,line)) for line in lines}
            if doc.metadata.get("restock",True):
                for line in lines:
                    cost=dec(doc.metadata["return_cost"][str(line.pk)])
                    value+=move_stock(doc,line,doc.warehouse,line.quantity,cost)
                entries=[("1300",value,0,None),("5000",0,value,None)]
        elif k=="credit":
            credit_total=doc.source.derived.filter(kind="credit",status="posted").aggregate(v=Sum("total"))["v"] or ZERO
            if credit_total+doc.total>doc.source.total: raise ValidationError("Credits exceed the original invoice.")
            entries=[("4100",doc.net,0,None),("2200",doc.tax_total,0,None),("1200",0,doc.total,p)]
        elif k in ("receipt","payment"):
            allocations_for_payment(doc,user)
            entries=[(doc.cash_account,doc.total,0,None),("1200",0,doc.total,p)] if k=="receipt" else [("2000",doc.total,0,p),(doc.cash_account,0,doc.total,None)]
        elif k in ("refund","supplier_refund"):
            if doc.total>max(-party_balance(company,p),ZERO): raise ValidationError("Refund exceeds the party's available credit.")
            if doc.total>available_credit(doc.source):raise ValidationError("Refund exceeds the selected source's remaining credit.")
            entries=[("1200",doc.total,0,p),(doc.cash_account,0,doc.total,None)] if k=="refund" else [(doc.cash_account,doc.total,0,None),("2000",0,doc.total,p)]
        elif k=="purchase_return":
            current=ZERO;before=ZERO;after=ZERO
            doc.metadata["return_before"]={};doc.metadata["return_after"]={};doc.metadata["grni_clearing"]={};doc.metadata["return_clearing"]={}
            for line in lines:
                src=line.source_line
                billed=used_quantity(src,["bill"])
                previous=DocumentLine.objects.filter(source_line=src,document__kind="purchase_return",document__status="posted").select_related("document")
                prev_before=sum((dec(x.document.metadata.get("return_before",{}).get(str(x.pk),0)) for x in previous),ZERO)
                before_qty=min(line.quantity,max(src.quantity-billed-prev_before,ZERO))
                after_qty=line.quantity-before_qty
                doc.metadata["return_before"][str(line.pk)]=str(before_qty)
                doc.metadata["return_after"][str(line.pk)]=str(after_qty)
                before_value=receipt_clearing(src,before_qty) if before_qty else ZERO
                after_value=money(src.unit_cost*after_qty)
                doc.metadata["grni_clearing"][str(line.pk)]=str(before_value)
                doc.metadata["return_clearing"][str(line.pk)]=str(after_value)
                before+=before_value;after+=after_value
                current+=move_stock(doc,line,doc.warehouse,-line.quantity)
                line.unit_cost=src.unit_cost;line.save(update_fields=["unit_cost"])
            entries=[("2100",before,0,None),("1310",after,0,None),("1300",0,current,None),("5100",current-before-after,0,None)]
        elif k=="supplier_credit":
            clearing=ZERO
            doc.metadata["supplier_clearing"]={}
            for line in lines:
                src=line.source_line
                eligible=dec(doc.source.metadata.get("return_after",{}).get(str(src.pk),0))
                if line.quantity+used_quantity(src,["supplier_credit"])>eligible:
                    raise ValidationError("Only returned quantities from billed receipts can receive a supplier credit.")
                original=dec(doc.source.metadata.get("return_clearing",{}).get(str(src.pk),money(src.unit_cost*eligible)))
                used=used_quantity(src,["supplier_credit"])
                if used+line.quantity==eligible:
                    prior_lines=DocumentLine.objects.filter(source_line=src,document__kind="supplier_credit",document__status="posted").select_related("document")
                    prior_value=sum((dec(x.document.metadata.get("supplier_clearing",{}).get(str(x.pk),money(src.unit_cost*x.quantity))) for x in prior_lines),ZERO)
                    amount=original-prior_value
                else:amount=money(original*line.quantity/eligible)
                doc.metadata["supplier_clearing"][str(line.pk)]=str(amount);clearing+=amount
            tax=sum((x.tax_total for x in lines if x.tax_recoverable),ZERO)
            entries=[("2000",doc.total,0,p),("1310",0,clearing,None),("1500",0,tax,None),("5100",0,doc.total-tax-clearing,None)]
        elif k=="transfer":
            if not doc.warehouse or not doc.destination or doc.warehouse_id==doc.destination_id:
                raise ValidationError("Choose different source and destination warehouses.")
            for line in lines:
                cost=move_stock(doc,line,doc.warehouse,-line.quantity)
                move_stock(doc,line,doc.destination,line.quantity,cost)
        elif k=="adjustment":
            if not doc.reason: raise ValidationError("Stock adjustments require a reason.")
            increase=doc.metadata.get("direction","in")=="in"
            value=ZERO
            for line in lines:
                value+=move_stock(doc,line,doc.warehouse,line.quantity if increase else -line.quantity,line.net if increase else None)
            entries=[("1300",value if increase else -value,0,None),("5200",0,value if increase else -value,None)]
        elif k=="expense":
            if not doc.cash_account and (not p or p.kind!="supplier"): raise ValidationError("Choose a cash/bank account or a supplier.")
            for line in lines:
                if not line.account or line.account.kind!="expense" or line.account.control: raise ValidationError("Choose an ordinary expense account.")
                entries.append((line.account,line.net+(0 if line.tax_recoverable else line.tax_total),0,None))
                if line.tax_recoverable: entries.append(("1500",line.tax_total,0,None))
            entries.append((doc.cash_account if doc.cash_account else "2000",0,doc.total,None if doc.cash_account else p))
        elif k in ("journal","opening"):
            for line in lines:
                if line.product and k=="opening":
                    value=move_stock(doc,line,doc.warehouse,line.quantity,line.net)
                    entries.extend([("1300",value,0,None),("3000",0,value,None)])
                    continue
                if not line.account or (line.debit<=0 and line.credit<=0) or (line.debit and line.credit):
                    raise ValidationError("Journal lines need an account and exactly one positive debit or credit.")
                if line.account.control:
                    if k!="opening" or line.account.code not in ("1200","2000") or not p:
                        raise ValidationError("Use the appropriate subledger workflow for control accounts.")
                    if (line.account.code=="1200") != (p.kind=="customer"): raise ValidationError("Opening account does not match the party.")
                entries.append((line.account,line.debit,line.credit,p if line.account.control else None))
        elif k not in NONFINANCIAL:
            raise ValidationError("Unsupported posting type.")
        write_journal(doc,entries)
        doc.status="posted";doc.posted_at=timezone.now()
        doc.metadata["party_snapshot"]={"name":p.name,"address":p.address,"tax_number":p.tax_number} if p else {}
        doc.metadata["company_snapshot"]={"name":company.name,"address":company.address,"tax_number":company.tax_number,"currency":company.currency}
        doc.save()
        Idempotency.objects.create(company=company,key=key,fingerprint=fingerprint,document=doc)
        audit(company,user,"document.posted",doc,number=doc.number,total=str(doc.total))
    return doc

@transaction.atomic
def reverse_document(document,user,reason,reversal_date=None):
    company=lock_company(document.company)
    doc=Document.objects.select_for_update().get(pk=document.pk,company=company)
    require(company,user,"accounting.write",doc)
    if not reason.strip(): raise ValidationError("Give a reason for this reversal.")
    if doc.status!="posted": raise ValidationError("Only a posted document can be reversed once.")
    reversal_date=reversal_date or today(company);check_period(company,reversal_date)
    if doc.derived.filter(status="posted").exists() or doc.settlements.filter(payment__status="posted").exists():
        raise ValidationError("Reverse dependent documents and payments first.")
    if doc.kind=="bill" and doc.source.derived.filter(kind="purchase_return",status="posted").exists():
        raise ValidationError("Reverse returns from this receipt before reversing its supplier bill.")
    matched=BankStatementRow.objects.filter(match__journal__document=doc).exists()
    if matched: raise ValidationError("Unmatch the reconciled bank entry before reversing.")
    with posting_write():
        entries=[]
        for entry in JournalLine.objects.filter(journal__document=doc,journal__reversal=False).select_related("account","party"):
            entries.append((entry.account,entry.credit,entry.debit,entry.party))
        # Reverse in reverse movement order so a transfer is undone safely.
        for movement in doc.movements.filter(reversal=False).select_related("line","warehouse").order_by("-id"):
            move_stock(doc,movement.line,movement.warehouse,-movement.quantity,abs(movement.value),True,reversal_date)
        write_journal(doc,entries,True,reversal_date)
        doc.status="reversed";doc.reason=reason[:250];doc.save()
        audit(company,user,"document.reversed",doc,reason=reason,date=str(reversal_date))
    return doc

@transaction.atomic
def set_period(company,user,period,closed,reason):
    lock_company(company);require(company,user,"accounting.write")
    if period.company_id!=company.pk: raise ValidationError("Invalid period.")
    if not reason.strip(): raise ValidationError("A reason is required.")
    Period.objects.filter(pk=period.pk,company=company).update(closed=closed)
    audit(company,user,"period.closed" if closed else "period.reopened",period,reason=reason)
