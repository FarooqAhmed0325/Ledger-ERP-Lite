"""Run both services, stop both on Ctrl+C, and report an unexpected child exit."""
import argparse
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
PYTHON=ROOT/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--dev',action='store_true');args=parser.parse_args()
    npm=shutil.which('npm.cmd' if os.name=='nt' else 'npm')
    if not PYTHON.exists() or not (ROOT/'.env').exists() or not npm:raise SystemExit('Run setup_local.cmd or python scripts/setup_local.py first.')
    if not args.dev and not (ROOT/'frontend/.next/BUILD_ID').exists():raise SystemExit('Frontend build missing. Run setup_local.cmd first, or use --dev.')
    for port in (8000,3000):
        with socket.socket() as sock:
            if sock.connect_ex(('127.0.0.1',port))==0:raise SystemExit(f'Port {port} is already in use. Stop that process before starting Ledger.')
    processes=[]
    try:
        processes.append(subprocess.Popen([str(PYTHON),'manage.py','runserver','127.0.0.1:8000','--noreload'],cwd=ROOT/'backend'))
        processes.append(subprocess.Popen([npm,'run','dev' if args.dev else 'start'],cwd=ROOT/'frontend',start_new_session=os.name!='nt'))
        print('\nLedger is starting at http://localhost:3000\nKeep this window open. Ctrl+C stops both services.\n',flush=True)
        while all(p.poll() is None for p in processes):time.sleep(.5)
        raise SystemExit('A service exited. Check the error output above.')
    except KeyboardInterrupt:print('\nStopping Ledger…')
    finally:
        for p in processes:
            if p.poll() is None:
                if os.name=='nt':subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True)
                elif p is processes[-1]:
                    import signal
                    os.killpg(p.pid,signal.SIGTERM)
                else:p.terminate()
        for p in processes:
            try:p.wait(timeout=10)
            except subprocess.TimeoutExpired:p.kill()
if __name__=='__main__':main()
