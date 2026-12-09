import importlib.metadata as m
import json, shutil
from pathlib import Path
root=Path(__file__).resolve().parent
out=root/'licenses'/'python-packages';out.mkdir(parents=True,exist_ok=True)
records=[]
for d in m.distributions():
 name=d.metadata['Name']; files=[]
 for f in d.files or []:
  if any(x in str(f).lower() for x in ('license','copying','notice')) and ('.dist-info/' in str(f) or '.egg-info/' in str(f)):
   src=Path(d.locate_file(f))
   if src.is_file():
    dest=out/name/str(f);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dest);files.append(str(dest.relative_to(root)))
 records.append({'name':name,'version':d.version,'license':d.metadata.get('License-Expression') or d.metadata.get('License'),'license_files':files})
(root/'dependency-licenses.json').write_text(json.dumps(records,indent=2),encoding='utf8')
print('Inventoried',len(records),'installed distributions')
