from datetime import timedelta
from decimal import Decimal as D
from django.test import TestCase,Client,override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import PermissionDenied,ValidationError
from django.urls import reverse
from django.utils import timezone
from django_otp.oath import TOTP
from erp.models import *
from erp.permissions import documents,allowed_notifications
from erp.security import start_mfa,verify_mfa,recovery_codes,cipher,check_throttle
from erp.services.core import *
from erp.tests.test_posting import PostingTests

class SecurityTests(TestCase):
    setUp=PostingTests.setUp
    post=PostingTests.post
    child=PostingTests.child
    purchase=PostingTests.purchase
    def sign_in(self,role='owner',permissions=None):
        u=User.objects.create_user(username=role+'@example.test',email=role+'@example.test') if role!='owner' else self.user
        m=Membership.objects.get(company=self.c,user=u) if role=='owner' else Membership.objects.create(company=self.c,user=u,role=role,permissions=permissions or [])
        self.client.force_login(u)
        return u,m
    def test_cross_company_urls_exports_and_selectors(self):
        grn,bill=self.purchase();other=provision_company('Other tenant','other-tenant',self.user)
        self.sign_in();session=self.client.session;session['company_id']=other.pk;session.save()
        for url in [f'/documents/{bill.pk}/',f'/documents/{bill.pk}/print/?format=pdf',f'/statements/{self.supplier.pk}/',f'/documents/new/bill/?source={grn.pk}']:
            self.assertEqual(self.client.get(url).status_code,404,url)
        response=self.client.get('/reports/purchases/?export=csv')
        self.assertNotContains(response,bill.number)
        self.assertNotContains(self.client.get('/search/?q='+bill.number),bill.number+'<')
    def test_csrf_is_required_and_logout_is_post_only(self):
        c=Client(enforce_csrf_checks=True);c.force_login(self.user)
        self.assertEqual(c.post('/switch-company/',{'company':self.c.pk}).status_code,403)
        self.assertEqual(c.get('/logout/').status_code,405)
    def test_auditor_cannot_change_business_data(self):
        self.purchase();self.sign_in('auditor')
        for url in ['/documents/new/invoice/','/masters/products/new/','/settings/','/team/','/imports/products/']:
            self.assertEqual(self.client.get(url).status_code,403,url)
    def test_disabled_membership_and_suspended_company(self):
        _,m=self.sign_in();m.active=False;m.save()
        self.assertEqual(self.client.get('/').status_code,403)
        m.active=True;m.save();self.c.active=False;self.c.save()
        self.assertEqual(self.client.get('/').status_code,403)
    def test_location_scope_hides_transfer_destination_and_alert(self):
        grn,_=self.purchase();branch=Branch.objects.create(company=self.c,name='Remote')
        remote=Warehouse.objects.create(company=self.c,branch=branch,name='Remote')
        transfer=self.post('transfer',{'warehouse':self.wh,'destination':remote},[{'product':self.product,'quantity':2,'unit_price':0}])
        _,m=self.sign_in('warehouse');m.warehouses.add(self.wh)
        self.assertFalse(documents(m).filter(pk=transfer.pk).exists())
        balance=StockBalance.objects.get(warehouse=remote,product=self.product)
        Notification.objects.create(company=self.c,key=f'stock:{balance.pk}',title='Remote secret',permission='inventory.view')
        self.assertEqual(allowed_notifications(m),[])
        self.assertEqual(self.client.get(f'/documents/{transfer.pk}/').status_code,404)
        self.assertEqual(self.client.get('/reports/trial/').status_code,403)
    def test_last_owner_cannot_be_disabled(self):
        _,m=self.sign_in()
        response=self.client.post(f'/team/{m.pk}/',{'email':self.user.email,'role':'auditor','active':'on','current_password':'Test-account-only-934!'})
        m.refresh_from_db();self.assertEqual(m.role,'owner');self.assertContains(response,'at least one active owner',status_code=422)
    def test_role_manager_cannot_grant_unowned_permissions(self):
        u,m=self.sign_in('manager',['team']);u.set_password('Role-manager-only-934!');u.save()
        self.client.force_login(u)
        response=self.client.post('/team/new/',{'email':'new@example.test','role':'owner','active':'on','password':'New-member-test-239!','current_password':'Role-manager-only-934!'})
        self.assertEqual(response.status_code,403);self.assertFalse(User.objects.filter(email='new@example.test').exists())
    def test_private_attachment_type_and_authorization(self):
        grn,bill=self.purchase();self.sign_in()
        invalid=SimpleUploadedFile('active.svg',b'<svg onload="alert(1)"></svg>',content_type='image/svg+xml')
        self.client.post(f'/documents/{bill.pk}/attach/',{'file':invalid})
        self.assertEqual(Attachment.objects.count(),0)
        other=provision_company('Other','other',self.user)
        a=Attachment.objects.create(company=other,document=create_document(other,self.user,'journal',{},[]),filename='secret.pdf',storage_name='not-on-disk',uploaded_by=self.user,content_type='application/pdf')
        self.assertEqual(self.client.get(f'/attachments/{a.pk}/').status_code,404)
    def test_mfa_replay_and_single_use_recovery(self):
        start_mfa(self.user);profile=MFAProfile.objects.get(user=self.user)
        token=str(TOTP(cipher().decrypt(profile.encrypted_secret.encode())).token()).zfill(6)
        self.assertTrue(verify_mfa(self.user,token,confirm=True));self.assertFalse(verify_mfa(self.user,token))
        codes=recovery_codes(self.user);self.assertTrue(verify_mfa(self.user,codes[0]));self.assertFalse(verify_mfa(self.user,codes[0]))
    def test_rate_limit_blocks_repeated_failures(self):
        for _ in range(8):check_throttle('test','user@example.test','127.0.0.1',failed=True)
        self.assertFalse(check_throttle('test','user@example.test','127.0.0.1'))
    def test_import_preview_commits_once_and_is_scoped(self):
        self.sign_in()
        content=b'sku,name,category,unit,barcode,sale_price,reorder_level\nCSV-1,CSV item,General,unit,,12,5\n'
        response=self.client.post('/imports/products/',{'file':SimpleUploadedFile('items.csv',content,content_type='text/csv'),'action':'preview'})
        self.assertEqual(response.status_code,200);self.assertFalse(Product.objects.filter(sku='CSV-1').exists())
        token=self.client.session[f'import:{self.c.pk}:products']['token']
        self.assertEqual(self.client.post('/imports/products/',{'action':'commit','token':token}).status_code,302)
        self.client.post('/imports/products/',{'action':'commit','token':token})
        self.assertEqual(Product.objects.filter(company=self.c,sku='CSV-1').count(),1)
    def test_login_redirect_does_not_allow_external_target(self):
        response=self.client.post('/login/?next=https://evil.example',{'email':self.user.email,'password':'Test-account-only-934!'})
        self.assertEqual(response.status_code,302);self.assertEqual(response['Location'],'/')
    def test_platform_access_is_explicit_audited_and_expires(self):
        platform=User.objects.create_superuser(username='platform@example.test',email='platform@example.test',password='Platform-test-only-834!')
        self.client.force_login(platform)
        self.assertEqual(self.client.get('/').status_code,403)
        self.assertEqual(self.client.post('/platform/',{'company':self.c.pk,'action':'support_read','reason':'Customer ticket 123','current_password':'Platform-test-only-834!'}).status_code,302)
        member=Membership.objects.get(company=self.c,user=platform)
        self.assertEqual(member.role,'auditor');self.assertTrue(Audit.objects.filter(action='platform.support_started').exists())
        member.expires_at=timezone.now()-timedelta(seconds=1);member.save()
        self.assertEqual(self.client.get('/').status_code,403)
