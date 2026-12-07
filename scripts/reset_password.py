"""Interactive password reset for the administrator of this installation."""
import os
from pathlib import Path
import subprocess
root=Path(__file__).resolve().parents[1]
python=root/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
email=input('Account email: ').strip().lower()
if not email or any(c in email for c in '\r\n\x00'):raise SystemExit('A valid account email is required.')
raise SystemExit(subprocess.call([str(python),'manage.py','changepassword',email],cwd=root/'backend'))
