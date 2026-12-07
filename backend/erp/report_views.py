import csv,io,hashlib,json
from datetime import date
from decimal import Decimal
from xml.sax.saxutils import escape
from django.contrib import messages
from django.core.exceptions import ValidationError,PermissionDenied
from django.db import transaction,IntegrityError
from django.db.models import Sum,Q
from django.http import HttpResponse,FileResponse,Http404
from django.shortcuts import redirect,get_object_or_404
from .api import render_api as render
from django.urls import reverse
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate,Table,TableStyle,Paragraph,Spacer
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from django.conf import settings
from .views import workspace_required,date_range,error_text,paginate,master_permission,positive_id
from .models import *
from .forms import MASTER_FIELDS,master_form
from .permissions import *
from .services.core import *
from .services.reports import *
from .services.operations import match_statement

REPORTS=[
    ("sales","Sales register","Invoices, customers and current document status","sales.view"),
    ("purchases","Purchase register","Supplier bills and settlement balances","purchases.view"),
    ("stock","Inventory valuation","Quantities and carrying values by warehouse","inventory.view"),
    ("movements","Stock movement history","Receipts, dispatches, returns and transfers","inventory.view"),
    ("trial","Trial balance","Debit and credit balances from posted journals","reports.financial"),
    ("pl","Profit & loss","Revenue, costs and operating results","reports.financial"),
    ("balance","Balance sheet","Assets, liabilities and equity at a date","reports.financial"),
    ("ledger","General ledger","Opening, transaction and closing balances","reports.financial"),
    ("receivables","Receivables aging","Customer balances and overdue invoices","reports.financial"),
    ("payables","Payables aging","Supplier dues, aging and unapplied credits","reports.financial"),
    ("expenses","Expense analysis","Costs grouped by general-ledger account","reports.financial"),
    ("tax","Recorded tax","Input and output tax ledger balances","reports.financial"),
]

@workspace_required("reports.view")
def reports(request):
    available=[{"key":k,"title":title,"description":desc} for k,title,desc,perm in REPORTS
               if permits(request.member,perm) and (perm!="reports.financial" or full_finance_access(request.member))]
    return render(request,"erp/reports.html",{"title":"Reports","reports":available})

