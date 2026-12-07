from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

_posting = ContextVar("posting", default=False)

@contextmanager
def posting_write():
    token = _posting.set(True)
    try:
        yield
    finally:
        _posting.reset(token)

class User(AbstractUser):
    email = models.EmailField(unique=True)
    must_change_password = models.BooleanField(default=False)

class Company(models.Model):
    name = models.CharField(max_length=160)
    code = models.SlugField(max_length=32, unique=True)
    address = models.TextField(blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    tax_number = models.CharField(max_length=60, blank=True)
    currency = models.CharField(max_length=3, default="PKR")
    timezone = models.CharField(max_length=64, default="Asia/Karachi")
    financial_year_month = models.PositiveSmallIntegerField(default=7)
    opening_date = models.DateField(null=True,blank=True)
    document_prefixes = models.JSONField(default=dict,blank=True)
    approval_threshold = models.DecimalField(max_digits=18, decimal_places=2, default=100000)
    active = models.BooleanField(default=True)
    demo = models.BooleanField(default=False)
    logo = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.name

class TenantModel(models.Model):
    company = models.ForeignKey(Company, on_delete=models.PROTECT)
    class Meta:
        abstract = True
    def clean(self):
        super().clean()
        for field in self._meta.fields:
            if isinstance(field, models.ForeignKey) and field.name not in ("company",):
                related_id = getattr(self, field.attname)
                if related_id:
                    related = getattr(self, field.name)
                    if hasattr(related, "company_id") and related.company_id != self.company_id:
                        raise ValidationError({field.name: "This record belongs to another company."})
    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

class Branch(TenantModel):
    name = models.CharField(max_length=100)
    active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["company", "name"], name="branch_company_name")]
    def __str__(self): return self.name

class Warehouse(TenantModel):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT)
    name = models.CharField(max_length=100)
    active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["company", "name"], name="warehouse_company_name")]
    def __str__(self): return self.name

ROLES = [
    ("owner","Owner"), ("manager","Operations manager"), ("accountant","Accountant"),
    ("sales","Sales"), ("purchasing","Purchasing"), ("warehouse","Warehouse"), ("auditor","Read-only auditor"),
]
class Membership(TenantModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    role = models.CharField(max_length=20, choices=ROLES)
    active = models.BooleanField(default=True)
    permissions = models.JSONField(default=list, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    branches = models.ManyToManyField(Branch, blank=True)
    warehouses = models.ManyToManyField(Warehouse, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["company","user"], name="membership_company_user")]

class Account(TenantModel):
    KINDS = [("asset","Asset"),("liability","Liability"),("equity","Equity"),("income","Income"),("expense","Expense")]
    code = models.CharField(max_length=24)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=12, choices=KINDS)
    control = models.BooleanField(default=False)
    cash = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    class Meta:
        ordering = ["code"]
        constraints = [models.UniqueConstraint(fields=["company","code"], name="account_company_code")]
    def __str__(self): return f"{self.code} · {self.name}"

class Party(TenantModel):
    KINDS = [("customer","Customer"),("supplier","Supplier")]
    kind = models.CharField(max_length=12, choices=KINDS)
    name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    address = models.TextField(blank=True)
    tax_number = models.CharField(max_length=60, blank=True)
    terms_days = models.PositiveSmallIntegerField(default=30)
    credit_limit = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["company","kind","name"], name="party_company_kind_name")]
    def __str__(self): return self.name

class TaxCode(TenantModel):
    name = models.CharField(max_length=60)
    rate = models.DecimalField(max_digits=6, decimal_places=3, default=0)
    inclusive = models.BooleanField(default=False)
    recoverable = models.BooleanField(default=True)
    active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["company","name"], name="tax_company_name"),
                       models.CheckConstraint(condition=Q(rate__gte=0)&Q(rate__lte=100), name="tax_valid_rate")]
    def __str__(self): return f"{self.name} ({self.rate}%)"

class Product(TenantModel):
    sku = models.CharField(max_length=64)
    name = models.CharField(max_length=150)
    category = models.CharField(max_length=80, default="General")
    unit = models.CharField(max_length=24, default="unit")
    barcode = models.CharField(max_length=80, blank=True)
    sale_price = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    reorder_level = models.DecimalField(max_digits=18, decimal_places=3, default=5)
    tax = models.ForeignKey(TaxCode, null=True, blank=True, on_delete=models.PROTECT)
    active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["company","sku"], name="product_company_sku"),
                       models.CheckConstraint(condition=Q(sale_price__gte=0)&Q(reorder_level__gte=0), name="product_valid_values")]
    def __str__(self): return f"{self.sku} · {self.name}"

