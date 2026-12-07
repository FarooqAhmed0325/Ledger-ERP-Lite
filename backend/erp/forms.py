from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
from django import forms
from django.forms import formset_factory,modelform_factory
from .models import *
from .permissions import warehouses,documents
from .services.core import SOURCE_KINDS,FINANCE_AMOUNT

class StyledForm(forms.Form):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class","field-control")

class DocumentForm(StyledForm):
    date=forms.DateField(widget=forms.DateInput(format="%Y-%m-%d",attrs={"type":"date"}))
    due_date=forms.DateField(required=False,widget=forms.DateInput(format="%Y-%m-%d",attrs={"type":"date"}))
    source=forms.ModelChoiceField(queryset=Document.objects.none(),required=False,label="Source document")
    party=forms.ModelChoiceField(queryset=Party.objects.none(),required=False)
    branch=forms.ModelChoiceField(queryset=Branch.objects.none(),required=False)
    warehouse=forms.ModelChoiceField(queryset=Warehouse.objects.none(),required=False)
    destination=forms.ModelChoiceField(queryset=Warehouse.objects.none(),required=False,label="Destination warehouse")
    cash_account=forms.ModelChoiceField(queryset=Account.objects.none(),required=False,label="Cash / bank account")
    supplier_invoice=forms.CharField(max_length=100,required=False,label="Supplier invoice number")
    amount=forms.DecimalField(max_digits=18,decimal_places=2,min_value=0,required=False)
    reference=forms.CharField(max_length=100,required=False)
    notes=forms.CharField(required=False,widget=forms.Textarea(attrs={"rows":3}))
    reason=forms.CharField(max_length=250,required=False)
    direction=forms.ChoiceField(choices=[("in","Increase stock"),("out","Decrease stock")],required=False)
    restock=forms.BooleanField(initial=True,required=False,label="Return accepted goods to stock")
    version=forms.IntegerField(required=False,widget=forms.HiddenInput)
    def __init__(self,*args,member,kind,**kwargs):
        super().__init__(*args,**kwargs)
        c=member.company
        branches=Branch.objects.filter(company=c,active=True)
        if member.branches.exists():branches=branches.filter(pk__in=member.branches.all())
        self.fields["branch"].queryset=branches
        for key in ["warehouse","destination"]: self.fields[key].queryset=warehouses(member)
        self.fields["cash_account"].queryset=Account.objects.filter(company=c,cash=True,active=True)
        supplier=kind in {"purchase_order","grn","bill","payment","purchase_return","supplier_credit","supplier_refund","expense"}
        self.fields["party"].queryset=Party.objects.filter(company=c,active=True,kind="supplier" if supplier else "customer")
        self.fields["party"].label="Supplier" if supplier else "Customer"
        if kind in ("opening","journal"):
            self.fields["party"].queryset=Party.objects.filter(company=c,active=True)
            self.fields["party"].label="Party (for opening receivables/payables)"
        choices=SOURCE_KINDS.get(kind,set())
        if kind=="receipt":choices={"invoice","opening"}
        if kind=="payment":choices={"bill","expense","opening"}
        self.fields["source"].queryset=documents(member).filter(status="posted",kind__in=choices)
        self.fields["source"].widget.attrs["data-source-select"]=""
        if not choices:self.fields.pop("source")
        if kind not in FINANCE_AMOUNT:self.fields.pop("amount")
        if kind not in FINANCE_AMOUNT|{"expense"}:self.fields.pop("cash_account")
        if kind!="bill":self.fields.pop("supplier_invoice")
        if kind!="transfer":self.fields.pop("destination")
        if kind!="adjustment":self.fields.pop("direction")
        if kind!="sales_return":self.fields.pop("restock")
        if kind in {"transfer","adjustment"}:self.fields.pop("party")

