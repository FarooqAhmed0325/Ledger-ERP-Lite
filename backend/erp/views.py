import csv,io,json,secrets,uuid,hashlib
from pathlib import Path
from functools import wraps
from datetime import date,timedelta
from decimal import Decimal
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate,login,logout,update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError,PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction,IntegrityError
from django.db.models.deletion import ProtectedError
from django.db.models import Sum,Q,Count
from django.http import HttpResponse,FileResponse,Http404,JsonResponse
from django.shortcuts import redirect,get_object_or_404
from .api import render_api as render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from PIL import Image
from .models import *
from .permissions import *
from .forms import *
from .security import check_throttle,start_mfa,verify_mfa,recovery_codes,cipher,client_ip
from .services.core import *
from .services.reports import *
from .services.operations import revise_document,allocate_credit,quick_sale,match_statement

def workspace_required(permission="dashboard"):
    def decorate(view):
        @login_required
        @wraps(view)
        def wrapped(request,*args,**kwargs):
            if not request.company:
                return render(request,"erp/no_workspace.html",status=403)
            require(request.company,request.user,permission)
            return view(request,*args,**kwargs)
        return wrapped
    return decorate

def error_text(error):
    if isinstance(error,ValidationError):return " ".join(error.messages)
    if isinstance(error,IntegrityError):return "This record conflicts with an existing code, invoice number or allocation."
    if isinstance(error,OSError):return "The file could not be read or stored. Check the file and server storage configuration."
    return str(error)

def date_range(request,company):
    end=today(company);start=end-timedelta(days=29)
    try:
        if request.GET.get("start"):start=date.fromisoformat(request.GET["start"])
        if request.GET.get("end"):end=date.fromisoformat(request.GET["end"])
    except ValueError:raise ValidationError("Use valid dates.")
    if start>end or (end-start).days>3660:raise ValidationError("Choose a valid date range of at most 10 years.")
    return start,end

def paginate(request,qs,size=20):return Paginator(qs,size).get_page(request.GET.get("page"))

def positive_id(value):
    try:
        result=int(value)
        if result<1 or result>9223372036854775807:raise ValueError()
        return result
    except (ValueError,TypeError):raise Http404("Record unavailable.")

def sign_in(request):
    if request.user.is_authenticated:return redirect("dashboard")
    email=""
    if request.method=="POST":
        email=request.POST.get("email","").strip().lower()[:254]
        ip=client_ip(request)
        if not check_throttle("login",email,ip):
            messages.error(request,"Too many attempts. Please wait 15 minutes before trying again.")
        else:
            user=authenticate(request,username=email,password=request.POST.get("password","")[:1024])
            if user is None:
                check_throttle("login",email,ip,failed=True)
                messages.error(request,"The email or password is incorrect.")
            elif MFAProfile.objects.filter(user=user,confirmed=True).exists():
                request.session.cycle_key();request.session["mfa_pending"]=user.pk
                request.session["mfa_started"]=timezone.now().timestamp()
                return redirect("mfa_verify")
            else:
                login(request,user);check_throttle("login",email,ip,reset=True)
                for member in Membership.objects.filter(user=user,active=True):
                    audit(member.company,user,"security.login")
                return redirect("dashboard")
    return render(request,"erp/login.html",{"email":email})

@require_POST
def sign_out(request):
    if request.user.is_authenticated and request.company:audit(request.company,request.user,"security.logout")
    logout(request);return redirect("login")

def mfa_verify(request):
    uid=request.session.get("mfa_pending")
    if not uid or timezone.now().timestamp()-request.session.get("mfa_started",0)>300:
        request.session.pop("mfa_pending",None);return redirect("login")
    user=get_object_or_404(User,pk=uid,is_active=True)
    if request.method=="POST":
        ip=client_ip(request)
        if check_throttle("mfa",str(uid),ip) and verify_mfa(user,request.POST.get("token","")):
            login(request,user,backend="django.contrib.auth.backends.ModelBackend")
            request.session.pop("mfa_pending",None);request.session.pop("mfa_started",None)
            check_throttle("mfa",str(uid),ip,reset=True)
            for m in Membership.objects.filter(user=user,active=True):audit(m.company,user,"security.mfa_login")
            return redirect("dashboard")
        check_throttle("mfa",str(uid),ip,failed=True)
        messages.error(request,"Invalid or already used code. Try the next code or a recovery code.")
    return render(request,"erp/mfa_verify.html")

