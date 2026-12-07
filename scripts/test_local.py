"""Run deterministic backend tests; set DB_ENGINE=mysql to include row-lock races."""
from pathlib import Path
import os,subprocess,sys
root=Path(__file__).resolve().parents[1]
python=root/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
if not python.exists():raise SystemExit('Run setup first.')
subprocess.run([str(python),'-m','pip','install','-r','requirements-dev.txt'],cwd=root/'backend',check=True)
raise SystemExit(subprocess.call([str(python),'-m','pytest','-q'],cwd=root/'backend'))
