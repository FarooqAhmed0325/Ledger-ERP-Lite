"""Regression coverage for the Next.js JSON boundary and security changes."""
import json
from unittest.mock import patch
from django.conf import settings
from django.test import TestCase, Client, RequestFactory, override_settings
from erp.models import User, MFAProfile, LoginBucket, Document
from erp.tests import test_posting
from erp.api import encode
from erp.middleware import TrustedProxyMiddleware
from erp.security import client_ip

class ApiTests(TestCase):
    setUp=test_posting.PostingTests.setUp
    def test_every_screen_has_a_json_contract(self):
        self.client.force_login(self.user)
        routes=['/','/sales/','/purchases/','/inventory/','/accounting/','/reports/',
          '/reports/trial/','/reports/ledger/','/approvals/','/audit/','/notifications/',
          '/settings/','/team/','/team/new/','/security/','/search/?q=demo','/help/',
          '/accounting/reconcile/','/imports/products/']
        routes += ['/masters/'+key+'/' for key in ['customers','suppliers','products','warehouses','branches','accounts','taxes','periods']]
        routes += ['/masters/'+key+'/new/' for key in ['customers','suppliers','products','warehouses','branches','accounts','taxes','periods']]
        from erp.models import DOC_KINDS
        routes += ['/documents/new/'+key+'/' for key,_ in DOC_KINDS] + ['/documents/new/quick_sale/','/documents/new/opening_stock/']
        for route in routes:
            with self.subTest(route=route):
                response=self.client.get(route)
                self.assertEqual(response.status_code,200)
                self.assertTrue(response['Content-Type'].startswith('application/json'))
                payload=response.json();self.assertEqual(payload['api_version'],1)
                self.assertTrue(payload['csrf_token']);self.assertIn('data',payload)
                self.assertEqual(response['Cache-Control'],'private, no-store')
    def test_no_credentials_or_storage_paths_are_serialized(self):
        self.user.set_password('Never-expose-this-secret-123');self.user.save()
        MFAProfile.objects.create(user=self.user,encrypted_secret='PRIVATE-CIPHER-TEXT',recovery_hashes=['PRIVATE-RECOVERY-HASH'])
        public=encode(self.user)
        self.assertNotIn('password',public)
        self.assertEqual(set(encode(MFAProfile.objects.get(user=self.user))),{'id','label','confirmed'})
        self.client.force_login(self.user)
        text=self.client.get('/team/').content.decode()
        for forbidden in ('PRIVATE-CIPHER-TEXT','PRIVATE-RECOVERY-HASH',self.user.password,'encrypted_secret','storage_name'):
            self.assertNotIn(forbidden,text)
    def test_password_fields_never_echo_submitted_values(self):
        self.client.force_login(self.user)
        response=self.client.post('/team/new/',{'email':'bad','password':'top-secret','current_password':'current-secret'})
        self.assertEqual(response.status_code,422)
        text=response.content.decode();self.assertNotIn('top-secret',text);self.assertNotIn('current-secret',text)
    def test_csrf_valid_same_origin_and_untrusted_origin(self):
        c=Client(enforce_csrf_checks=True);c.force_login(self.user)
        token=c.get('/').json()['csrf_token']
        with override_settings(CSRF_TRUSTED_ORIGINS=['http://localhost:3000']):
            rejected=c.post('/switch-company/',{'company':self.c.pk},HTTP_X_CSRFTOKEN=token,HTTP_ORIGIN='https://evil.example')
            self.assertEqual(rejected.status_code,403)
            accepted=c.post('/switch-company/',{'company':self.c.pk},HTTP_X_CSRFTOKEN=token,HTTP_ORIGIN='http://localhost:3000')
            self.assertEqual(accepted.status_code,302)
    def test_errors_are_json_and_do_not_reveal_tracebacks(self):
        self.client.force_login(self.user)
        for path in ['/missing-route/','/documents/99999999/']:
            response=self.client.get(path);self.assertEqual(response.status_code,404)
            self.assertIn('error',response.json());self.assertNotIn('Traceback',response.content.decode())
        self.assertEqual(self.client.delete('/').status_code,405)
    def test_sensitive_operations_are_rate_limited(self):
        self.client.force_login(self.user)
        for _ in range(8):
            self.client.post('/security/',{'action':'password','current_password':'wrong'})
        response=self.client.post('/security/',{'action':'password','current_password':'wrong'})
        self.assertEqual(response.status_code,429);self.assertEqual(response['Retry-After'],'900')
    def test_mfa_gate_and_password_gate_apply_to_json_routes(self):
        self.client.force_login(self.user)
        self.user.must_change_password=True;self.user.save()
        self.assertEqual(self.client.get('/reports/')['Location'],'/security/')
        self.assertEqual(self.client.get('/security/').status_code,200)
        self.user.must_change_password=False;self.user.save()
        with override_settings(REQUIRE_PRIVILEGED_MFA=True):self.assertEqual(self.client.get('/sales/')['Location'],'/security/')
    def test_forged_proxy_headers_are_removed(self):
        request=RequestFactory().get('/',HTTP_X_FORWARDED_PROTO='https',HTTP_X_REAL_IP='198.51.100.2',HTTP_X_LEDGER_PROXY_TOKEN='forged')
        with override_settings(INTERNAL_PROXY_TOKEN='a'*40):
            TrustedProxyMiddleware(lambda r: None)(request)
        self.assertNotIn('HTTP_X_FORWARDED_PROTO',request.META)
        self.assertFalse(request.trusted_proxy)
    def test_signed_internal_proxy_handles_non_loopback_containers(self):
        request=RequestFactory().get('/',REMOTE_ADDR='172.20.0.3',HTTP_X_REAL_IP='198.51.100.2',HTTP_X_LEDGER_PROXY_TOKEN='a'*40)
        with override_settings(INTERNAL_PROXY_TOKEN='a'*40):TrustedProxyMiddleware(lambda r: None)(request)
        self.assertEqual(client_ip(request),'198.51.100.2')

    def test_report_pdf_and_csv_exports_have_real_download_bytes(self):
        self.client.force_login(self.user)
        pdf=self.client.get('/reports/trial/?export=pdf')
        self.assertEqual(pdf.status_code,200)
        self.assertTrue(b''.join(pdf.streaming_content).startswith(b'%PDF-'))
        csv=self.client.get('/reports/trial/?export=csv')
        self.assertEqual(csv.status_code,200)
        self.assertIn(b'Debit',csv.content)