@workspace_required("reports.view")
def report_detail(request,key):
    report=next((r for r in REPORTS if r[0]==key),None)
    if not report:raise Http404()
    require(request.company,request.user,report[3])
    if report[3]=="reports.financial" and not full_finance_access(request.member):raise PermissionDenied("Company-wide financial reports require unrestricted location access.")
    try:start,end=date_range(request,request.company)
    except ValidationError as e:messages.error(request,error_text(e));return redirect("reports")
    c=request.company;rows=[];headers=[];money_columns=[];note="";account=None
    if key in ("sales","purchases"):
        kind="invoice" if key=="sales" else "bill"
        headers=["Date","Document","Party","Current status","Invoice total","Open now"]
        money_columns=[4,5]
        for d in documents(request.member).filter(kind=kind,date__range=(start,end),posted_at__isnull=False).select_related("party").order_by("date","id"):
            rows.append([d.date,d.number,d.party.name,d.get_status_display(),d.total,outstanding(d)])
        note="The register shows original invoices and their current status. Use the general ledger for historical balances and net reversal effects."
    elif key=="stock":
        headers=["Warehouse","SKU","Product","Quantity","Value"];money_columns=[4]
        query=StockMovement.objects.filter(company=c,warehouse__in=warehouses(request.member),date__lte=end)
        grouped=query.values("warehouse__name","product__sku","product__name").annotate(q=Sum("quantity"),v=Sum("value")).order_by("warehouse__name","product__name")
        rows=[[r["warehouse__name"],r["product__sku"],r["product__name"],r["q"],r["v"]] for r in grouped]
        note="Valuation includes all stock movements up to the selected end date."
    elif key=="movements":
        headers=["Date","Document","Warehouse","Product","Quantity","Value"];money_columns=[5]
        movements=StockMovement.objects.filter(company=c,warehouse__in=warehouses(request.member),date__range=(start,end)).select_related("document","warehouse","product").order_by("date","id")
        rows=[[m.date,m.document.number,m.warehouse.name,m.product.name,m.quantity,m.value] for m in movements]
    elif key=="trial":
        headers=["Code","Account","Debit","Credit"];money_columns=[2,3]
        tb=trial_balance(c,end)
        rows=[[x["account"].code,x["account"].name,x["debit"],x["credit"]] for x in tb]
        rows.append(["","Total",sum(x["debit"] for x in tb),sum(x["credit"] for x in tb)])
    elif key=="pl":
        headers=["Account","Amount"];money_columns=[1]
        entries=JournalLine.objects.filter(company=c,journal__date__range=(start,end))
        for kind,title in [("income","Income"),("expense","Expenses")]:
            for a in Account.objects.filter(company=c,kind=kind):
                balance=signed(entries.filter(account=a))*(-1 if kind=="income" else 1)
                if balance:rows.append([a.name,balance])
        f=financial(c,start,end)
        rows += [["Gross profit",f["gross_profit"]],["Net profit / (loss)",f["profit"]]]
        note="Gross profit is net sales less cost of goods sold. Net profit includes all recorded income and expenses."
    elif key=="balance":
        headers=["Section","Account","Amount"];money_columns=[2]
        tb=trial_balance(c,end);assets=ZERO;liabilities=ZERO;equity=ZERO
        for x in tb:
            a=x["account"]
            if a.kind in ("asset","liability","equity"):
                amount=x["balance"] if a.kind=="asset" else -x["balance"]
                if amount:rows.append([a.get_kind_display(),a.name,amount])
                if a.kind=="asset":assets+=amount
                elif a.kind=="liability":liabilities+=amount
                else:equity+=amount
        earnings=financial(c,None,end)["profit"]
        rows += [["Equity","Accumulated earnings",earnings],["Total","Assets",assets],
                 ["Total","Liabilities and equity",liabilities+equity+earnings],["Check","Difference",assets-liabilities-equity-earnings]]
    elif key=="ledger":
        account=get_object_or_404(Account,company=c,pk=positive_id(request.GET["account"])) if request.GET.get("account") else Account.objects.filter(company=c,code="1100").first()
        opening,details,closing=ledger_rows(c,account,start=start,end=end)
        headers=["Date","Document","Account","Debit","Credit","Running balance"];money_columns=[3,4,5]
        rows=[[start,"Opening balance",str(account),ZERO,ZERO,opening]]
        rows += [[x["line"].journal.date,x["line"].journal.document.number,x["line"].account.name,x["line"].debit,x["line"].credit,x["balance"]] for x in details]
        rows.append([end,"Closing balance",str(account),ZERO,ZERO,closing])
    elif key in ("receivables","payables"):
        headers=["Party","Not due","1–30 days","31–60 days","61–90 days","90+ days","Unapplied credits","Net balance"]
        money_columns=list(range(1,8))
        rows=[[x["party"].name,*x["buckets"],x["credits"],x["balance"]] for x in aging(c,"customer" if key=="receivables" else "supplier",end)]
        note="Aging uses the end date. Unapplied credits reconcile open documents to the party subledger; negative net balances are party credits."
    elif key in ("expenses","tax"):
        headers=["Code","Account","Debit","Credit","Net debit balance"];money_columns=[2,3,4]
        qs=JournalLine.objects.filter(company=c,journal__date__range=(start,end))
        accounts=Account.objects.filter(company=c,kind="expense") if key=="expenses" else Account.objects.filter(company=c,code__in=["1500","2200"])
        for a in accounts:
            totals=qs.filter(account=a).aggregate(d=Sum("debit"),c=Sum("credit"))
            d=totals["d"] or ZERO;cr=totals["c"] or ZERO
            rows.append([a.code,a.name,d,cr,d-cr])
        if key=="tax":note="These are configured tax ledger entries, not a statutory tax return or compliance certification."
    if request.GET.get("export") == "pdf":
        require(c, request.user, "exports")
        audit(c, request.user, "report.exported", report=key, format="pdf", start=str(start), end=str(end))
        return pdf_response(report[1], c, headers, rows, f"Period: {start} to {end}. {note}", f"ledger-{key}-{end}.pdf")
    if request.GET.get("export")=="csv":
        require(c,request.user,"exports")
        audit(c,request.user,"report.exported",report=key,start=str(start),end=str(end))
        response=HttpResponse(csv_content(headers,rows),content_type="text/csv; charset=utf-8")
        response["Content-Disposition"]=f'attachment; filename="ledger-{key}-{end}.csv"'
        return response
    page=paginate(request,rows,50)
    return render(request,"erp/report_detail.html",{"title":report[1],"key":key,"headers":headers,"rows":page.object_list,"page":page,
        "money_columns":money_columns,"note":note,"start":start,"end":end,"account":account,
        "accounts":Account.objects.filter(company=c,active=True) if key=="ledger" else []})