@login_required
def security(request):
    import base64
    profile=MFAProfile.objects.filter(user=request.user).first()
    context={"title":"Account security","profile":profile}
    if request.method=="POST":
        action=request.POST.get("action")
        try:
            if action=="confirm_mfa":
                if not verify_mfa(request.user,request.POST.get("token",""),True):raise ValidationError("Invalid or already used code.")
                context["codes"]=recovery_codes(request.user)
                messages.success(request,"Two-factor authentication is enabled. Store these recovery codes securely.")
            else:
                if not request.user.check_password(request.POST.get("current_password","")):raise ValidationError("Your current password is incorrect.")
                if action=="password":
                    password=request.POST.get("new_password","")
                    if password!=request.POST.get("confirm_password"):raise ValidationError("The new passwords do not match.")
                    validate_password(password,request.user)
                    request.user.set_password(password);request.user.must_change_password=False;request.user.save()
                    update_session_auth_hash(request,request.user)
                    messages.success(request,"Password updated.")
                elif action=="start_mfa":
                    context["secret"]=start_mfa(request.user)
                elif action in ("disable_mfa","recovery"):
                    if not verify_mfa(request.user,request.POST.get("token","")):raise ValidationError("Enter a valid, unused authentication or recovery code.")
                    if action=="disable_mfa":
                        if settings.REQUIRE_PRIVILEGED_MFA and request.member and request.member.role in ("owner","manager","accountant"):
                            raise ValidationError("Your role requires MFA. Contact the installation administrator for a device reset.")
                        MFAProfile.objects.filter(user=request.user).delete();messages.success(request,"Two-factor authentication disabled.")
                    else:context["codes"]=recovery_codes(request.user)
                else:raise ValidationError("Unknown action.")
            if request.company:audit(request.company,request.user,"security."+str(action))
        except ValidationError as exc:messages.error(request,error_text(exc))
    profile=MFAProfile.objects.filter(user=request.user).first()
    context["profile"]=profile
    if profile and not profile.confirmed:
        context["secret"]=base64.b32encode(cipher().decrypt(profile.encrypted_secret.encode())).decode()
    return render(request,"erp/security.html",context)

@workspace_required()
@require_POST
def switch_company(request):
    m=get_object_or_404(Membership,user=request.user,company_id=positive_id(request.POST.get("company")),active=True,company__active=True)
    if m.expires_at and m.expires_at<=timezone.now():raise PermissionDenied()
    request.session["company_id"]=m.company_id
    return redirect("dashboard")

@workspace_required()
def dashboard(request):
    c=request.company;member=request.member
    try:start,end=date_range(request,c)
    except ValidationError as e:messages.error(request,error_text(e));start=today(c)-timedelta(days=29);end=today(c)
    ds=documents(member)
    finance=full_finance_access(member)
    stats=financial(c,start,end) if finance else {}
    invoices=ds.filter(kind="invoice",status="posted",date__range=(start,end))
    operational={"sales":sum((x.total for x in invoices),ZERO),"orders":ds.filter(kind="sales_order",status="posted",date__range=(start,end)).count(),
                 "stock":StockBalance.objects.filter(company=c,warehouse__in=warehouses(member)).aggregate(v=Sum("quantity"))["v"] or ZERO}
    overdue=[]
    kinds=[]
    if permits(member,"sales.view"):kinds.append("invoice")
    if permits(member,"purchases.view"):kinds.append("bill")
    for doc in ds.filter(status="posted",kind__in=kinds,due_date__lt=today(c)).select_related("party")[:100]:
        due=outstanding(doc)
        if due>0:overdue.append({"doc":doc,"due":due,"days":(today(c)-doc.due_date).days})
    chart=[]
    chart_start=max(start,end-timedelta(days=13))
    for i in range((end-chart_start).days+1):
        stamp=chart_start+timedelta(days=i)
        val=financial(c,stamp,stamp)["sales"] if finance else sum((d.total for d in invoices.filter(date=stamp)),ZERO)
        chart.append({"label":stamp.strftime("%d %b"),"value":val})
    maximum=max([abs(x["value"]) for x in chart]+[Decimal("1")])
    for x in chart:x["height"]=float(abs(x["value"])/maximum*100)
    counts={"customers":Party.objects.filter(company=c,kind="customer",active=True).count(),
            "products":Product.objects.filter(company=c,active=True).count(),
            "approvals":ds.filter(status="submitted").count()}
    low=StockBalance.objects.filter(company=c,warehouse__in=warehouses(member),quantity__lte=F("product__reorder_level")).select_related("product","warehouse")[:5]
    recent=ds.filter(kind__in=[k for k,_ in DOC_KINDS if permits(member,kind_permission(k))]).select_related("party")[:7]
    return render(request,"erp/dashboard.html",{"title":"Overview","stats":stats,"finance":finance,"operational":operational,
        "start":start,"end":end,"chart":chart,"overdue":overdue[:5],"counts":counts,"low_stock":low,"recent":recent})

