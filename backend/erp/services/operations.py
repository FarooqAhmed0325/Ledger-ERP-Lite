import csv,io,hashlib,json,uuid
from datetime import date
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from erp.models import *
from erp.permissions import require,kind_permission
from .core import *

@transaction.atomic
def revise_document(document,user,header,lines,expected_version):
    company=lock_company(document.company)
    doc=Document.objects.select_for_update().get(company=company,pk=document.pk)
    require(company,user,kind_permission(doc.kind,True),doc)
    if doc.status not in ("draft","rejected","approved","submitted"):
        raise ValidationError("Posted documents must be corrected with a linked reversal.")
    if doc.version!=expected_version: raise ValidationError("Another user changed this document. Reload before editing.")
    if doc.lines.filter(derived_lines__isnull=False).exists(): raise ValidationError("Remove dependent draft documents before editing these lines.")
    doc.status="draft";doc.approved_by=None;doc.approved_at=None
    source=get_related(Document,company,header.get("source"))
    if source: require(company,user,kind_permission(source.kind),source)
    doc.source=source
    for key,model in [("party",Party),("branch",Branch),("warehouse",Warehouse),("destination",Warehouse),("cash_account",Account)]:
        setattr(doc,key,get_related(model,company,header.get(key)))
    if doc.warehouse:doc.branch=doc.warehouse.branch
    if not doc.branch:doc.branch=Branch.objects.filter(company=company,active=True).first()
    for key in ["date","due_date","reference","notes","reason"]:
        if key in header:setattr(doc,key,header[key] or (None if key=="due_date" else ""))
    if doc.kind=="bill":doc.supplier_invoice=header.get("supplier_invoice") or None
    if doc.date>today(company):raise ValidationError("Future-dated transactions are not supported.")
    doc.metadata=header.get("metadata",{})
    require(company,user,kind_permission(doc.kind,True),doc)
    doc.save()
    previous_lines={line.pk:line for line in doc.lines.all()}
    doc.lines.all().delete()
    if len(lines)>200:raise ValidationError("Too many lines.")
    for item in lines:
        product=get_related(Product,company,item.get("product"))
        account=get_related(Account,company,item.get("account"))
        src=get_related(DocumentLine,company,item.get("source_line"))
        if src and (not source or src.document_id!=source.pk or src.product!=product):
            raise ValidationError("Invalid source line.")
        tax=get_related(TaxCode,company,item.get("tax"))
        original=item.get("original_line")
        original_id=original.pk if hasattr(original,"pk") else original
        original=previous_lines.get(original_id)
        if item.get("original_line") and original is None:
            raise ValidationError("The original line does not belong to this document.")
        line=DocumentLine(company=company,document=doc,product=product,account=account,source_line=src,
            description=str(item.get("description") or (product.name if product else ""))[:250],
            quantity=qty(item.get("quantity",1)),unit_price=dec(item.get("unit_price",0)),discount=dec(item.get("discount",0)),
            debit=money(item.get("debit") or 0),credit=money(item.get("credit") or 0))
        if tax:
            line.tax_rate=tax.rate;line.tax_inclusive=tax.inclusive;line.tax_recoverable=tax.recoverable
        elif src:
            line.tax_rate=src.tax_rate;line.tax_inclusive=src.tax_inclusive;line.tax_recoverable=src.tax_recoverable
        elif original and original.product_id==line.product_id:
            line.tax_rate=original.tax_rate;line.tax_inclusive=original.tax_inclusive;line.tax_recoverable=original.tax_recoverable
        elif product and product.tax_id:
            line.tax_rate=product.tax.rate;line.tax_inclusive=product.tax.inclusive;line.tax_recoverable=product.tax.recoverable
        calculate_line(line);line.full_clean();line.save()
    doc.net=sum((x.net for x in doc.lines.all()),ZERO);doc.tax_total=sum((x.tax_total for x in doc.lines.all()),ZERO)
    doc.total=doc.net+doc.tax_total
    if doc.kind in FINANCE_AMOUNT:doc.total=money(header.get("amount",0));doc.net=doc.total
    if doc.kind in ("opening","journal") and not doc.lines.filter(product__isnull=False).exists():
        doc.total=sum((x.debit for x in doc.lines.all()),ZERO);doc.net=doc.total
    doc.version+=1;doc.full_clean();doc.save()
    audit(company,user,"document.revised",doc,version=doc.version,approval_reset=True)
    return doc

