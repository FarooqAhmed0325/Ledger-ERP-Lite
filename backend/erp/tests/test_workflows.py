from decimal import Decimal as D
from datetime import timedelta
from django.test import TestCase,Client,override_settings
from django.core.exceptions import ValidationError,PermissionDenied
from django.db.models import Sum
from erp.models import *
from erp.services.core import *
from erp.services.operations import allocate_credit,quick_sale,revise_document,match_statement
from erp.services.reports import financial,aging,safe_csv
from erp.tests.test_posting import PostingTests
from erp.permissions import documents,allowed_notifications

class WorkflowTests(TestCase):
    setUp=PostingTests.setUp
    post=PostingTests.post
    child=PostingTests.child
    purchase=PostingTests.purchase
    sale=PostingTests.sale
    def balance(self,code):
        entries=JournalLine.objects.filter(company=self.c,account__code=code)
        totals=entries.aggregate(d=Sum('debit'),c=Sum('credit'))
        return (totals['d'] or D(0))-(totals['c'] or D(0))
    def test_return_before_billing_clears_grni(self):
        po=self.post('purchase_order',{'party':self.supplier,'warehouse':self.wh},[{'product':self.product,'quantity':10,'unit_price':500}])
        grn=self.child('grn',po)
        ret=self.child('purchase_return',grn,2)
        bill=self.child('bill',grn,8)
        self.assertEqual(self.balance('2100'),D(0));self.assertEqual(self.balance('1310'),D(0))
        self.assertEqual(outstanding(bill),D('4000'))
        with self.assertRaises(ValidationError):self.child('bill',grn,1)
        with self.assertRaises(ValidationError):self.child('supplier_credit',ret,1)
    def test_return_after_billing_credit_allocation_refund(self):
        grn,bill=self.purchase()
        self.post('payment',{'party':self.supplier,'source':bill,'cash_account':self.bank,'amount':50000},[])
        ret=self.child('purchase_return',grn,2)
        credit=self.child('supplier_credit',ret,2)
        self.assertEqual(self.balance('1310'),D(0))
        refund=self.post('supplier_refund',{'source':credit,'party':self.supplier,'cash_account':self.bank,'amount':1000},[])
        self.assertEqual(party_balance(self.c,self.supplier),D(0));self.assertEqual(available_credit(credit),D(0))
        with self.assertRaises(ValidationError):self.post('supplier_refund',{'source':credit,'party':self.supplier,'cash_account':self.bank,'amount':1},[])
        with self.assertRaises(ValidationError):reverse_document(bill,self.user,'Incorrect bill')
    def test_fractional_partial_bills_clear_receipt_rounding(self):
        po=self.post('purchase_order',{'party':self.supplier,'warehouse':self.wh},[{'product':self.product,'quantity':3,'unit_price':D('.333333')}])
        grn=self.child('grn',po)
        for _ in range(3):self.child('bill',grn,1)
        self.assertEqual(self.balance('2100'),D('0'))
        self.assertEqual(self.balance('1300'),D('1.00'))
        self.assertEqual(self.balance('5100'),D('-.01'))
    def test_refunded_advance_cannot_be_allocated_again(self):
        self.purchase();delivery,invoice=self.sale()
        receipt=self.post('receipt',{'party':self.customer,'cash_account':self.bank,'amount':20000},[])
        self.post('refund',{'source':receipt,'party':self.customer,'cash_account':self.bank,'amount':4000},[])
        allocate_credit(receipt,self.user,[{'invoice':invoice.pk,'amount':'16000'}],'allocation-1')
        self.assertEqual(outstanding(invoice),D(0));self.assertEqual(available_credit(receipt),D(0))
        self.assertEqual(party_balance(self.c,self.customer),D(0))
    def test_receipt_split_allocations_and_retry(self):
        self.purchase();_,a=self.sale(2);_,b=self.sale(3)
        receipt=self.post('receipt',{'party':self.customer,'cash_account':self.bank,'amount':4000},[])
        items=[{'invoice':a.pk,'amount':'1600'},{'invoice':b.pk,'amount':'2400'}]
        allocate_credit(receipt,self.user,items,'alloc');allocate_credit(receipt,self.user,items,'alloc')
        self.assertEqual(receipt.allocations.count(),2);self.assertEqual(party_balance(self.c,self.customer),D(0))
        with self.assertRaises(ValidationError):allocate_credit(receipt,self.user,[{'invoice':b.pk,'amount':1}],'more')
    def test_price_variance_does_not_revalue_issues(self):
        po=self.post('purchase_order',{'party':self.supplier,'warehouse':self.wh},[{'product':self.product,'quantity':100,'unit_price':500}])
        grn=self.child('grn',po);self.sale();self.child('bill',grn,100,510)
        self.assertEqual(self.balance('1300'),D(40000));self.assertEqual(self.balance('5100'),D(1000));self.assertEqual(self.balance('2100'),D(0))
    def test_inclusive_and_exclusive_tax_snapshots(self):
        tax=TaxCode.objects.create(company=self.c,name='Test 10%',rate=10,inclusive=True,recoverable=True)
        po=self.post('purchase_order',{'party':self.supplier,'warehouse':self.wh},[{'product':self.product,'quantity':10,'unit_price':550,'tax':tax}])
        tax.rate=20;tax.save()
        grn=self.child('grn',po);bill=self.child('bill',grn)
        self.assertEqual(bill.net,D(5000));self.assertEqual(bill.tax_total,D(500));self.assertEqual(self.balance('1500'),D(500))
        self.assertEqual(self.balance('1300'),D(5000));self.assertEqual(self.balance('2100'),D(0))
    def test_damaged_return_does_not_restock(self):
        self.purchase();delivery,invoice=self.sale()
        src=delivery.lines.first()
        self.post('sales_return',{'source':delivery,'party':self.customer,'warehouse':self.wh,'metadata':{'restock':False},'reason':'Damaged'},[{'product':self.product,'source_line':src,'quantity':2,'unit_price':800}])
        self.child('credit',invoice,2)
        self.assertEqual(StockBalance.objects.get(product=self.product).quantity,D(80));self.assertEqual(self.balance('5000'),D(10000))
    def test_reversal_preserves_original_and_restores_values(self):
        grn,bill=self.purchase()
        with self.assertRaises(ValidationError):reverse_document(grn,self.user,'Cancel purchase')
        reverse_document(bill,self.user,'Cancel supplier bill');reverse_document(grn,self.user,'Cancel receipt')
        self.assertEqual(StockBalance.objects.get(product=self.product).quantity,D(0));self.assertEqual(self.balance('1300'),D(0));self.assertEqual(self.balance('2000'),D(0))
        self.assertEqual(Journal.objects.filter(document=bill).count(),2)
    def test_quick_sale_retry_is_atomic(self):
        self.purchase()
        header={'party':self.customer,'warehouse':self.wh,'cash_account':self.bank}
        lines=[{'product':self.product,'quantity':2,'unit_price':800}]
        invoice=quick_sale(self.c,self.user,header,lines,'checkout',800)
        again=quick_sale(self.c,self.user,header,lines,'checkout',800)
        self.assertEqual(invoice.pk,again.pk);self.assertEqual(outstanding(invoice),D(800))
        count=Document.objects.count()
        with self.assertRaises(ValidationError):quick_sale(self.c,self.user,header,[{'product':self.product,'quantity':9999,'unit_price':800}],'bad-checkout')
        self.assertEqual(Document.objects.count(),count)
    def test_credit_limit_requires_audited_override(self):
        self.purchase();self.customer.credit_limit=100;self.customer.save()
        so=self.post('sales_order',{'party':self.customer,'warehouse':self.wh},[{'product':self.product,'quantity':1,'unit_price':800}]);delivery=self.child('delivery',so)
        doc=create_document(self.c,self.user,'invoice',{'source':delivery,'party':self.customer,'warehouse':self.wh},[{'product':self.product,'source_line':delivery.lines.first(),'quantity':1,'unit_price':800}])
        with self.assertRaises(ValidationError):post_document(doc,self.user,'limit')
        post_document(doc,self.user,'limit','Approved customer exception')
        self.assertTrue(Audit.objects.filter(action='credit_limit.override').exists())
    def test_approval_and_stale_edit(self):
        self.c.approval_threshold=100;self.c.save()
        header={'party':self.supplier,'warehouse':self.wh};lines=[{'product':self.product,'quantity':2,'unit_price':100}]
        doc=create_document(self.c,self.user,'purchase_order',header,lines)
        with self.assertRaises(ValidationError):post_document(doc,self.user,'approval')
        doc=transition(doc,self.user,'submit')
        with self.assertRaises(ValidationError):transition(doc,self.user,'approve')
        doc=transition(doc,self.user,'approve','Owner review completed')
        doc=revise_document(doc,self.user,header,lines,doc.version)
        self.assertEqual(doc.status,'draft');self.assertIsNone(doc.approved_by)
        with self.assertRaises(ValidationError):revise_document(doc,self.user,header,lines,0)
    def test_bank_match_amount_and_uniqueness(self):
        opening=self.post('opening',{},[{'account':self.bank,'debit':1000},{'account':self.capital,'credit':1000}])
        entry=JournalLine.objects.get(journal__document=opening,account=self.bank)
        row=BankStatementRow.objects.create(company=self.c,account=self.bank,date=today(self.c),amount=1000,reference='BANK1',fingerprint='1')
        match_statement(self.c,self.user,row,entry)
        with self.assertRaises(ValidationError):match_statement(self.c,self.user,row,entry)
        with self.assertRaises(ValidationError):reverse_document(opening,self.user,'Incorrect bank balance')
        match_statement(self.c,self.user,row,None);reverse_document(opening,self.user,'Incorrect bank balance')
    def test_cash_expense_is_not_payable_again(self):
        expense=self.post('expense',{'party':self.supplier,'cash_account':self.bank},[{'account':Account.objects.get(company=self.c,code='6000'),'quantity':1,'unit_price':100}])
        self.assertEqual(outstanding(expense),D(0))
        with self.assertRaises(ValidationError):self.post('payment',{'source':expense,'party':self.supplier,'cash_account':self.bank,'amount':100},[])
    def test_backdated_stock_and_invalid_numbers_rejected(self):
        self.purchase()
        with self.assertRaises(ValidationError):self.post('adjustment',{'warehouse':self.wh,'date':today(self.c)-timedelta(days=1),'reason':'Test'},[{'product':self.product,'quantity':1,'unit_price':500}])
        for value in ['NaN','Infinity','-Infinity','99999999999999']:
            with self.assertRaises(ValidationError):money(value)
    def test_csv_formula_injection(self):
        self.assertEqual(safe_csv('=SUM(A1:A2)'),"'=SUM(A1:A2)")
        self.assertEqual(safe_csv('  @cmd'),"'  @cmd")
        self.assertEqual(safe_csv(D('-2.50')),'-2.50')