class LineForm(StyledForm):
    product=forms.ModelChoiceField(queryset=Product.objects.none(),required=False)
    account=forms.ModelChoiceField(queryset=Account.objects.none(),required=False)
    source_line=forms.ModelChoiceField(queryset=DocumentLine.objects.none(),required=False,widget=forms.HiddenInput)
    original_line=forms.ModelChoiceField(queryset=DocumentLine.objects.none(),required=False,widget=forms.HiddenInput)
    description=forms.CharField(max_length=250,required=False)
    quantity=forms.DecimalField(max_digits=18,decimal_places=3,min_value=Decimal(".001"),initial=1)
    unit_price=forms.DecimalField(max_digits=18,decimal_places=6,min_value=0,initial=0)
    discount=forms.DecimalField(max_digits=6,decimal_places=3,min_value=0,max_value=100,initial=0)
    tax=forms.ModelChoiceField(queryset=TaxCode.objects.none(),required=False)
    debit=forms.DecimalField(max_digits=18,decimal_places=2,min_value=0,required=False)
    credit=forms.DecimalField(max_digits=18,decimal_places=2,min_value=0,required=False)
    def __init__(self,*args,company,source=None,document=None,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields["product"].queryset=Product.objects.filter(company=company,active=True).order_by("name")
        self.fields["account"].queryset=Account.objects.filter(company=company,active=True)
        self.fields["tax"].queryset=TaxCode.objects.filter(company=company,active=True)
        if source:self.fields["source_line"].queryset=DocumentLine.objects.filter(company=company,document=source)
        if document:self.fields["original_line"].queryset=DocumentLine.objects.filter(company=company,document=document)
        snapshot=None
        for field in ("original_line","source_line"):
            value=self[field].value()
            if value:
                try:snapshot=self.fields[field].queryset.filter(pk=value).first()
                except (TypeError,ValueError):pass
            if snapshot:break
        if snapshot:
            self.fields["tax"].empty_label=f"Keep {snapshot.tax_rate:g}% snapshot"
            self.fields["tax"].widget.attrs.update({"data-snapshot-rate":str(snapshot.tax_rate),"data-snapshot-inclusive":str(snapshot.tax_inclusive).lower()})
    def clean(self):
        data=super().clean()
        data["debit"]=data.get("debit") or Decimal("0")
        data["credit"]=data.get("credit") or Decimal("0")
        return data

LineFormSet=formset_factory(LineForm,extra=0,min_num=1,validate_min=True,max_num=200,validate_max=True,can_delete=True)

MASTER_FIELDS={
    "products":(Product,["sku","name","category","unit","barcode","sale_price","reorder_level","tax","active"]),
    "customers":(Party,["name","email","phone","address","tax_number","terms_days","credit_limit","active"]),
    "suppliers":(Party,["name","email","phone","address","tax_number","terms_days","active"]),
    "warehouses":(Warehouse,["name","branch","active"]),
    "branches":(Branch,["name","active"]),
    "accounts":(Account,["code","name","kind","cash","active"]),
    "taxes":(TaxCode,["name","rate","inclusive","recoverable","active"]),
    "periods":(Period,["name","start","end"]),
}

def master_form(key,company,data=None,instance=None):
    model,fields=MASTER_FIELDS[key]
    instance=instance or model(company=company)
    if key in ("customers","suppliers"):instance.kind="customer" if key=="customers" else "supplier"
    Form=modelform_factory(model,fields=fields,widgets={
        "address":forms.Textarea(attrs={"rows":3}),
        "start":forms.DateInput(format="%Y-%m-%d",attrs={"type":"date"}),"end":forms.DateInput(format="%Y-%m-%d",attrs={"type":"date"}),
    })
    form=Form(data,instance=instance)
    for field in form.fields.values():
        field.widget.attrs.setdefault("class","field-control")
        if isinstance(field,forms.ModelChoiceField) and hasattr(field.queryset.model,"company"):
            field.queryset=field.queryset.filter(company=company)
    return form

class CompanyForm(forms.ModelForm):
    class Meta:
        model=Company
        fields=["name","address","email","phone","tax_number","currency","timezone","financial_year_month","opening_date","approval_threshold","document_prefixes"]
        widgets={"address":forms.Textarea(attrs={"rows":3}),"opening_date":forms.DateInput(format="%Y-%m-%d",attrs={"type":"date"}),"document_prefixes":forms.Textarea(attrs={"rows":3})}
        help_texts={"document_prefixes":'Optional overrides, for example {"invoice": "INV", "receipt": "REC"}. New numbers use the next sequence; historical numbers remain unchanged.',
                    "opening_date":"Earliest allowed posting date. Leave blank for migration history."}
    def clean_document_prefixes(self):
        import re
        value=self.cleaned_data.get("document_prefixes") or {}
        if not isinstance(value,dict) or any(k not in dict(DOC_KINDS) or not isinstance(v,str) or not re.fullmatch(r"[A-Z][A-Z0-9]{0,9}",v) for k,v in value.items()):
            raise forms.ValidationError("Use document type keys and 1–10 uppercase letters/numbers starting with a letter.")
        defaults={"invoice":"INV","sales_order":"SO","purchase_order":"PO","supplier_credit":"SCN","sales_return":"SR","purchase_return":"PR","supplier_refund":"SRF"}
        resolved=[value.get(kind,defaults.get(kind,kind.upper()[:4])) for kind,_ in DOC_KINDS]
        if len(set(resolved))!=len(resolved):raise forms.ValidationError("Each prefix must be unique, including the default prefixes of other document types.")
        return value
    def clean_timezone(self):
        value=self.cleaned_data["timezone"]
        try:ZoneInfo(value)
        except ZoneInfoNotFoundError:raise forms.ValidationError("Use a valid IANA timezone, for example Asia/Karachi.")
        return value
    def clean_approval_threshold(self):
        value=self.cleaned_data["approval_threshold"]
        if value<0:raise forms.ValidationError("The approval threshold cannot be negative.")
        return value
    def clean_financial_year_month(self):
        value=self.cleaned_data["financial_year_month"]
        if not 1<=value<=12:raise forms.ValidationError("Choose a month from 1 to 12.")
        return value
    def clean_currency(self):
        value=self.cleaned_data["currency"].upper()
        if len(value)!=3 or not value.isalpha():raise forms.ValidationError("Use a three-letter currency code.")
        if self.instance.pk and Journal.objects.filter(company=self.instance).exists() and value!=Company.objects.get(pk=self.instance.pk).currency:
            raise forms.ValidationError("Currency is locked after posting. Use a separate company for another currency.")
        return value

class TeamForm(StyledForm):
    email=forms.EmailField(max_length=150)
    first_name=forms.CharField(max_length=150,required=False)
    role=forms.ChoiceField(choices=ROLES)
    active=forms.BooleanField(initial=True,required=False)
    password=forms.CharField(required=False,widget=forms.PasswordInput,help_text="Required only for a new user. Minimum 12 characters.")
    current_password=forms.CharField(widget=forms.PasswordInput,label="Your password")
    branches=forms.ModelMultipleChoiceField(queryset=Branch.objects.none(),required=False)
    warehouses=forms.ModelMultipleChoiceField(queryset=Warehouse.objects.none(),required=False)
    permissions=forms.MultipleChoiceField(required=False,widget=forms.CheckboxSelectMultiple)
    def __init__(self,*args,company,**kwargs):
        super().__init__(*args,**kwargs)
        from .permissions import ALL_PERMISSIONS
        self.fields["branches"].queryset=Branch.objects.filter(company=company)
        self.fields["warehouses"].queryset=Warehouse.objects.filter(company=company)
        self.fields["permissions"].choices=[(p,p.replace("."," · ").title()) for p in sorted(ALL_PERMISSIONS)]
