import secrets
from datetime import timedelta
from decimal import Decimal
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from erp.models import *
from erp.services.core import *
from erp.services.reports import refresh_notifications

PRODUCTS=[
    ("Thermal receipt paper","Paper & packaging"),("A4 copy paper","Office supplies"),
    ("Packing tape","Paper & packaging"),("Shipping labels","Paper & packaging"),
    ("Ballpoint pen pack","Office supplies"),("Permanent marker set","Office supplies"),
    ("Document folder","Office supplies"),("Desk organizer","Office supplies"),
    ("USB cable","Electronics"),("Wireless mouse","Electronics"),
    ("HDMI cable","Electronics"),("USB hub","Electronics"),
    ("LED desk light","Electronics"),("Extension board","Electronics"),
    ("Safety gloves","Workplace essentials"),("Cleaning cloth pack","Workplace essentials"),
    ("Hand wash refill","Workplace essentials"),("Packaging twine","Paper & packaging"),
    ("Courier envelope","Paper & packaging"),("Bubble wrap roll","Paper & packaging"),
    ("Notebook pack","Office supplies"),("Stapler set","Office supplies"),
    ("Calculator","Electronics"),("Storage box","Workplace essentials"),("Water bottle","Workplace essentials"),
]

def clone_lines(source,quantity=None):
    return [{"product":x.product,"source_line":x,"quantity":quantity or x.quantity,
             "unit_price":x.unit_price,"discount":x.discount,"description":x.description}
            for x in source.lines.all()]