GROUPS={
    "sales":["quote","sales_order","delivery","invoice","receipt","sales_return","credit","refund"],
    "purchases":["purchase_order","grn","bill","payment","purchase_return","supplier_credit","supplier_refund"],
}

@workspace_required()
def document_list(request,group):
    if group not in GROUPS:raise Http404()
    require(request.company,request.user,group+".view")
    options=[(k,dict(DOC_KINDS)[k]) for k in GROUPS[group] if permits(request.member,kind_permission(k))]
    selected=request.GET.get("kind",options[0][0])
    if selected not in dict(options):raise PermissionDenied()
    qs=documents(request.member).filter(kind=selected).select_related("party","created_by")
    if request.GET.get("q"):qs=qs.filter(Q(number__icontains=request.GET["q"])|Q(party__name__icontains=request.GET["q"])|Q(reference__icontains=request.GET["q"]))
    if request.GET.get("status") in dict(STATES):qs=qs.filter(status=request.GET["status"])
    sort=request.GET.get("sort","-date")
    if sort not in ["date","-date","number","-total","total"]:sort="-date"
    page=paginate(request,qs.order_by(sort,"-id"))
    return render(request,"erp/document_list.html",{"title":group.title(),"group":group,"tabs":options,"selected":selected,
        "selected_label":dict(DOC_KINDS)[selected],"page":page,"states":STATES})

def resolve_source(request,kind,doc=None):
    source_id=request.POST.get("source") if request.method=="POST" else request.GET.get("source") or (doc.source_id if doc else None)
    if not source_id:return None
    source=get_object_or_404(documents(request.member),pk=positive_id(source_id))
    require(request.company,request.user,kind_permission(source.kind),source)
    return source

@workspace_required()
def document_editor(request,kind=None,pk=None):
    doc=get_object_or_404(documents(request.member),pk=pk) if pk else None
    kind=doc.kind if doc else kind
    quick=kind=="quick_sale"
    stock_opening=kind=="opening_stock" or bool(doc and doc.kind=="opening" and doc.lines.filter(product__isnull=False).exists())
    actual="invoice" if quick else "opening" if stock_opening else kind
    if actual not in dict(DOC_KINDS):raise Http404()
    require(request.company,request.user,kind_permission(actual,True),doc)
    if quick:
        require(request.company,request.user,"inventory.write")
    source=resolve_source(request,actual,doc) if not quick else None
    initial={"date":today(request.company),"branch":Branch.objects.filter(company=request.company,active=True).first(),
             "warehouse":warehouses(request.member).first()}
    initial_lines=[]
    if source:
        initial.update({"source":source,"party":source.party,"warehouse":source.warehouse,"branch":source.branch})
        if actual in FINANCE_AMOUNT:initial["amount"]=max(available_credit(source) if actual in ("refund","supplier_refund") else outstanding(source),ZERO)
        else:
            for line in source.lines.all():
                remaining=line.quantity-used_quantity(line,[actual])
                if actual=="supplier_credit":
                    remaining=dec(source.metadata.get("return_after",{}).get(str(line.pk),0))-used_quantity(line,[actual])
                if remaining>0:
                    initial_lines.append({"product":line.product,"source_line":line,"quantity":remaining,
                        "unit_price":line.unit_price,"discount":line.discount,"description":line.description})
    if doc:
        initial.update({f:getattr(doc,f,None) for f in ["date","due_date","source","party","branch","warehouse","destination","cash_account","supplier_invoice","reference","notes","reason","version"]})
        initial["amount"]=doc.total;initial["direction"]=doc.metadata.get("direction","in");initial["restock"]=doc.metadata.get("restock",True)
        initial_lines=[dict({f:getattr(l,f) for f in ["product","account","source_line","description","quantity","unit_price","discount","debit","credit"]},original_line=l.pk) for l in doc.lines.all()]
    form=DocumentForm(request.POST or None,member=request.member,kind="sales_order" if quick else actual,initial=initial)
    if quick:
        form.fields.pop("source",None)
        form.fields["paid"]=forms.DecimalField(required=False,initial=0,min_value=0,max_digits=18,decimal_places=2,label="Payment received now")
        form.fields["cash_account"]=forms.ModelChoiceField(queryset=Account.objects.filter(company=request.company,cash=True,active=True),required=False,label="Cash / bank account")
    payments=actual in FINANCE_AMOUNT
    formset=None if payments else LineFormSet(request.POST or None,prefix="lines",initial=initial_lines or [{}],
                 form_kwargs={"company":request.company,"source":source,"document":doc})
    if request.method=="POST" and form.is_valid() and (payments or formset.is_valid()):
        try:
            header=dict(form.cleaned_data)
            header["metadata"]={"direction":header.pop("direction","in"),"restock":header.pop("restock",True)}
            lines=[] if payments else [dict(l.cleaned_data) for l in formset if l.cleaned_data and not l.cleaned_data.get("DELETE")]
            for line in lines:line.pop("DELETE",None)
            key=request.POST.get("request_key","")
            if not key or len(key)>60:raise ValidationError("Invalid request. Reload the form.")
            with transaction.atomic():
                if quick:
                    created=quick_sale(request.company,request.user,header,lines,key,header.pop("paid",0) or 0)
                else:
                    created=revise_document(doc,request.user,header,lines,header.get("version")) if doc else create_document(request.company,request.user,actual,header,lines)
                    if request.POST.get("intent")=="post":
                        created=post_document(created,request.user,key,request.POST.get("override",""))
                    elif request.POST.get("intent")=="submit":created=transition(created,request.user,"submit")
            messages.success(request,f"{created.number} saved"+(" and posted." if created.status=="posted" else "."))
            return redirect("document_detail",pk=created.pk)
        except (ValidationError,IntegrityError) as exc:form.add_error(None,error_text(exc))
    products=list(Product.objects.filter(company=request.company,active=True).values("id","sale_price","tax_id"))
    taxes=list(TaxCode.objects.filter(company=request.company,active=True).values("id","rate","inclusive"))
    title=("Edit " if doc else "New ")+("quick sale" if quick else "opening stock" if stock_opening else dict(DOC_KINDS)[actual].lower())
    return render(request,"erp/document_editor.html",{"title":title,"form":form,"formset":formset,"kind":actual,
        "quick":quick,"payment":payments,"manual":actual in ("journal","opening") and not stock_opening,"expense":actual=="expense",
        "request_key":request.POST.get("request_key") or uuid.uuid4().hex,"products_json":products,"taxes_json":taxes,
        "source":source,"doc":doc})

