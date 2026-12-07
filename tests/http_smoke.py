"""Isolated live Next.js/Django smoke test. Requires a frontend build and dev dependencies.
Never uses the configured application database or passwords. Stop other local instances first.
"""
import json,re,sys,os,time,subprocess,urllib.request,tempfile,secrets,socket,shutil
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parents[1]
TEMP=tempfile.TemporaryDirectory(prefix='ledger-http-qa-')
OUT=Path(TEMP.name)
PYTHON=ROOT/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
NPM=shutil.which('npm.cmd' if os.name=='nt' else 'npm')
for port in (3000,8000):
 with socket.socket() as sock:
  if sock.connect_ex(('127.0.0.1',port))==0:raise SystemExit(f'Port {port} is in use. Stop local services before this isolated test.')
ENV=os.environ.copy()
ENV.update(DB_ENGINE='sqlite',SQLITE_PATH=str(OUT/'test.sqlite3'),PRIVATE_MEDIA_ROOT=str(OUT/'uploads'),DEBUG='true',SECRET_KEY=secrets.token_urlsafe(64),MFA_ENCRYPTION_KEY='',REQUIRE_PRIVILEGED_MFA='false',DJANGO_SETTINGS_MODULE='config.settings.development',ALLOWED_HOSTS='localhost,127.0.0.1',CSRF_TRUSTED_ORIGINS='http://localhost:3000,http://127.0.0.1:3000',BASE_URL='http://localhost:3000',BACKEND_URL='http://127.0.0.1:8000',TRUST_PROXY='false',INTERNAL_PROXY_TOKEN='',LEDGER_QA_PASSWORD=secrets.token_urlsafe(24))
credentials={'email':'qa-owner@example.test','password':ENV['LEDGER_QA_PASSWORD']}
subprocess.run([str(PYTHON),'manage.py','migrate','--noinput'],cwd=ROOT/'backend',env=ENV,check=True,stdout=subprocess.DEVNULL)
bootstrap="""import os,django;django.setup()
from erp.models import User
from django.core.management import call_command
u=User.objects.create_user(username='qa-owner@example.test',email='qa-owner@example.test',password=os.environ['LEDGER_QA_PASSWORD'],first_name='QA Owner')
call_command('seed_demo',owner_email=u.email,role_accounts=False,allow_production_demo=False)
"""
subprocess.run([str(PYTHON),'-c',bootstrap],cwd=ROOT/'backend',env=ENV,check=True)

processes=[];files=[];results=[];payloads={}
def ok(name,condition):
 if not condition:raise AssertionError(name)
 results.append(name);print('PASS',name,flush=True)