class Command(BaseCommand):
    help="Create isolated, repeatable demonstration workspaces using real posting services."
    def add_arguments(self,parser):
        parser.add_argument("--owner-email",required=True)
        parser.add_argument("--role-accounts",action="store_true")
        parser.add_argument("--allow-production-demo",action="store_true")
    @transaction.atomic
    def handle(self,*args,**opts):
        if not settings.DEBUG and not opts["allow_production_demo"]:
            raise CommandError("Demo creation is disabled outside development; explicitly opt in if intended.")
        try: owner=User.objects.get(email__iexact=opts["owner_email"])
        except User.DoesNotExist: raise CommandError("Create the owner first using setup_local.cmd.")
        if Company.objects.filter(code="paktrade-demo").exists():
            self.stdout.write("Demo already exists; no records or credentials were reset.")
            return
        c=provision_company("PakTrade Demo","paktrade-demo",owner,True)
        c.address="Demo Business Centre, Lahore, Pakistan"
        c.email="accounts@example.test";c.save()
        wh=Warehouse.objects.get(company=c)
        branch=Branch.objects.create(company=c,name="Gulberg branch")
        wh2=Warehouse.objects.create(company=c,branch=branch,name="Gulberg warehouse")
        products=[]
        for i,(name,category) in enumerate(PRODUCTS):
            cost=Decimal(100+25*i)
            products.append(Product.objects.create(company=c,sku=f"PT-{i+1:04d}",name=name,category=category,
                          sale_price=money(cost*Decimal("1.45")),reorder_level=15))
        customers=[Party.objects.create(company=c,kind="customer",name=name,email=f"customer{i+1}@example.test",terms_days=7,
                       address="Demonstration address, Lahore") for i,name in enumerate([
                       "Bright Office Supplies","Urban Mart","Cedar Traders","Northstar Retail","Evergreen Stores",
                       "Bluebird Distribution","Cornerstone Supply","Maple Business Centre","Riverfront Market","Horizon Traders"])]
        suppliers=[Party.objects.create(company=c,kind="supplier",name=name,email=f"supplier{i+1}@example.test",terms_days=15)
                   for i,name in enumerate(["Atlas Wholesale Demo","Prime Paper Demo","Nova Electronics Demo","Metro Packaging Demo","Unity Supply Demo"])]
        bank=Account.objects.get(company=c,code="1100")
        capital=Account.objects.get(company=c,code="3000")
        start=today(c)-timedelta(days=30)
        def posted(kind,header,lines,ref):
            d=create_document(c,owner,kind,header,lines)
            return post_document(d,owner,"demo:"+ref,"Demonstration setup approved by owner")
        posted("opening",{"date":start},[{"account":bank,"debit":"1500000"},{"account":capital,"credit":"1500000"}],"opening")
        purchase_lines=[{"product":p,"quantity":100,"unit_price":100+25*i} for i,p in enumerate(products)]
        po=posted("purchase_order",{"date":start,"party":suppliers[0],"warehouse":wh},purchase_lines,"po")
        grn=posted("grn",{"date":start,"party":suppliers[0],"warehouse":wh,"source":po},clone_lines(po),"grn")
        bill=posted("bill",{"date":start,"party":suppliers[0],"warehouse":wh,"source":grn,"supplier_invoice":"DEMO-SUP-001"},clone_lines(grn),"bill")
        posted("payment",{"date":start+timedelta(days=1),"party":suppliers[0],"cash_account":bank,
               "source":bill,"amount":money(bill.total*Decimal(".6"))},[],"supplier-payment")
        for day in range(27):
            stamp=start+timedelta(days=day+3)
            customer=customers[day%len(customers)]
            selected=[products[(day+j*3)%len(products)] for j in range(3)]
            lines=[{"product":p,"quantity":2+(day+j)%4,"unit_price":p.sale_price} for j,p in enumerate(selected)]
            order=posted("sales_order",{"date":stamp,"party":customer,"warehouse":wh},lines,f"so-{day}")
            delivery=posted("delivery",{"date":stamp,"party":customer,"warehouse":wh,"source":order},clone_lines(order),f"delivery-{day}")
            invoice=posted("invoice",{"date":stamp,"party":customer,"warehouse":wh,"source":delivery},clone_lines(delivery),f"invoice-{day}")
            paid=money(invoice.total*(Decimal("1") if day%3==0 else Decimal(".65")))
            posted("receipt",{"date":stamp,"party":customer,"cash_account":bank,"source":invoice,"amount":paid},[],f"receipt-{day}")
            if day%8==1:
                source_line=delivery.lines.first()
                posted("sales_return",{"date":stamp,"party":customer,"warehouse":wh,"source":delivery},
                       [{"product":source_line.product,"source_line":source_line,"quantity":1,"unit_price":source_line.unit_price}],f"return-{day}")
                il=invoice.lines.first()
                posted("credit",{"date":stamp,"party":customer,"warehouse":wh,"source":invoice},
                       [{"product":il.product,"source_line":il,"quantity":1,"unit_price":il.unit_price}],f"credit-{day}")
        posted("transfer",{"warehouse":wh,"destination":wh2},[{"product":p,"quantity":12,"unit_price":p.sale_price} for p in products[:5]],"transfer")
        expense=Account.objects.get(company=c,code="6000")
        posted("expense",{"cash_account":bank,"notes":"Demo office utilities"},[{"account":expense,"quantity":1,"unit_price":8500,"description":"Office utilities"}],"expense")
        draft=create_document(c,owner,"quote",{"party":customers[2],"warehouse":wh},[
            {"product":products[1],"quantity":30,"unit_price":products[1].sale_price},
            {"product":products[5],"quantity":40,"unit_price":products[5].sale_price}])
        approval=create_document(c,owner,"purchase_order",{"party":suppliers[1],"warehouse":wh},
                    [{"product":products[0],"quantity":1500,"unit_price":100}])
        transition(approval,owner,"submit")
        other=provision_company("Crescent Demo","crescent-demo",owner,True)
        Product.objects.create(company=other,sku="CR-001",name="Crescent sample item",sale_price=250)
        refresh_notifications(c)
        if opts["role_accounts"]:
            for role,_ in ROLES:
                if role=="owner":continue
                email=f"{role}@paktrade.example.test"
                if User.objects.filter(email=email).exists():continue
                password=secrets.token_urlsafe(18)
                user=User.objects.create_user(username=email,email=email,password=password,must_change_password=True)
                Membership.objects.create(company=c,user=user,role=role)
                self.stdout.write(f"{role}: {email} | One-time password: {password}")
        self.stdout.write(self.style.SUCCESS("Demo ready: PakTrade Demo and Crescent Demo. Choose a workspace from the top bar."))
        self.stdout.write("25 products, 10 customers, 5 suppliers, two warehouses, and linked purchase/sale/payment/return transactions.")