CONVERSIONS={
    "quote":[("sales_order","Create sales order")],"sales_order":[("delivery","Create delivery")],
    "delivery":[("invoice","Create invoice"),("sales_return","Receive return")],
    "invoice":[("receipt","Record payment"),("credit","Issue credit note")],
    "purchase_order":[("grn","Receive goods")],"grn":[("bill","Create supplier bill"),("purchase_return","Return goods")],
    "bill":[("payment","Pay supplier")],"purchase_return":[("supplier_credit","Record supplier credit")],
}

@workspace_required()
def document_detail(request,pk):
    doc=get_object_or_404(documents(request.member).select_related("party","source","warehouse","created_by","approved_by"),pk=pk)
    require(request.company,request.user,kind_permission(doc.kind),doc)
    conversions=[{"label":label,"url":reverse("document_new",args=[kind])+f"?source={doc.pk}"}
                 for kind,label in CONVERSIONS.get(doc.kind,[]) if permits(request.member,kind_permission(kind,True))]
    can_finance=permits(request.member,"accounting.view")
    journal=JournalLine.objects.filter(journal__document=doc).select_related("account","journal") if can_finance else []
    outstanding_amount=outstanding(doc) if doc.kind in ("invoice","bill","expense","opening") else None
    allocations=doc.allocations.select_related("invoice") if doc.kind in ("receipt","payment","supplier_credit") else []
    allocated=sum((x.amount for x in allocations),ZERO)
    return render(request,"erp/document_detail.html",{"title":doc.number,"doc":doc,"lines":doc.lines.select_related("product","account"),
         "conversions":conversions,"journal":journal,"due":outstanding_amount,"allocations":allocations,
         "unapplied":available_credit(doc),"events":Audit.objects.filter(company=request.company,object_type="Document",object_id=str(doc.pk))[:25],
         "request_key":uuid.uuid4().hex,"attachments":doc.attachments.all()})

@workspace_required()
@require_POST
def document_action(request,pk):
    doc=get_object_or_404(documents(request.member),pk=pk)
    action=request.POST.get("action")
    try:
        if action=="post":post_document(doc,request.user,request.POST.get("request_key",""),request.POST.get("reason",""))
        elif action=="reverse":reverse_document(doc,request.user,request.POST.get("reason",""))
        elif action=="delete":
            require(request.company,request.user,kind_permission(doc.kind,True),doc)
            if doc.status!="draft":raise ValidationError("Only drafts can be deleted.")
            with transaction.atomic():
                audit(request.company,request.user,"document.draft_deleted",doc,number=doc.number);doc.delete()
            messages.success(request,"Draft deleted.");return redirect("dashboard")
        else:transition(doc,request.user,action,request.POST.get("reason",""))
        messages.success(request,"Document updated.")
    except ProtectedError:messages.error(request,"This draft has attachments or linked records. Cancel it to preserve its history.")
    except (ValidationError,IntegrityError) as exc:messages.error(request,error_text(exc))
    return redirect("document_detail",pk=doc.pk)

