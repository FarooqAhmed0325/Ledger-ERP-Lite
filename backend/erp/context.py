from .models import Membership,Notification,NotificationRead
from .permissions import permits,allowed_notifications

NAV=[
    ("Overview","/","dashboard","dashboard"),
    ("Sales","/sales/","sales.view","sales"),
    ("Purchases","/purchases/","purchases.view","purchases"),
    ("Inventory","/inventory/","inventory.view","inventory"),
    ("Customers","/masters/customers/","customers.view","customers"),
    ("Suppliers","/masters/suppliers/","suppliers.view","suppliers"),
    ("Accounting","/accounting/","accounting.view","accounting"),
    ("Reports","/reports/","reports.view","reports"),
    ("Approvals","/approvals/","approvals","approvals"),
    ("Team & access","/team/","team","team"),
    ("Audit log","/audit/","audit","audit"),
    ("Settings","/settings/","settings","settings"),
]

def workspace(request):
    member=getattr(request,"member",None)
    nav=[{"label":label,"url":url,"icon":icon,"active":request.path==url if url=="/" else request.path.startswith(url)}
         for label,url,permission,icon in NAV if permits(member,permission)]
    unread=0
    if member:
        read=set(NotificationRead.objects.filter(user=request.user).values_list("notification_id",flat=True))
        unread=sum(1 for n in allowed_notifications(member) if n.pk not in read)
    children={
        "sales":[("Quotations","quote"),("Orders","sales_order"),("Deliveries","delivery"),("Invoices","invoice"),("Returns","sales_return"),("Credit notes","credit")],
        "purchases":[("Orders","purchase_order"),("Goods receipts","grn"),("Supplier bills","bill"),("Returns","purchase_return"),("Supplier credits","supplier_credit")],
    }
    from .permissions import kind_permission
    for item in nav:
        item["children"]=[{"label":label,"url":item["url"]+"?kind="+kind} for label,kind in children.get(item["icon"],[]) if permits(member,kind_permission(kind))]
    return {"company":getattr(request,"company",None),"member":member,"nav_items":nav,
            "workspaces":Membership.objects.filter(user=request.user,active=True,company__active=True).select_related("company") if request.user.is_authenticated else [],
            "notification_count":unread,"app_name":"Ledger ERP Lite"}