@workspace_required()
def party_statement(request,pk):
    party=get_object_or_404(Party,company=request.company,pk=pk)
    require(request.company,request.user,"customers.view" if party.kind=="customer" else "suppliers.view")
    if request.member.branches.exists() or request.member.warehouses.exists():
        raise PermissionDenied("Full statements require unrestricted company location access.")
    try:start,end=date_range(request,request.company)
    except ValidationError as e:messages.error(request,error_text(e));return redirect("dashboard")
    opening,details,closing=ledger_rows(request.company,party=party,start=start,end=end)
    headers=["Date","Document","Debit","Credit","Running balance"]
    rows=[[start,"Opening",ZERO,ZERO,opening]]+[[x["line"].journal.date,x["line"].journal.document.number,x["line"].debit,x["line"].credit,x["balance"]] for x in details]+[[end,"Closing",ZERO,ZERO,closing]]
    if request.GET.get("export") in ("csv","pdf"):
        require(request.company,request.user,"exports")
        audit(request.company,request.user,"statement.exported",party,format=request.GET["export"])
        if request.GET["export"]=="pdf":
            return pdf_response(f"Statement — {party.name}",request.company,headers,rows,
                f"Period: {start} to {end}. Debit-positive running balance; supplier dues are normally credit balances.","statement.pdf")
        response=HttpResponse(csv_content(headers,rows),content_type="text/csv")
        response["Content-Disposition"]='attachment; filename="statement.csv"';return response
    page=paginate(request,rows,50)
    return render(request,"erp/report_detail.html",{"title":party.name+" · statement","headers":headers,"rows":page.object_list,"page":page,"money_columns":[2,3,4],
        "start":start,"end":end,"statement":True,"note":"Debit-positive running balance. Customer dues are positive; supplier dues are normally negative."})

def pdf_response(title,company,headers,rows,note,filename):
    buffer=io.BytesIO()
    document=SimpleDocTemplate(buffer,pagesize=A4,rightMargin=17*mm,leftMargin=17*mm,topMargin=17*mm,bottomMargin=17*mm)
    styles=getSampleStyleSheet()
    if 'LedgerSans' not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont('LedgerSans',str(settings.BASE_DIR/'assets/fonts/DejaVuSans.ttf')))
        pdfmetrics.registerFont(TTFont('LedgerBold',str(settings.BASE_DIR/'assets/fonts/DejaVuSans-Bold.ttf')))
    styles['Title'].fontName='LedgerBold';styles['Heading2'].fontName='LedgerBold'
    styles.add(ParagraphStyle(name="SmallLedger",fontName='LedgerSans',fontSize=8,leading=11))
    def para(v):
        if isinstance(v,Decimal):v=f"{v:,.2f}"
        return Paragraph(escape(str(v or "")),styles["SmallLedger"])
    content=[Paragraph(escape(company.name),styles["Title"]),Paragraph(escape(title),styles["Heading2"]),Spacer(1,6*mm),
             Paragraph(escape(note),styles["SmallLedger"]),Spacer(1,6*mm)]
    data=[[para(h) for h in headers]]+[[para(v) for v in row] for row in rows]
    widths=[document.width*.30]+[document.width*.70/(len(headers)-1)]*(len(headers)-1)
    table=Table(data,colWidths=widths,repeatRows=1,hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#dff2ec")),("VALIGN",(0,0),(-1,-1),"TOP"),
        ("LINEBELOW",(0,0),(-1,0),.6,colors.HexColor("#118568")),("BOTTOMPADDING",(0,0),(-1,-1),8),
        ("TOPPADDING",(0,0),(-1,-1),8),("LINEBELOW",(0,1),(-1,-1),.2,colors.HexColor("#e1e6ed")),
    ]))
    content.append(table)
    def footer(canvas,doc):
        canvas.setFont("LedgerSans",8);canvas.setFillColor(colors.HexColor("#657484"))
        canvas.drawString(17*mm,10*mm,"Ledger ERP Lite · "+company.currency)
        canvas.drawRightString(193*mm,10*mm,f"Page {doc.page}")
    document.build(content,onFirstPage=footer,onLaterPages=footer)
    buffer.seek(0)
    return FileResponse(buffer,as_attachment=True,filename=filename,content_type="application/pdf")