@workspace_required("accounting.write")
def allocation_view(request,pk):
    payment=get_object_or_404(documents(request.member),pk=pk,status="posted",kind__in=["receipt","payment","supplier_credit"])
    allowed=["invoice","opening"] if payment.kind=="receipt" else ["bill","expense","opening"]
    candidates=[]
    for doc in documents(request.member).filter(party=payment.party,kind__in=allowed,status="posted"):
        balance=outstanding(doc)
        if balance>0:candidates.append({"doc":doc,"due":balance})
    if request.method=="POST":
        try:
            targets=[{"invoice":row["doc"].pk,"amount":request.POST.get(f"amount_{row['doc'].pk}","0")} for row in candidates
                     if dec(request.POST.get(f"amount_{row['doc'].pk}") or 0)>0]
            if not targets:raise ValidationError("Enter at least one allocation.")
            allocate_credit(payment,request.user,targets,request.POST.get("request_key",""))
            messages.success(request,"Credit allocated without creating another payment.")
            return redirect("document_detail",pk=payment.pk)
        except (ValidationError,IntegrityError) as e:messages.error(request,error_text(e))
    return render(request,"erp/allocate.html",{"title":"Allocate credit","payment":payment,"candidates":candidates,
        "available":available_credit(payment),"request_key":uuid.uuid4().hex})

def master_permission(key,write=False):
    group={"products":"products","customers":"customers","suppliers":"suppliers","warehouses":"inventory",
           "accounts":"accounting","branches":"settings","taxes":"settings","periods":"accounting"}[key]
    return group if group=="settings" else group+(".write" if write else ".view")

@workspace_required()
def master_list(request,key):
    if key not in MASTER_FIELDS:raise Http404()
    require(request.company,request.user,master_permission(key))
    model,_=MASTER_FIELDS[key];qs=model.objects.filter(company=request.company)
    if key in ("customers","suppliers"):qs=qs.filter(kind="customer" if key=="customers" else "supplier")
    if request.GET.get("q"):
        qs=qs.filter(name__icontains=request.GET["q"])
    qs=qs.order_by("name" if key!="products" else "sku")
    if request.GET.get("status")=="archived" and hasattr(model,"active"):qs=qs.filter(active=False)
    elif hasattr(model,"active"):qs=qs.filter(active=True)
    if key=="warehouses":qs=qs.filter(pk__in=warehouses(request.member))
    return render(request,"erp/master_list.html",{"title":key.replace("_"," ").title(),"key":key,
        "page":paginate(request,qs),"write_permission":master_permission(key,True)})

@workspace_required()
def master_edit(request,key,pk=None):
    if key not in MASTER_FIELDS:raise Http404()
    require(request.company,request.user,master_permission(key,True))
    model,_=MASTER_FIELDS[key]
    instance=get_object_or_404(model,company=request.company,pk=pk) if pk else None
    if key in ("customers","suppliers") and instance and instance.kind!=("customer" if key=="customers" else "supplier"):raise Http404()
    if key=="warehouses" and instance and not warehouses(request.member).filter(pk=instance.pk).exists():raise PermissionDenied()
    if key=="warehouses" and (request.member.branches.exists() or request.member.warehouses.exists()):
        raise PermissionDenied("Managing locations requires company-wide access.")
    form=master_form(key,request.company,request.POST or None,instance)
    if instance and key=="warehouses" and (instance.documents.exists() or instance.incoming_documents.exists()):
        form.fields["branch"].disabled=True
    if instance and key=="periods" and Journal.objects.filter(company=request.company,date__range=(instance.start,instance.end)).exists():
        form.fields["start"].disabled=True;form.fields["end"].disabled=True
    if instance and key=="accounts" and (instance.control or JournalLine.objects.filter(account=instance).exists()):
        for field in ("code","kind","cash"):form.fields[field].disabled=True
    if request.method=="POST" and form.is_valid():
        try:
            with transaction.atomic():
                lock_company(request.company)
                item=form.save(commit=False)
                if key=="periods" and Period.objects.filter(company=request.company,start__lte=item.end,end__gte=item.start).exclude(pk=item.pk).exists():
                    raise ValidationError("Financial periods cannot overlap.")
                if key in ("customers","suppliers") and item.credit_limit<0:raise ValidationError("Credit limit cannot be negative.")
                if key=="accounts" and item.cash and item.kind!="asset":raise ValidationError("Cash/bank accounts must be assets.")
                item.full_clean();item.save();audit(request.company,request.user,key+".saved",item)
            messages.success(request,"Record saved.");return redirect("master_list",key=key)
        except (ValidationError,IntegrityError) as e:form.add_error(None,error_text(e))
    return render(request,"erp/form.html",{"title":("Edit " if instance else "New ")+key.rstrip("s"),
        "form":form,"back_url":reverse("master_list",args=[key])})