class Period(TenantModel):
    name = models.CharField(max_length=60)
    start = models.DateField()
    end = models.DateField()
    closed = models.BooleanField(default=False)
    class Meta:
        ordering = ["-start"]
        constraints = [models.UniqueConstraint(fields=["company","start"], name="period_company_start"),
                       models.CheckConstraint(condition=Q(end__gte=models.F("start")), name="period_valid_dates")]
    def __str__(self): return self.name

class Counter(TenantModel):
    key = models.CharField(max_length=50)
    value = models.PositiveIntegerField(default=0)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["company","key"], name="counter_company_key")]

DOC_KINDS = [
    ("quote","Quotation"),("sales_order","Sales order"),("delivery","Delivery"),
    ("invoice","Sales invoice"),("receipt","Customer receipt"),("sales_return","Customer stock return"),
    ("credit","Customer credit note"),("refund","Customer refund"),
    ("purchase_order","Purchase order"),("grn","Goods receipt"),("bill","Supplier bill"),
    ("payment","Supplier payment"),("purchase_return","Supplier stock return"),
    ("supplier_credit","Supplier credit"),("supplier_refund","Supplier refund"),
    ("transfer","Warehouse transfer"),("adjustment","Stock adjustment"),("opening","Opening balances"),
    ("expense","Expense"),("journal","Manual journal"),
]
STATES = [(x,x.title()) for x in ["draft","submitted","approved","posted","rejected","cancelled","reversed"]]

class DocumentQuerySet(models.QuerySet):
    def update(self, **kwargs):
        if not _posting.get() and self.filter(status__in=["posted","reversed"]).exists():
            raise ValidationError("Posted documents are immutable. Use a reversal.")
        return super().update(**kwargs)
    def delete(self):
        if self.exclude(status="draft").exists():
            raise ValidationError("Only unused drafts may be deleted.")
        return super().delete()

class Document(TenantModel):
    kind = models.CharField(max_length=24, choices=DOC_KINDS)
    number = models.CharField(max_length=60)
    date = models.DateField(default=timezone.localdate)
    due_date = models.DateField(null=True, blank=True)
    party = models.ForeignKey(Party, on_delete=models.PROTECT, null=True, blank=True)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, null=True, blank=True)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, null=True, blank=True, related_name="documents")
    destination = models.ForeignKey(Warehouse, on_delete=models.PROTECT, null=True, blank=True, related_name="incoming_documents")
    source = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="derived")
    cash_account = models.ForeignKey(Account, on_delete=models.PROTECT, null=True, blank=True, related_name="cash_documents")
    status = models.CharField(max_length=12, choices=STATES, default="draft")
    reference = models.CharField(max_length=100, blank=True)
    supplier_invoice = models.CharField(max_length=100, null=True, blank=True)
    notes = models.TextField(blank=True)
    reason = models.CharField(max_length=250, blank=True)
    net = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    tax_total = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    metadata = models.JSONField(default=dict, blank=True)
    version = models.PositiveIntegerField(default=1)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="documents")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="approved_documents")
    approved_at = models.DateTimeField(null=True, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    objects = DocumentQuerySet.as_manager()
    class Meta:
        ordering = ["-date","-id"]
        constraints = [
            models.UniqueConstraint(fields=["company","number"], name="document_company_number"),
            models.UniqueConstraint(fields=["company","party","supplier_invoice"], name="supplier_invoice_unique"),
        ]
        indexes = [models.Index(fields=["company","kind","status","date"])]
    def save(self, *args, **kwargs):
        if self.pk and not _posting.get():
            old = Document.objects.filter(pk=self.pk).values_list("status",flat=True).first()
            if old in ("posted","reversed"):
                raise ValidationError("Posted documents are immutable. Use a linked reversal.")
        return super().save(*args, **kwargs)
    def delete(self, *args, **kwargs):
        if self.status != "draft": raise ValidationError("Only drafts can be deleted.")
        return super().delete(*args, **kwargs)
    def __str__(self): return self.number

class LineQuerySet(models.QuerySet):
    def update(self, **kwargs):
        if not _posting.get() and self.filter(document__status__in=["posted","reversed"]).exists():
            raise ValidationError("Posted lines are immutable.")
        return super().update(**kwargs)
    def delete(self):
        if self.exclude(document__status__in=["draft","rejected"]).exists():
            raise ValidationError("Only draft lines can be removed.")
        return super().delete()

class DocumentLine(TenantModel):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, null=True, blank=True)
    account = models.ForeignKey(Account, on_delete=models.PROTECT, null=True, blank=True)
    source_line = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="derived_lines")
    description = models.CharField(max_length=250, blank=True)
    quantity = models.DecimalField(max_digits=18, decimal_places=3, default=1)
    unit_price = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    discount = models.DecimalField(max_digits=6, decimal_places=3, default=0)
    tax_rate = models.DecimalField(max_digits=6, decimal_places=3, default=0)
    tax_inclusive = models.BooleanField(default=False)
    tax_recoverable = models.BooleanField(default=True)
    net = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    tax_total = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    unit_cost = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    debit = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    credit = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    objects = LineQuerySet.as_manager()
    class Meta:
        ordering = ["id"]
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0)&Q(unit_price__gte=0)&Q(discount__gte=0)&Q(discount__lte=100)&Q(tax_rate__gte=0)&Q(tax_rate__lte=100), name="line_valid_values")]
    def save(self, *args, **kwargs):
        if not _posting.get() and self.document.status not in ("draft","rejected"):
            raise ValidationError("Return the document to draft before changing its lines.")
        return super().save(*args, **kwargs)

