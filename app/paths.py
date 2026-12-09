from pathlib import Path
import os, shutil, json
BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
DATA = Path(os.environ.get('ATOMSK_STUDIO_DATA', str(Path(os.environ.get('LOCALAPPDATA', Path.home()/'.local/share'))/'AtomskStudioPreview'))).expanduser().resolve()
DATA.mkdir(parents=True, exist_ok=True)
PROJECTS = DATA/'projects'
PROJECTS.mkdir(exist_ok=True)
try:
    SETTINGS = json.loads((DATA/'settings.json').read_text(encoding='utf8'))
    if not isinstance(SETTINGS, dict): SETTINGS = {}
except (OSError, ValueError):
    SETTINGS = {}
ENGINE = Path(os.environ.get('ATOMSK_ENGINE') or SETTINGS.get('atomsk_engine') or shutil.which('atomsk') or str(ROOT/'engine/atomsk.exe'))
DOC = Path(os.environ.get('ATOMSK_DOCS', str(ROOT/'docs/en')))