@workspace_required("inventory.view")
def inventory(request):
    qs=StockBalance.objects.filter(company=request.company,warehouse__in=warehouses(request.member)).select_related("product","warehouse")
    if request.GET.get("q"):qs=qs.filter(Q(product__name__icontains=request.GET["q"])|Q(product__sku__icontains=request.GET["q"]))
    if request.GET.get("warehouse"):qs=qs.filter(warehouse_id=positive_id(request.GET["warehouse"]))
    if request.GET.get("low"):qs=qs.filter(quantity__lte=F("product__reorder_level"))
    totals=qs.aggregate(q=Sum("quantity"),v=Sum("value"))
    return render(request,"erp/inventory.html",{"title":"Inventory","page":paginate(request,qs.order_by("product__name")),
        "warehouses":warehouses(request.member),"totals":totals})

@workspace_required("accounting.view")
def accounting(request):
    accounts=Account.objects.filter(company=request.company,cash=True,active=True)
    cards=[{"account":a,"balance":signed(JournalLine.objects.filter(company=request.company,account=a))} for a in accounts] if full_finance_access(request.member) else []
    docs=documents(request.member).filter(kind__in=FINANCE).select_related("party")
    if request.GET.get("kind") in FINANCE:docs=docs.filter(kind=request.GET["kind"])
    return render(request,"erp/accounting.html",{"title":"Accounting","cards":cards,"page":paginate(request,docs),
         "periods":Period.objects.filter(company=request.company),"types":[(k,dict(DOC_KINDS)[k]) for k in dict(DOC_KINDS) if k in FINANCE]})

@workspace_required("accounting.write")
@require_POST
def period_action(request,pk):
    period=get_object_or_404(Period,company=request.company,pk=pk)
    try:set_period(request.company,request.user,period,request.POST.get("action")=="close",request.POST.get("reason",""));messages.success(request,"Period updated.")
    except ValidationError as e:messages.error(request,error_text(e))
    return redirect("accounting")

@workspace_required("approvals")
def approvals(request):
    return render(request,"erp/approvals.html",{"title":"Approvals","page":paginate(request,documents(request.member).filter(status="submitted").select_related("created_by","party"))})

@workspace_required("audit")
def audit_log(request):
    if request.member.branches.exists() or request.member.warehouses.exists():
        raise PermissionDenied("Company audit history requires unrestricted location access.")
    qs=Audit.objects.filter(company=request.company).select_related("actor")
    if request.GET.get("q"):qs=qs.filter(Q(action__icontains=request.GET["q"])|Q(actor__email__icontains=request.GET["q"])|Q(object_id=request.GET["q"]))
    return render(request,"erp/audit.html",{"title":"Audit log","page":paginate(request,qs,30)})

@workspace_required()
def notifications(request):
    allowed=allowed_notifications(request.member)
    if request.method=="POST":
        if request.POST.get("action")=="refresh":
            refresh_notifications(request.company)
            return redirect("notifications")
        ids={str(n.pk):n for n in allowed}
        wanted=request.POST.get("notification","all")
        for n in allowed if wanted=="all" else ([ids[wanted]] if wanted in ids else []):
            NotificationRead.objects.get_or_create(notification=n,user=request.user)
        return redirect("notifications")
    read=set(NotificationRead.objects.filter(user=request.user,notification__company=request.company).values_list("notification_id",flat=True))
    return render(request,"erp/notifications.html",{"title":"Notifications","items":[{"n":n,"read":n.pk in read} for n in allowed]})

@workspace_required("settings")
def company_settings(request):
    form=CompanyForm(request.POST or None,instance=request.company)
    if request.method=="POST" and form.is_valid():
        try:
            with transaction.atomic():
                lock_company(request.company)
                form.instance.full_clean();company=form.save()
                upload=request.FILES.get("logo")
                if upload:
                    if upload.size>2*1024*1024:raise ValidationError("Use a PNG or JPEG logo smaller than 2 MB.")
                    image=Image.open(upload)
                    if image.width*image.height>16_000_000:raise ValidationError("Use an image with at most 16 million pixels.")
                    if image.format not in ("PNG","JPEG"):raise ValidationError("Only PNG and JPEG logos are allowed.")
                    image.thumbnail((600,600))
                    name=uuid.uuid4().hex+".png"
                    settings.PRIVATE_MEDIA_ROOT.mkdir(parents=True,exist_ok=True)
                    image.convert("RGB").save(settings.PRIVATE_MEDIA_ROOT/name,"PNG")
                    company.logo=name;company.save(update_fields=["logo"])
                audit(company,request.user,"company.settings_updated",company)
            messages.success(request,"Company settings saved.");return redirect("settings")
        except (ValidationError,IntegrityError,Image.DecompressionBombError,OSError) as e:form.add_error(None,error_text(e))
    return render(request,"erp/settings.html",{"title":"Settings","form":form})

