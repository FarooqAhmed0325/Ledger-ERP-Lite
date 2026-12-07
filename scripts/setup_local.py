"""Cross-platform local setup. Never overwrites an existing environment/database."""
import argparse
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')

def env_quote(value):
    if any(c in value for c in '\r\n\x00'): raise ValueError('Environment values must be one line.')
    return "'" + value.replace('\\', '\\\\').replace("'", "\\'") + "'"

def run(args, cwd=ROOT):
    subprocess.run([str(x) for x in args], cwd=cwd, check=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--demo', action='store_true', help='Create a demo workspace for the owner you create.')
    parser.add_argument('--skip-owner', action='store_true', help='Install and migrate only; provision an owner separately.')
    parser.add_argument('--skip-install', action='store_true', help='Use already installed locked dependencies.')
    args=parser.parse_args()
    if sys.version_info < (3,11): raise SystemExit('Install Python 3.11 or newer (3.12 recommended).')
    node=shutil.which('node'); npm=shutil.which('npm.cmd' if os.name=='nt' else 'npm')
    if not node or not npm: raise SystemExit('Install Node.js 22 or 24 LTS, reopen your terminal, then run setup again.')
    major=int(subprocess.check_output([node,'--version'],text=True).strip().lstrip('v').split('.')[0])
    if major<22: raise SystemExit('Node.js 22+ is required.')
    if not PYTHON.exists(): venv.EnvBuilder(with_pip=True).create(ROOT/'.venv')
    if not args.skip_install:
        run([PYTHON,'-m','pip','install','-r',ROOT/'backend/requirements.txt'])
        run([npm,'ci','--no-fund'], ROOT/'frontend')
    (ROOT/'database').mkdir(exist_ok=True)
    (ROOT/'storage/private_uploads').mkdir(parents=True,exist_ok=True)
    if not (ROOT/'.env').exists():
        from_key = subprocess.check_output([str(PYTHON),'-c','from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'],text=True).strip()
        values={'SECRET_KEY':secrets.token_urlsafe(64),'MFA_ENCRYPTION_KEY':from_key,'DEBUG':'true',
                'DB_ENGINE':'sqlite','ALLOWED_HOSTS':'127.0.0.1,localhost',
                'CSRF_TRUSTED_ORIGINS':'http://localhost:3000,http://127.0.0.1:3000',
                'BASE_URL':'http://localhost:3000','REQUIRE_PRIVILEGED_MFA':'false','TRUST_PROXY':'false'}
        (ROOT/'.env').write_text('\n'.join(k+'='+env_quote(v) for k,v in values.items())+'\n',encoding='utf-8')
        try:(ROOT/'.env').chmod(0o600)
        except OSError:pass
    if not (ROOT/'frontend/.env.local').exists():
        (ROOT/'frontend/.env.local').write_text('BACKEND_URL=http://127.0.0.1:8000\nTRUST_PROXY=false\n',encoding='utf-8')
    # Install the optional driver only when the selected existing configuration uses MySQL.
    selected=subprocess.check_output([str(PYTHON),'-c',f'from dotenv import dotenv_values; print(dotenv_values({str(ROOT/".env")!r},interpolate=False).get("DB_ENGINE","sqlite"))'],text=True).strip()
    if selected=='mysql' and not args.skip_install:run([PYTHON,'-m','pip','install','-r',ROOT/'backend/requirements-mysql.txt'])
    run([PYTHON,'manage.py','migrate','--noinput'], ROOT/'backend')
    run([PYTHON,'manage.py','check'], ROOT/'backend')
    if not args.skip_owner:
        email=input('Owner email (leave blank if already created): ').strip()
        if email:
            run([PYTHON,'manage.py','create_owner','--email',email], ROOT/'backend')
            if args.demo:run([PYTHON,'manage.py','seed_demo','--owner-email',email],ROOT/'backend')
    run([npm,'run','build'],ROOT/'frontend')
    print('\nSetup complete. Run start_local.cmd (Windows) or python scripts/start_local.py.\nOpen http://localhost:3000 and sign in with your owner account.')

if __name__=='__main__':
    try:main()
    except subprocess.CalledProcessError as exc:raise SystemExit(f'Setup stopped: command exited {exc.returncode}. Fix the error above and rerun; existing data is preserved.')
