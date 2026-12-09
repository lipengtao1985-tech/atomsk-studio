import json,sys
from pathlib import Path
report=json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))
lines=['# Generated from a successful installation; Windows x64 Python 3.11 wheel artifacts.']
for item in sorted(report['install'],key=lambda x:x['metadata']['name'].lower()):
 meta=item['metadata'];sha=item['download_info']['archive_info']['hashes']['sha256']
 lines.append(meta['name']+'=='+meta['version']+' --hash=sha256:'+sha)
Path(sys.argv[2]).write_text('\n'.join(lines)+'\n',encoding='utf8')