@workspace_required()
def company_logo(request):
    name=request.company.logo
    if not name:raise Http404()
    path=settings.PRIVATE_MEDIA_ROOT/Path(name).name
    if not path.is_file():raise Http404()
    return FileResponse(path.open("rb"),content_type="image/png")

@workspace_required("team")
def team(request):
    return render(request,"erp/team.html",{"title":"Team & access","members":Membership.objects.filter(company=request.company).select_related("user"),"roles":ROLES})

@workspace_required("team")
def team_edit(request,pk=None):
    member=get_object_or_404(Membership,company=request.company,pk=pk) if pk else None
    initial={"active":True}
    if member:
        initial.update({"email":member.user.email,"first_name":member.user.first_name,"role":member.role,"active":member.active,
            "permissions":member.permissions,"branches":member.branches.all(),"warehouses":member.warehouses.all()})
    form=TeamForm(request.POST or None,company=request.company,initial=initial)
    if member:form.fields["email"].disabled=True
    if request.method=="POST" and form.is_valid():
        try:
            data=form.cleaned_data
            if not request.user.check_password(data["current_password"]):raise ValidationError("Your password is incorrect.")
            granted=ROLE_PERMISSIONS.get(data["role"],set())|set(data["permissions"])
            available=ROLE_PERMISSIONS.get(request.member.role,set())|set(request.member.permissions)
            if not granted.issubset(available):raise PermissionDenied("You cannot grant permissions you do not possess.")
            if request.member.branches.exists() or request.member.warehouses.exists():raise PermissionDenied("Team management requires unrestricted location access.")
            with transaction.atomic():
                lock_company(request.company)
                if member and member.role=="owner" and (data["role"]!="owner" or not data["active"]):
                    if not Membership.objects.filter(company=request.company,role="owner",active=True,user__is_active=True).exclude(pk=member.pk).exists():
                        raise ValidationError("The company must keep at least one active owner.")
                email=data["email"].lower()
                user=member.user if member else User.objects.filter(email__iexact=email).first()
                if user is None:
                    user=User(username=email,email=email,first_name=data["first_name"],must_change_password=True)
                    validate_password(data["password"],user)
                    user.set_password(data["password"]);user.full_clean();user.save()
                elif data["password"]:
                    raise ValidationError("An existing account's password cannot be changed here. Use account security or the installation reset command.")
                member=member or Membership(company=request.company,user=user)
                member.role=data["role"];member.active=data["active"];member.permissions=data["permissions"]
                member.full_clean();member.save()
                member.branches.set(data["branches"]);member.warehouses.set(data["warehouses"])
                audit(request.company,request.user,"team.membership_updated",member,role=member.role,active=member.active)
            messages.success(request,"Team access saved. Existing account passwords remain unchanged.")
            return redirect("team")
        except (ValidationError,IntegrityError) as e:form.add_error(None,error_text(e))
    return render(request,"erp/form.html",{"title":"Edit team access" if member else "Invite a team member","form":form,"back_url":reverse("team"),
        "help_text":"Share the new user's email and temporary password directly. Their first sign-in requires a password change. No invitation email is sent automatically."})

@workspace_required()
def search(request):
    query=request.GET.get("q","").strip()[:100]
    results=[]
    if query:
        ds=documents(request.member).filter(Q(number__icontains=query)|Q(party__name__icontains=query)).select_related("party")[:30]
        results += [{"title":d.number,"detail":f"{d.get_kind_display()} · {d.party or ''}","url":reverse("document_detail",args=[d.pk])}
                    for d in ds if permits(request.member,kind_permission(d.kind))]
        if permits(request.member,"products.view"):
            results += [{"title":p.name,"detail":p.sku,"url":reverse("master_list",args=["products"])+f"?q={p.name}"} for p in Product.objects.filter(company=request.company).filter(Q(name__icontains=query)|Q(sku__icontains=query))[:15]]
    return render(request,"erp/search.html",{"title":"Search","query":query,"results":results})

@workspace_required()
def help_page(request):
    return render(request,"erp/help.html",{"title":"Getting started"})

