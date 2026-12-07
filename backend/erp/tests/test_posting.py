from decimal import Decimal as D
from django.test import TestCase,TransactionTestCase
from django.core.exceptions import ValidationError,PermissionDenied
from django.db.models import Sum
from erp.models import *
from erp.services.core import *
from erp.services.reports import financial,trial_balance

class PostingTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_user(username="owner@example.test",email="owner@example.test",password="Test-account-only-934!")
        self.c=provision_company("Test company","test-company",self.user)
        self.wh=Warehouse.objects.get(company=self.c)
        self.product=Product.objects.create(company=self.c,sku="P1",name="Test item",sale_price=800)
        self.customer=Party.objects.create(company=self.c,kind="customer",name="Customer")
        self.supplier=Party.objects.create(company=self.c,kind="supplier",name="Supplier")
        self.bank=Account.objects.get(company=self.c,code="1100")
        self.capital=Account.objects.get(company=self.c,code="3000")
        self.sequence=0
    def post(self,kind,header,lines):
        self.sequence+=1
        d=create_document(self.c,self.user,kind,header,lines)
        return post_document(d,self.user,f"key-{self.sequence}","Test owner override")
    def child(self,kind,source,quantity=None,price=None):
        lines=[{"product":x.product,"source_line":x,"quantity":quantity or x.quantity,
                "unit_price":price if price is not None else x.unit_price} for x in source.lines.all()]
        return self.post(kind,{"source":source,"party":source.party,"warehouse":self.wh,
                               "supplier_invoice":f"SUP-{self.sequence}","reason":"Test"},lines)
    def purchase(self):
        po=self.post("purchase_order",{"party":self.supplier,"warehouse":self.wh},
                     [{"product":self.product,"quantity":100,"unit_price":500}])
        grn=self.child("grn",po)
        bill=self.child("bill",grn)
        return grn,bill
    def sale(self,quantity=20):
        so=self.post("sales_order",{"party":self.customer,"warehouse":self.wh},
                     [{"product":self.product,"quantity":quantity,"unit_price":800}])
        delivery=self.child("delivery",so)
        return delivery,self.child("invoice",delivery)
    def test_full_financial_acceptance(self):
        self.post("opening",{},[{"account":self.bank,"debit":100000},{"account":self.capital,"credit":100000}])
        grn,bill=self.purchase()
        delivery,invoice=self.sale()
        receipt=self.post("receipt",{"source":invoice,"party":self.customer,"cash_account":self.bank,"amount":10000},[])
        self.post("payment",{"source":bill,"party":self.supplier,"cash_account":self.bank,"amount":30000},[])
        self.assertEqual(financial(self.c)["gross_profit"],D("6000"))
        self.assertEqual(outstanding(invoice),D("6000"))
        self.child("sales_return",delivery,2)
        self.child("credit",invoice,2)
        report=financial(self.c)
        self.assertEqual(report,{"sales":D("14400"),"cogs":D("9000"),"gross_profit":D("5400"),
                                "expenses":D("9000"),"profit":D("5400"),"cash":D("80000"),
                                "receivables":D("4400"),"payables":D("20000"),"inventory":D("41000")})
        stock=StockBalance.objects.get(company=self.c,product=self.product)
        self.assertEqual(stock.quantity,D("82"));self.assertEqual(stock.value,D("41000"))
        for journal in Journal.objects.filter(company=self.c):
            totals=journal.lines.aggregate(d=Sum("debit"),c=Sum("credit"))
            self.assertEqual(totals["d"],totals["c"])
        count=Journal.objects.count()
        post_document(receipt,self.user,"repeated-key")
        self.assertEqual(Journal.objects.count(),count)
        self.assertEqual(sum(x["balance"] for x in trial_balance(self.c)),D("0"))
        self.assertEqual(outstanding(invoice),D("4400"))
    def test_atomic_insufficient_stock(self):
        self.purchase()
        so=self.post("sales_order",{"party":self.customer,"warehouse":self.wh},
                     [{"product":self.product,"quantity":101,"unit_price":800}])
        count=Journal.objects.count()
        with self.assertRaises(ValidationError):self.child("delivery",so)
        self.assertEqual(Journal.objects.count(),count)
        self.assertEqual(StockBalance.objects.get(product=self.product).quantity,D("100"))
    def test_cross_company_relationship_rejected(self):
        other=provision_company("Other","other",self.user)
        p=Product.objects.create(company=other,name="Other product",sku="OTHER")
        with self.assertRaises(ValidationError):
            self.post("quote",{"party":self.customer},[{"product":p,"quantity":1,"unit_price":1}])
    def test_read_only_role_cannot_post(self):
        viewer=User.objects.create_user(username="viewer@example.test",email="viewer@example.test")
        Membership.objects.create(company=self.c,user=viewer,role="auditor")
        with self.assertRaises(PermissionDenied):
            create_document(self.c,viewer,"sales_order",{"party":self.customer},[{"product":self.product,"quantity":1,"unit_price":1}])
    def test_posted_history_is_immutable(self):
        grn,bill=self.purchase()
        with self.assertRaises(ValidationError):Document.objects.filter(pk=bill.pk).update(total=1)
        with self.assertRaises(ValidationError):bill.lines.update(quantity=1)
        with self.assertRaises(ValidationError):JournalLine.objects.all().delete()
    def test_closed_period(self):
        Period.objects.filter(company=self.c,start__lte=today(self.c),end__gte=today(self.c)).update(closed=True)
        with self.assertRaises(ValidationError):self.purchase()
    def test_double_source_lines_cannot_overfulfill(self):
        po=self.post("purchase_order",{"party":self.supplier,"warehouse":self.wh},
                     [{"product":self.product,"quantity":10,"unit_price":500}])
        src=po.lines.first()
        with self.assertRaises(ValidationError):
            self.post("grn",{"party":self.supplier,"warehouse":self.wh,"source":po},
                      [{"product":self.product,"source_line":src,"quantity":6,"unit_price":500}]*2)
    def test_transfer_preserves_company_valuation(self):
        self.purchase()
        wh2=Warehouse.objects.create(company=self.c,branch=self.wh.branch,name="Second")
        self.post("transfer",{"warehouse":self.wh,"destination":wh2},[{"product":self.product,"quantity":15,"unit_price":0}])
        self.assertEqual(sum(x.value for x in StockBalance.objects.filter(company=self.c)),D("50000"))
        self.assertEqual(financial(self.c)["inventory"],D("50000"))
