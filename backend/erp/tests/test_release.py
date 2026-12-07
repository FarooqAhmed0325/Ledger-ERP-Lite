from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
import importlib.util
from django.core.exceptions import ValidationError
from django.db import connections,close_old_connections
from django.test import SimpleTestCase,TestCase,TransactionTestCase,skipUnlessDBFeature
from erp.models import *
from erp.services.core import *
from erp.services.operations import allocate_credit,revise_document
from erp.services.reports import aging,financial,ledger_rows
from erp.tests import test_posting

class ReleaseAccountingTests(TestCase):
    setUp=test_posting.PostingTests.setUp
    post=test_posting.PostingTests.post
    child=test_posting.PostingTests.child
    purchase=test_posting.PostingTests.purchase
    sale=test_posting.PostingTests.sale

    def test_later_allocation_does_not_rewrite_historical_aging(self):
        previous=today(self.c)-timedelta(days=10)
        with patch('erp.services.core.today',return_value=previous):
            self.purchase();_,invoice=self.sale()
            receipt=self.post('receipt',{'party':self.customer,'cash_account':self.bank,'amount':10000},[])
        allocate_credit(receipt,self.user,[{'invoice':invoice.pk,'amount':'10000'}],'dated-allocation')
        historical=aging(self.c,'customer',previous)[0]
        current=aging(self.c,'customer')[0]
        self.assertEqual((historical['open'],historical['credits'],historical['balance']),(D(16000),D(10000),D(6000)))
        self.assertEqual((current['open'],current['credits'],current['balance']),(D(6000),D(0),D(6000)))
        self.assertEqual(receipt.allocations.get().date,today(self.c))

    def test_asof_reports_exclude_later_reversal(self):
        previous=today(self.c)-timedelta(days=10)
        with patch('erp.services.core.today',return_value=previous):
            self.purchase();_,invoice=self.sale()
            receipt=self.post('receipt',{'party':self.customer,'source':invoice,'cash_account':self.bank,'amount':10000},[])
        reverse_document(receipt,self.user,'Returned customer payment')
        self.assertEqual(aging(self.c,'customer',previous)[0]['balance'],D(6000))
        self.assertEqual(aging(self.c,'customer')[0]['balance'],D(16000))
        opening,rows,closing=ledger_rows(self.c,self.bank,start=today(self.c),end=today(self.c))
        self.assertEqual((opening,closing),(D(10000),D(0)))
        self.assertEqual(len(rows),1)

    def test_mixed_damaged_and_accepted_returns_restore_only_accepted_cost(self):
        self.purchase();delivery,_=self.sale(10)
        self.post('sales_return',{'source':delivery,'party':self.customer,'warehouse':self.wh,'metadata':{'restock':False},'reason':'Damaged'},
                  [{'product':self.product,'source_line':delivery.lines.first(),'quantity':2,'unit_price':800}])
        self.child('sales_return',delivery,8)
        balance=StockBalance.objects.get(product=self.product)
        self.assertEqual((balance.quantity,balance.value),(D(98),D(49000)))
        self.assertEqual(financial(self.c)['cogs'],D(1000))

    def test_edit_preserves_tax_snapshot_and_allows_explicit_zero_code(self):
        tax=TaxCode.objects.create(company=self.c,name='10%',rate=10)
        header={'party':self.customer,'warehouse':self.wh}
        doc=create_document(self.c,self.user,'quote',header,[{'product':self.product,'quantity':1,'unit_price':100,'tax':tax}])
        tax.rate=20;tax.save()
        line=doc.lines.get()
        doc=revise_document(doc,self.user,header,[{'original_line':line,'product':self.product,'quantity':2,'unit_price':100}],doc.version)
        self.assertEqual((doc.tax_total,doc.total),(D(20),D(220)))
        zero=TaxCode.objects.create(company=self.c,name='Zero',rate=0)
        doc=revise_document(doc,self.user,header,[{'original_line':doc.lines.get(),'product':self.product,'quantity':2,'unit_price':100,'tax':zero}],doc.version)
        self.assertEqual(doc.total,D(200))

    def test_archiving_product_blocks_a_preexisting_draft(self):
        doc=create_document(self.c,self.user,'quote',{'party':self.customer},[{'product':self.product,'quantity':1,'unit_price':100}])
        self.product.active=False;self.product.save()
        with self.assertRaises(ValidationError):post_document(doc,self.user,'archived')

    def test_invalid_url_identifiers_fail_closed(self):
        from django.test import Client
        client=Client();client.force_login(self.user)
        for url in ('/inventory/?warehouse=abc','/reports/ledger/?account=abc','/documents/new/invoice/?source=abc','/accounting/reconcile/?account=abc'):
            self.assertEqual(client.get(url).status_code,404,url)
        self.assertEqual(client.post('/switch-company/',{'company':'abc'}).status_code,404)

    def test_manager_can_approve_without_accounting_write(self):
        manager=User.objects.create_user(username='manager@example.test',email='manager@example.test')
        Membership.objects.create(company=self.c,user=manager,role='manager')
        doc=create_document(self.c,self.user,'journal',{},[{'account':self.bank,'debit':100},{'account':self.capital,'credit':100}])
        doc=transition(doc,self.user,'submit')
        doc=transition(doc,manager,'approve','Reviewed by manager')
        self.assertEqual(doc.status,'approved')
        from django.core.exceptions import PermissionDenied
        with self.assertRaises(PermissionDenied):post_document(doc,manager,'unauthorized-manager')