@workspace_required()
def document_print(request,pk):
    doc=get_object_or_404(documents(request.member).select_related("party","warehouse"),pk=pk)
    require(request.company,request.user,kind_permission(doc.kind),doc)
    if request.GET.get("format")=="pdf":
        require(request.company,request.user,"exports")
        rows=[[x.description,x.quantity,x.unit_price,x.net,x.tax_total,x.total] for x in doc.lines.all()]
        if not rows:rows=[["Payment",1,doc.total,doc.total,ZERO,doc.total]]
        rows.append(["Total","","",doc.net,doc.tax_total,doc.total])
        party=doc.metadata.get("party_snapshot") or ({"name":doc.party.name,"address":doc.party.address} if doc.party else {})
        company_snapshot=doc.metadata.get("company_snapshot",{})
        # A lightweight copy preserves historical branding without mutating the company.
        import copy
        display_company=copy.copy(request.company)
        for attr in ("name","address","currency"):
            if company_snapshot.get(attr):setattr(display_company,attr,company_snapshot[attr])
        audit(request.company,request.user,"document.pdf_exported",doc)
        return pdf_response(doc.get_kind_display()+" "+doc.number,display_company,
            ["Description","Qty","Unit price","Net","Tax","Total"],rows,
            f"Date: {doc.date} | Status: {doc.get_status_display()} | {party.get('name','')} | {party.get('address','')}",
            doc.number+".pdf")
    return render(request,"erp/print.html",{"doc":doc,"lines":doc.lines.all(),
        "party_snapshot":doc.metadata.get("party_snapshot",{}),"company_snapshot":doc.metadata.get("company_snapshot",{})})

@workspace_required("imports")
def import_master(request,key):
    if key not in ("products","customers","suppliers"):raise Http404()
    require(request.company,request.user,master_permission(key,True))
    columns=["sku","name","category","unit","barcode","sale_price","reorder_level"] if key=="products" else ["name","email","phone","address","tax_number","terms_days"]
    if request.GET.get("template"):
        values=["SKU-001","Sample product","General","unit","","250","10"] if key=="products" else ["Sample business","contact@example.test","","Lahore","","30"]
        response=HttpResponse(csv_content(columns,[values]),content_type="text/csv")
        response["Content-Disposition"]=f'attachment; filename="{key}-import-template.csv"';return response
    preview=None;errors=[];token=None
    storage_key=f"import:{request.company.pk}:{key}"
    if request.method=="POST":
        try:
            if request.POST.get("action")=="commit":
                stored=request.session.get(storage_key)
                if not stored or stored["token"]!=request.POST.get("token") or timezone.now().timestamp()-stored["created"]>900:
                    raise ValidationError("This preview expired. Upload the CSV again.")
                with transaction.atomic():
                    lock_company(request.company)
                    for row in stored["rows"]:
                        row=dict(row,active=True)
                        form=master_form(key,request.company,row)
                        if not form.is_valid():raise ValidationError("The data changed since preview. Upload and review again.")
                        obj=form.save(commit=False);obj.full_clean();obj.save()
                    audit(request.company,request.user,"import.completed",kind=key,count=len(stored["rows"]))
                request.session.pop(storage_key,None);messages.success(request,"Import completed.")
                return redirect("master_list",key=key)
            file=request.FILES.get("file")
            if not file or file.size>1024*1024:raise ValidationError("Choose a UTF-8 CSV file up to 1 MB.")
            reader=csv.DictReader(io.StringIO(file.read().decode("utf-8-sig")))
            if not reader.fieldnames or not {"name"}.issubset(reader.fieldnames) or (key=="products" and "sku" not in reader.fieldnames):
                raise ValidationError("Required CSV columns are missing. Download the template.")
            preview=[];seen=set()
            for index,row in enumerate(reader,2):
                if index>1001:raise ValidationError("Import at most 1,000 records at a time.")
                cleaned={k:(row.get(k) or "").strip() for k in columns}
                if key=="products":
                    cleaned["sale_price"]=cleaned["sale_price"] or "0";cleaned["reorder_level"]=cleaned["reorder_level"] or "5"
                    cleaned["category"]=cleaned["category"] or "General";cleaned["unit"]=cleaned["unit"] or "unit"
                else:cleaned["terms_days"]=cleaned["terms_days"] or "30";cleaned["credit_limit"]="0"
                identity=cleaned["sku" if key=="products" else "name"].casefold()
                if identity in seen:errors.append(f"Row {index}: duplicate code/name in this file.")
                seen.add(identity)
                form=master_form(key,request.company,dict(cleaned,active=True))
                if not form.is_valid():errors.append(f"Row {index}: "+"; ".join(f"{k}: {', '.join(v)}" for k,v in form.errors.items()))
                else:
                    try:form.instance.full_clean()
                    except ValidationError as e:errors.append(f"Row {index}: "+error_text(e))
                preview.append(cleaned)
            if not preview:raise ValidationError("The file contains no records.")
            if not errors:
                import secrets
                token=secrets.token_urlsafe(24)
                request.session[storage_key]={"rows":preview,"token":token,"created":timezone.now().timestamp()}
            else:request.session.pop(storage_key,None)
        except (ValidationError,IntegrityError,UnicodeDecodeError,csv.Error) as e:errors.append(error_text(e))
    return render(request,"erp/import.html",{"title":"Import "+key,"key":key,"columns":columns,"preview":preview,"errors":errors,"token":token})