class AppendOnlyQuerySet(models.QuerySet):
    def update(self, **kwargs): raise ValidationError("This history is append-only.")
    def delete(self): raise ValidationError("This history cannot be deleted.")

class AppendOnly(TenantModel):
    objects = AppendOnlyQuerySet.as_manager()
    class Meta: abstract = True
    def save(self, *args, **kwargs):
        if self.pk: raise ValidationError("This history is append-only.")
        if not _posting.get(): raise ValidationError("Use the authorized posting service.")
        return super().save(*args, **kwargs)
    def delete(self,*args,**kwargs): raise ValidationError("This history cannot be deleted.")

class Journal(AppendOnly):
    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="journals")
    date = models.DateField()
    reversal = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["document","reversal"], name="document_journal_once")]

class JournalLine(AppendOnly):
    journal = models.ForeignKey(Journal, on_delete=models.PROTECT, related_name="lines")
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    party = models.ForeignKey(Party, on_delete=models.PROTECT, null=True, blank=True)
    debit = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    credit = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    memo = models.CharField(max_length=250, blank=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=(Q(debit__gt=0)&Q(credit=0))|(Q(credit__gt=0)&Q(debit=0)), name="journal_line_one_side")]
        indexes = [models.Index(fields=["company","account","party"])]

class StockBalance(TenantModel):
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    value = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    last_date = models.DateField(null=True)
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["company","warehouse","product"], name="stock_unique"),
            models.CheckConstraint(condition=Q(quantity__gte=0)&Q(value__gte=0), name="stock_nonnegative"),
        ]
    @property
    def average_cost(self): return self.value / self.quantity if self.quantity else Decimal("0")

class StockMovement(AppendOnly):
    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="movements")
    line = models.ForeignKey(DocumentLine, on_delete=models.PROTECT, null=True)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    date = models.DateField()
    quantity = models.DecimalField(max_digits=18, decimal_places=3)
    value = models.DecimalField(max_digits=18, decimal_places=2)
    reversal = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

class Allocation(AppendOnly):
    payment = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="allocations")
    invoice = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="settlements")
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    date = models.DateField(default=timezone.localdate)
    class Meta:
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="allocation_positive")]

class Audit(AppendOnly):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    action = models.CharField(max_length=60)
    object_type = models.CharField(max_length=60, blank=True)
    object_id = models.CharField(max_length=64, blank=True)
    detail = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-id"]

class Idempotency(TenantModel):
    key = models.CharField(max_length=100)
    fingerprint = models.CharField(max_length=64)
    document = models.ForeignKey(Document, on_delete=models.PROTECT)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["company","key"], name="idempotency_company_key")]

class Notification(TenantModel):
    key = models.CharField(max_length=160)
    title = models.CharField(max_length=160)
    url = models.CharField(max_length=250, default="/")
    permission = models.CharField(max_length=60, default="dashboard")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["company","key"], name="notification_unique")]

class NotificationRead(models.Model):
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["notification","user"], name="notification_read_unique")]

class Attachment(TenantModel):
    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="attachments")
    filename = models.CharField(max_length=200)
    storage_name = models.CharField(max_length=200)
    content_type = models.CharField(max_length=80)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

class BankStatementRow(TenantModel):
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    date = models.DateField()
    reference = models.CharField(max_length=120)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    fingerprint = models.CharField(max_length=64)
    match = models.ForeignKey(JournalLine, null=True, blank=True, on_delete=models.PROTECT)
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["company","account","fingerprint"], name="bank_row_unique"),
            models.UniqueConstraint(fields=["match"], name="bank_match_once"),
        ]

class LoginBucket(models.Model):
    key = models.CharField(max_length=64, unique=True)
    attempts = models.PositiveIntegerField(default=0)
    started = models.DateTimeField(default=timezone.now)
    blocked_until = models.DateTimeField(null=True)

class MFAProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    encrypted_secret = models.TextField()
    confirmed = models.BooleanField(default=False)
    last_step = models.BigIntegerField(default=-1)
    recovery_hashes = models.JSONField(default=list)