try:
 for command,cwd,log in [([str(PYTHON),'manage.py','runserver','127.0.0.1:8000','--noreload'],ROOT/'backend','http-backend.log'),([NPM,'run','start'],ROOT/'frontend','http-frontend.log')]:
  f=open(OUT/log,'w');files.append(f);processes.append(subprocess.Popen(command,cwd=cwd,env=ENV,stdout=f,stderr=subprocess.STDOUT))
 for url in ['http://127.0.0.1:8000/health/','http://localhost:3000/login/']:
  for _ in range(150):
   try:
    urllib.request.urlopen(url,timeout=3);break
   except Exception:time.sleep(.2)
  else:raise RuntimeError('Service not ready '+url)
 base='http://localhost:3000';client=requests.Session();client.trust_env=False
 response=client.get(base+'/login/');ok('Next.js page returns 200',response.status_code==200)
 ok('CSP nonce is present',"'nonce-" in response.headers.get('Content-Security-Policy',''))
 nonce=re.search(r"'nonce-([^']+)'",response.headers['Content-Security-Policy']).group(1)
 ok('Next.js script nonce matches CSP',f'nonce="{nonce}"' in response.text)
 for src in re.findall(r'<script[^>]+src="([^"]+)"',response.text):
  r=client.get(base+src);ok('Browser JS asset '+src.split('/')[-1],r.status_code==200)
 login=client.get(base+'/api/login/').json();ok('JSON login form and CSRF token',login['view']=='login' and bool(login['csrf_token']))
 token=login['csrf_token']
 r=client.post(base+'/api/login/',data=credentials,headers={'X-CSRFToken':token,'Origin':base})
 ok('Same-origin sign in through Next.js',r.status_code==200 and r.json().get('redirect')=='/')
 dashboard=client.get(base+'/api/').json();token=dashboard['csrf_token'];ok('Authenticated dashboard',dashboard['view']=='dashboard')
 ok('Session cookie is HTTP-only',any('HttpOnly' in h for h in r.raw.headers.getlist('Set-Cookie')))
 paths=['/','/sales/','/purchases/','/inventory/','/masters/products/','/masters/customers/','/masters/suppliers/','/masters/branches/','/masters/warehouses/','/masters/accounts/','/masters/taxes/','/masters/periods/','/accounting/','/reports/','/reports/trial/','/reports/pl/','/reports/balance/','/reports/ledger/','/reports/sales/','/reports/purchases/','/reports/receivables/','/reports/payables/','/reports/stock/','/reports/movements/','/reports/expenses/','/reports/tax/','/approvals/','/team/','/team/new/','/audit/','/settings/','/security/','/notifications/','/help/','/search/?q=PT-','/documents/new/quote/','/documents/new/quick_sale/','/documents/new/journal/','/documents/new/opening_stock/','/accounting/reconcile/','/imports/products/']
 for path in paths:
  r=client.get(base+'/api'+path);ok('Live route '+path,r.status_code==200 and 'view' in r.json());payloads[path]=r.json()
 r=client.post(base+'/api/switch-company/',data={'company':dashboard['session']['company']['id']},headers={'Origin':base})
 ok('Missing CSRF rejected',r.status_code==403)
 r=client.post(base+'/api/switch-company/',data={'company':dashboard['session']['company']['id']},headers={'Origin':'https://untrusted.example','X-CSRFToken':token})
 ok('Untrusted origin rejected',r.status_code==403)
 r=client.get(base+'/api/reports/trial/?export=pdf');ok('PDF export',r.status_code==200 and r.content.startswith(b'%PDF-'))
 r=client.get(base+'/api/reports/trial/?export=csv');ok('CSV export',r.status_code==200 and 'Debit' in r.text)
 # Real forms through the public Next.js proxy, using the same field names as React.
 def default_fields(schema):
  result={}
  for f in schema['fields']:
   value=f['value']
   if f['type']=='checkbox':
    if value:result[f['name']]='on'
   elif f['type']!='multiselect':result[f['name']]='' if value is None else str(value)
  return result
 def post(path,data,files=None):return client.post(base+'/api'+path,data=data,files=files,headers={'X-CSRFToken':token,'Origin':base})
 editor=payloads['/documents/new/quote/']['data'];form=default_fields(editor['form']);choices={f['key']:f['choices'] for f in editor['form']['fields']}
 form['party']=next(o['value'] for o in choices['party'] if o['value']);form['reference']='NEXTJS-HTTP-QA';form.update(request_key=editor['request_key'],intent='draft')
 form.update(default_fields(editor['formset']['forms'][0]));lchoices={f['key']:f['choices'] for f in editor['formset']['forms'][0]['fields']}
 form.update({'lines-0-product':next(o['value'] for o in lchoices['product'] if o['value']),'lines-0-quantity':'2','lines-0-unit_price':'150','lines-0-discount':'0','lines-TOTAL_FORMS':'1','lines-INITIAL_FORMS':str(editor['formset']['initial'])})
 r=post('/documents/new/quote/',form);ok('Create quotation draft through Next.js',r.status_code==200 and r.json().get('redirect','').startswith('/documents/'))
 docpath=r.json()['redirect'];detail=client.get(base+'/api'+docpath).json();payloads[docpath]=detail;ok('Quotation calculation is correct',detail['data']['doc']['total']=='300.00')
 r=post(docpath+'action/',{'action':'post','request_key':detail['data']['request_key']});ok('Post quotation',r.status_code==200 and r.json().get('redirect')==docpath)
 detail=client.get(base+'/api'+docpath).json();ok('Posted status persists',detail['data']['doc']['status']=='posted')
 r=post(docpath+'attach/',{}, {'file':('bad.html',b'<script>alert(1)</script>','text/html')});client.get(base+'/api'+docpath);ok('Unsafe HTML upload rejected',not client.get(base+'/api'+docpath).json()['data']['attachments'])
 pdf=client.get(base+'/api'+docpath+'print/?format=pdf').content
 r=post(docpath+'attach/',{}, {'file':('quotation.pdf',pdf,'application/pdf')});detail=client.get(base+'/api'+docpath).json();ok('Private PDF attachment uploaded',len(detail['data']['attachments'])==1)
 attachment=detail['data']['attachments'][0];r=client.get(base+f"/api/attachments/{attachment['id']}/");ok('Authorized attachment download',r.content.startswith(b'%PDF-') and 'attachment;' in r.headers.get('Content-Disposition',''))
 payloads[docpath]=detail;payloads[docpath+'print/']=client.get(base+'/api'+docpath+'print/').json()
 other=next(w for w in dashboard['session']['workspaces'] if w['company']['id']!=dashboard['session']['company']['id'])
 post('/switch-company/',{'company':other['company']['id']});r=client.get(base+'/api'+docpath);ok('Cross-company document inaccessible through Next.js',r.status_code==404)
 post('/switch-company/',{'company':dashboard['session']['company']['id']});r=post('/logout/',{});ok('Logout',r.status_code==200 and r.json()['redirect']=='/login/')
 r=client.get(base+'/api'+docpath);ok('Logged-out records require authentication',r.json().get('redirect','').startswith('/login/'))
 # Verify alternative supported local origin with independent browser-cookie jar.
 other_client=requests.Session();other_client.trust_env=False;b2='http://127.0.0.1:3000';token2=other_client.get(b2+'/api/login/').json()['csrf_token'];r=other_client.post(b2+'/api/login/',data=credentials,headers={'Origin':b2,'X-CSRFToken':token2});ok('127.0.0.1 origin also signs in',r.json().get('redirect')=='/')
 # Test payloads and generated credentials remain in memory/temporary storage only.
 print(f'ALL {len(results)} HTTP CHECKS PASSED')
finally:
 for p in processes:
  if p.poll() is None:
   if os.name=='nt':subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True)
   else:p.terminate()
 for p in processes:
  try:p.wait(timeout=10)
  except subprocess.TimeoutExpired:p.kill()
 for f in files:f.close()
 TEMP.cleanup()