@workspace_required("accounting.write")
def bank_reconciliation(request):
    if not full_finance_access(request.member):raise PermissionDenied("Reconciliation requires unrestricted financial access.")
    c=request.company
    accounts=Account.objects.filter(company=c,cash=True,active=True)
    account=get_object_or_404(accounts,pk=positive_id(request.GET["account"])) if request.GET.get("account") else accounts.first()
    errors=[]
    if request.method=="POST":
        try:
            action=request.POST.get("action")
            if action in ("match","unmatch"):
                row=get_object_or_404(BankStatementRow,company=c,account=account,pk=positive_id(request.POST.get("row")))
                entry=get_object_or_404(JournalLine,company=c,account=account,pk=positive_id(request.POST.get("entry"))) if action=="match" else None
                match_statement(c,request.user,row,entry);messages.success(request,"Reconciliation updated.")
                return redirect(request.get_full_path())
            if action=="import":
                file=request.FILES.get("file")
                if not file or file.size>1024*1024:raise ValidationError("Choose a UTF-8 CSV file up to 1 MB.")
                reader=csv.DictReader(io.StringIO(file.read().decode("utf-8-sig")))
                if not reader.fieldnames or not {"date","reference","amount"}.issubset(reader.fieldnames):
                    raise ValidationError("CSV columns must include date, reference and amount.")
                parsed=[]
                for i,item in enumerate(reader,2):
                    if i>1001:raise ValidationError("Import at most 1,000 statement rows.")
                    stamp=date.fromisoformat(item["date"]);amount=money(item["amount"]);ref=item["reference"].strip()
                    if not ref or len(ref)>120 or not amount:raise ValidationError(f"Row {i}: enter a reference and a non-zero signed amount.")
                    parsed.append((stamp,ref,amount))
                with transaction.atomic():
                    lock_company(c)
                    inserted=0
                    for stamp,ref,amount in parsed:
                        digest=hashlib.sha256(f"{stamp}|{ref}|{amount}".encode()).hexdigest()
                        _,created=BankStatementRow.objects.get_or_create(company=c,account=account,fingerprint=digest,
                            defaults={"date":stamp,"reference":ref,"amount":amount})
                        inserted+=int(created)
                    audit(c,request.user,"bank.statement_imported",count=inserted,account=account.pk)
                messages.success(request,f"{inserted} rows imported; identical duplicates were skipped.")
                return redirect(request.get_full_path())
            raise ValidationError("Unknown reconciliation action.")
        except (ValidationError,IntegrityError,ValueError,UnicodeDecodeError,csv.Error) as e:errors.append(error_text(e))
    rows=BankStatementRow.objects.filter(company=c,account=account).select_related("match__journal__document").order_by("-date","-id")
    ledger=JournalLine.objects.filter(company=c,account=account,bankstatementrow__isnull=True).select_related("journal__document").order_by("-journal__date")
    try:opening=money(request.GET.get("opening",0));statement_close=money(request.GET.get("closing",0))
    except ValidationError:opening=ZERO;statement_close=ZERO
    movement=rows.aggregate(v=Sum("amount"))["v"] or ZERO
    closing=opening+movement
    return render(request,"erp/reconcile.html",{"title":"Bank reconciliation","accounts":accounts,"account":account,
        "page":paginate(request,rows),"candidates":ledger[:300],"errors":errors,"opening":opening,"closing":statement_close,
        "computed_closing":closing,"difference":closing-statement_close,"ledger_balance":signed(JournalLine.objects.filter(company=c,account=account)),
        "unmatched":rows.filter(match__isnull=True).count()})