@skipUnlessDBFeature("has_select_for_update")
class ConcurrentPostingTests(TransactionTestCase):
    setUp=test_posting.PostingTests.setUp
    post=test_posting.PostingTests.post
    child=test_posting.PostingTests.child
    purchase=test_posting.PostingTests.purchase

    def race(self,operations):
        barrier=Barrier(len(operations))
        def run(operation):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return ('ok',operation())
            except ValidationError:return ('rejected',None)
            finally:connections.close_all()
        with ThreadPoolExecutor(max_workers=len(operations)) as pool:
            return list(pool.map(run,operations))

    def test_simultaneous_posts_write_one_receipt_and_journal(self):
        po=self.post('purchase_order',{'party':self.supplier,'warehouse':self.wh},[{'product':self.product,'quantity':10,'unit_price':500}])
        doc=create_document(self.c,self.user,'grn',{'party':self.supplier,'warehouse':self.wh,'source':po},
                            [{'product':self.product,'source_line':po.lines.get(),'quantity':10,'unit_price':500}])
        results=self.race([lambda:post_document(doc,self.user,'concurrent-receipt').pk]*2)
        self.assertEqual([r[0] for r in results],['ok','ok'])
        self.assertEqual(Journal.objects.filter(document=doc).count(),1)
        self.assertEqual(StockMovement.objects.filter(document=doc).count(),1)
        self.assertEqual(StockBalance.objects.get(product=self.product).quantity,D(10))

    def test_simultaneous_deliveries_cannot_oversell(self):
        self.purchase();docs=[]
        for _ in range(2):
            order=self.post('sales_order',{'party':self.customer,'warehouse':self.wh},[{'product':self.product,'quantity':60,'unit_price':800}])
            docs.append(create_document(self.c,self.user,'delivery',{'source':order,'party':self.customer,'warehouse':self.wh},
                         [{'product':self.product,'source_line':order.lines.get(),'quantity':60,'unit_price':800}]))
        results=self.race([lambda d=d:post_document(d,self.user,'race-'+str(d.pk)).pk for d in docs])
        self.assertEqual(sorted(r[0] for r in results),['ok','rejected'])
        self.assertEqual(StockBalance.objects.get(product=self.product).quantity,D(40))
        self.assertEqual(Journal.objects.filter(document__in=docs).count(),1)

    def test_simultaneous_document_numbers_are_unique(self):
        results=self.race([lambda:create_document(self.c,self.user,'quote',{'party':self.customer},
                           [{'product':self.product,'quantity':1,'unit_price':100}]).number]*2)
        self.assertEqual([r[0] for r in results],['ok','ok'])
        self.assertEqual(len({r[1] for r in results}),2)

class InstallerTests(SimpleTestCase):
    def test_proxy_client_address_cannot_be_spoofed(self):
        from django.test import RequestFactory,override_settings
        from erp.security import client_ip
        factory=RequestFactory()
        request=factory.get('/',REMOTE_ADDR='203.0.113.7',HTTP_X_REAL_IP='198.51.100.8')
        with override_settings(SECURE_PROXY_SSL_HEADER=('HTTP_X_FORWARDED_PROTO','https')):
            self.assertEqual(client_ip(request),'203.0.113.7')
            request.META['REMOTE_ADDR']='127.0.0.1'
            request.trusted_proxy=True
            self.assertEqual(client_ip(request),'198.51.100.8')
        request.trusted_proxy=False
        with override_settings(SECURE_PROXY_SSL_HEADER=None):
            self.assertEqual(client_ip(request),'127.0.0.1')

    def test_configuration_roundtrip_preserves_special_characters(self):
        spec=importlib.util.spec_from_file_location('setup_local_test',Path(__file__).resolve().parents[3]/'scripts/setup_local.py')
        setup=importlib.util.module_from_spec(spec);spec.loader.exec_module(setup)
        from dotenv import dotenv_values
        from io import StringIO
        for secret in [" spaces # hashes ' quotes \\ ", '${UNDEFINED}-literal', 'double"quote']:
            actual=dotenv_values(stream=StringIO('DB_PASSWORD='+setup.env_quote(secret)),interpolate=False)
            self.assertEqual(actual['DB_PASSWORD'],secret)
        with self.assertRaises(ValueError):setup.env_quote('bad\nvalue')