@workspace_required()
@require_POST
def attachment_upload(request,pk):
    doc=get_object_or_404(documents(request.member),pk=pk)
    require(request.company,request.user,kind_permission(doc.kind,True),doc)
    path=None
    try:
        upload=request.FILES.get("file")
        if not upload or upload.size>5*1024*1024:raise ValidationError("Choose a PDF, PNG, or JPEG file up to 5 MB.")
        data=upload.read();suffix=Path(upload.name).suffix.lower()
        mime="application/pdf"
        if suffix==".pdf":
            if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:raise ValidationError("This is not a valid PDF file.")
        elif suffix in (".png",".jpg",".jpeg"):
            pic=Image.open(io.BytesIO(data))
            if pic.width*pic.height>16_000_000:raise ValidationError("Use an image with at most 16 million pixels.")
            if pic.format not in ("PNG","JPEG"):raise ValidationError("Unsupported image type.")
            pic.thumbnail((4000,4000));buf=io.BytesIO();pic.convert("RGB").save(buf,"PNG")
            data=buf.getvalue();suffix=".png";mime="image/png"
        else:raise ValidationError("Only PDF, PNG, and JPEG files are accepted.")
        settings.PRIVATE_MEDIA_ROOT.mkdir(parents=True,exist_ok=True)
        path=settings.PRIVATE_MEDIA_ROOT/(uuid.uuid4().hex+suffix)
        path.write_bytes(data);path.chmod(0o600)
        with transaction.atomic():
            lock_company(request.company)
            attachment=Attachment.objects.create(company=request.company,document=doc,
                filename=Path(upload.name.replace("\\","/")).name[:190],storage_name=path.name,content_type=mime,uploaded_by=request.user)
            audit(request.company,request.user,"attachment.created",doc,attachment=attachment.pk)
        messages.success(request,"Attachment saved.")
    except (ValidationError,OSError,Image.DecompressionBombError) as e:
        if path and path.exists():path.unlink()
        messages.error(request,error_text(e))
    return redirect("document_detail",pk=doc.pk)

@workspace_required()
def attachment_download(request,pk):
    attachment=get_object_or_404(Attachment,company=request.company,pk=pk,document__in=documents(request.member))
    require(request.company,request.user,kind_permission(attachment.document.kind),attachment.document)
    path=settings.PRIVATE_MEDIA_ROOT/Path(attachment.storage_name).name
    if not path.is_file():raise Http404()
    return FileResponse(path.open("rb"),as_attachment=True,filename=attachment.filename,content_type="application/octet-stream")

@login_required
def platform(request):
    if not request.user.is_superuser:raise PermissionDenied()
    if settings.REQUIRE_PRIVILEGED_MFA and not MFAProfile.objects.filter(user=request.user,confirmed=True).exists():
        return redirect("security")
    if request.method=="POST":
        try:
            if not request.user.check_password(request.POST.get("current_password","")):raise ValidationError("Your password is incorrect.")
            reason=request.POST.get("reason","").strip()
            if len(reason)<8:raise ValidationError("Enter a clear reason for this administration action.")
            company=get_object_or_404(Company,pk=positive_id(request.POST.get("company")))
            action=request.POST.get("action")
            with transaction.atomic():
                company=Company.objects.select_for_update().get(pk=company.pk)
                if action in ("suspend","activate"):
                    company.active=action=="activate";company.save(update_fields=["active"])
                    audit(company,request.user,"platform."+action,company,reason=reason)
                elif action in ("support_read","support_write"):
                    if not company.active:raise ValidationError("Activate the company before opening a support session.")
                    if Membership.objects.filter(company=company,user=request.user,active=True,expires_at__isnull=True).exists():
                        raise ValidationError("This account already has permanent membership. Use a separate installation administrator.")
                    member,_=Membership.objects.update_or_create(company=company,user=request.user,defaults={
                        "role":"auditor" if action=="support_read" else "owner","active":True,
                        "permissions":[],"expires_at":timezone.now()+timedelta(minutes=30)})
                    member.branches.clear();member.warehouses.clear()
                    audit(company,request.user,"platform.support_started",company,reason=reason,mode=action,expires=str(member.expires_at))
                    request.session["company_id"]=company.pk
                    return redirect("dashboard")
                elif action=="end_support":
                    Membership.objects.filter(company=company,user=request.user,expires_at__isnull=False).update(active=False)
                    audit(company,request.user,"platform.support_ended",company,reason=reason)
                else:raise ValidationError("Unknown action.")
            messages.success(request,"Administration action completed.")
        except ValidationError as e:messages.error(request,error_text(e))
    return render(request,"erp/platform.html",{"title":"Installation administration","companies":Company.objects.all().order_by("name")})