@transaction.atomic
def allocate_credit(payment,user,targets,key):
    company=lock_company(payment.company)
    payment=Document.objects.select_for_update().get(company=company,pk=payment.pk)
    require(company,user,"accounting.write",payment)
    if payment.status!="posted" or payment.kind not in ("receipt","payment","supplier_credit"):
        raise ValidationError("Choose a posted receipt, supplier payment or supplier credit.")
    if not key or len(key)>100:raise ValidationError("A valid request key is required.")
    payload=json.dumps(targets,sort_keys=True,default=str)
    fingerprint=hashlib.sha256(("allocate:"+str(payment.pk)+":"+payload).encode()).hexdigest()
    prior=Idempotency.objects.filter(company=company,key=key).first()
    if prior:
        if prior.fingerprint!=fingerprint:raise ValidationError("Request key already used.")
        return
    available=available_credit(payment)
    pending=ZERO
    with posting_write():
        seen=set()
        for target in targets:
            doc=get_related(Document,company,target["invoice"])
            amount=money(target["amount"])
            expected={"invoice","opening"} if payment.kind=="receipt" else {"bill","expense","opening"}
            if not doc or doc.kind not in expected or doc.status!="posted" or doc.party_id!=payment.party_id:
                raise ValidationError("Choose an open document for this party.")
            require(company,user,kind_permission(doc.kind),doc)
            if doc.pk in seen or amount<=0 or amount>outstanding(doc):raise ValidationError("Invalid or excessive allocation.")
            seen.add(doc.pk);pending+=amount
            if pending>available:raise ValidationError("Allocation exceeds available unapplied credit.")
            Allocation.objects.create(company=company,payment=payment,invoice=doc,amount=amount,date=today(company))
        Idempotency.objects.create(company=company,key=key,fingerprint=fingerprint,document=payment)
        audit(company,user,"payment.allocated",payment,amount=str(pending))

@transaction.atomic
def quick_sale(company,user,header,lines,key,paid=0):
    lock_company(company)
    payload=json.dumps({"header":{k:str(v.pk if hasattr(v,"pk") else v) for k,v in header.items()},
                        "lines":[{k:str(v.pk if hasattr(v,"pk") else v) for k,v in l.items()} for l in lines],"paid":str(paid)},sort_keys=True)
    fingerprint=hashlib.sha256(payload.encode()).hexdigest()
    prior=Idempotency.objects.filter(company=company,key="quick:"+key).first()
    if prior:
        if prior.fingerprint!=fingerprint:raise ValidationError("Request key already used for different sale details.")
        return prior.document
    header=dict(header);header.pop("source",None)
    order=create_document(company,user,"sales_order",header,lines);order=post_document(order,user,key+":order")
    def copy_lines(d):
        return [{"product":l.product,"source_line":l,"quantity":l.quantity,"unit_price":l.unit_price,"discount":l.discount} for l in d.lines.all()]
    header["source"]=order
    delivery=create_document(company,user,"delivery",header,copy_lines(order));delivery=post_document(delivery,user,key+":delivery")
    header["source"]=delivery
    invoice=create_document(company,user,"invoice",header,copy_lines(delivery));invoice=post_document(invoice,user,key+":invoice")
    paid=money(paid)
    if paid<0 or paid>invoice.total:raise ValidationError("Payment must be between zero and the invoice total.")
    if paid:
        receipt=create_document(company,user,"receipt",{"date":invoice.date,"party":invoice.party,"source":invoice,
                    "branch":invoice.branch,"cash_account":header.get("cash_account"),"amount":paid},[])
        receipt=post_document(receipt,user,key+":receipt")
    Idempotency.objects.create(company=company,key="quick:"+key,fingerprint=fingerprint,document=invoice)
    return invoice

@transaction.atomic
def match_statement(company,user,row,entry):
    lock_company(company);require(company,user,"accounting.write")
    row=BankStatementRow.objects.select_for_update().get(pk=row.pk,company=company)
    if entry is None:
        row.match=None;row.save();audit(company,user,"bank.unmatched",row);return
    if entry.company_id!=company.pk or entry.account_id!=row.account_id:
        raise ValidationError("Choose a transaction from the same bank account.")
    if entry.debit-entry.credit!=row.amount:raise ValidationError("Statement and ledger amounts must match exactly.")
    if row.match_id or BankStatementRow.objects.filter(match=entry).exists():raise ValidationError("This transaction is already matched.")
    row.match=entry;row.save();audit(company,user,"bank.matched",row,journal_line=entry.pk)
