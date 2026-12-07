from django.core.exceptions import PermissionDenied
from .models import Membership, Warehouse, Document
from django.utils import timezone

ALL_PERMISSIONS = {
    "dashboard","customers.view","customers.write","suppliers.view","suppliers.write",
    "products.view","products.write","sales.view","sales.write","purchases.view","purchases.write",
    "inventory.view","inventory.write","accounting.view","accounting.write","reports.view",
    "reports.financial","approvals","team","settings","audit","imports","exports",
}
ROLE_PERMISSIONS = {
    "owner": ALL_PERMISSIONS,
    "manager": ALL_PERMISSIONS - {"team","settings","accounting.write"},
    "accountant": {"dashboard","customers.view","suppliers.view","products.view","sales.view","sales.write",
                   "purchases.view","purchases.write","inventory.view","accounting.view","accounting.write",
                   "reports.view","reports.financial","approvals","audit","exports"},
    "sales": {"dashboard","customers.view","customers.write","products.view","sales.view","sales.write","inventory.view","reports.view","exports"},
    "purchasing": {"dashboard","suppliers.view","suppliers.write","products.view","purchases.view","purchases.write","inventory.view","reports.view","exports"},
    "warehouse": {"dashboard","products.view","inventory.view","inventory.write","sales.view","purchases.view","reports.view"},
    "auditor": {"dashboard","customers.view","suppliers.view","products.view","sales.view","purchases.view",
                "inventory.view","accounting.view","reports.view","reports.financial","audit","exports"},
}
SALES = {"quote","sales_order","invoice","credit"}
PURCHASES = {"purchase_order","bill","supplier_credit"}
INVENTORY = {"delivery","grn","sales_return","purchase_return","transfer","adjustment"}
FINANCE = {"receipt","payment","refund","supplier_refund","opening","expense","journal"}

def kind_permission(kind, write=False):
    group = "sales" if kind in SALES else "purchases" if kind in PURCHASES else "inventory" if kind in INVENTORY else "accounting"
    return group + (".write" if write else ".view")

def permits(member, permission):
    return bool(member and member.active and (not member.expires_at or member.expires_at>timezone.now()) and member.user.is_active and member.company.active and
                permission in (ROLE_PERMISSIONS.get(member.role, set()) | set(member.permissions)))

def membership(company, user):
    if not user or not user.is_authenticated: raise PermissionDenied("Please sign in.")
    result = Membership.objects.select_related("company","user").filter(company=company,user=user,active=True).first()
    if not result or not result.company.active or not user.is_active or (result.expires_at and result.expires_at<=timezone.now()):
        raise PermissionDenied("Your company access is unavailable.")
    return result

def require(company, user, permission, document=None):
    member = membership(company,user)
    if not permits(member,permission): raise PermissionDenied("You do not have permission for this action.")
    if document is not None:
        if document.company_id != company.pk: raise PermissionDenied("Document unavailable.")
        branch_ids = list(member.branches.values_list("id",flat=True))
        if branch_ids and document.branch_id not in branch_ids: raise PermissionDenied("This branch is outside your access.")
        allowed = warehouses(member)
        for field in ("warehouse_id","destination_id"):
            wid = getattr(document,field,None)
            if wid and not allowed.filter(pk=wid).exists(): raise PermissionDenied("This warehouse is outside your access.")
    return member

def warehouses(member):
    qs = Warehouse.objects.filter(company=member.company,active=True)
    if member.branches.exists(): qs = qs.filter(branch__in=member.branches.all())
    if member.warehouses.exists(): qs = qs.filter(pk__in=member.warehouses.all())
    return qs

def documents(member):
    qs = Document.objects.filter(company=member.company)
    if member.branches.exists(): qs=qs.filter(branch__in=member.branches.all())
    if member.warehouses.exists():
        from django.db.models import Q
        qs=qs.filter(Q(warehouse__isnull=True)|Q(warehouse__in=member.warehouses.all())).filter(Q(destination__isnull=True)|Q(destination__in=member.warehouses.all()))
    if member.branches.exists():
        from django.db.models import Q
        qs=qs.filter(Q(destination__isnull=True)|Q(destination__branch__in=member.branches.all()))
    return qs

def allowed_notifications(member):
    from .models import Notification,StockBalance
    stock_ids=set(StockBalance.objects.filter(company=member.company,warehouse__in=warehouses(member)).values_list("pk",flat=True))
    doc_ids=set(documents(member).values_list("pk",flat=True))
    result=[]
    for n in Notification.objects.filter(company=member.company,active=True).order_by("-created_at"):
        if not permits(member,n.permission):continue
        kind,_,pk=n.key.partition(":")
        if kind=="stock" and (not pk.isdigit() or int(pk) not in stock_ids):continue
        if kind in ("approval","due") and (not pk.isdigit() or int(pk) not in doc_ids):continue
        result.append(n)
    return result

def full_finance_access(member):
    return permits(member,"reports.financial") and not member.branches.exists() and not member.warehouses.exists()
