"""Portable source launcher; Python and packages live in the adjacent venv."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent

if __name__ == '__main__':
    env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8', PYTHONNOUSERSITE='1')
    env.pop('PYTHONPATH', None)
    # Screenshot and automated validation must never block on setup questions.
    if not any(x in sys.argv for x in ('--screenshot', '--full-screenshot')):
        sys.path.insert(0, str(ROOT/'app'))
        from paths import ENGINE, DATA
        marker = DATA/'initial-setup-seen'
        if not ENGINE.is_file() and not marker.exists():
            code = subprocess.call([sys.executable, str(ROOT/'configure.py')], env=env)
            if code:
                sys.exit(code)
            marker.write_text('Run Configure-Atomsk.cmd to change the engine.\n', encoding='utf8')
    sys.exit(subprocess.call([sys.executable, str(ROOT/'app/app.py'), *sys.argv[1:]],
                             cwd=ROOT, env=env))
