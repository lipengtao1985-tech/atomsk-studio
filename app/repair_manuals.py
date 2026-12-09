from paths import DATA
"""Retrieve source-linked local/official manuals; documentation is data, never code."""
import hashlib,json,re,time
from urllib.parse import urlparse
from paths import BASE,DOC
HOSTS={'atomsk.univ-lille.fr','docs.lammps.org','docs.ase-lib.org','pymatgen.org','www.ctcms.nist.gov'}

def urls(op):
 if op=='atomsk_bulk':return ['https://atomsk.univ-lille.fr/doc/en/mode_create.html','https://atomsk.univ-lille.fr/doc/en/option_duplicate.html']
 if op in ('wave','relax'):return ['https://docs.lammps.org/Errors_details.html','https://docs.lammps.org/'+('displace_atoms' if op=='wave' else 'minimize')+'.html']
 if op.startswith('pmg_'):return ['https://pymatgen.org/pymatgen.analysis.interfaces.html','https://pymatgen.org/pymatgen.core.html']
 if op.startswith('am_'):return ['https://www.ctcms.nist.gov/potentials/atomman/tutorial/4._Defect_creation_and_analysis.html']
 return ['https://docs.ase-lib.org/ase/atoms.html','https://docs.ase-lib.org/ase/build/build.html']

def retrieve(op,error,params,project,attempt=1):
 import requests
 from bs4 import BeautifulSoup
 folder=DATA/'repair-manual-cache';folder.mkdir(exist_ok=True)
 evidence=[];failures=[]
 for url in urls(op):
  key=hashlib.sha256(url.encode()).hexdigest();cached=folder/(key+'.json');record=None
  local=DOC/url.rsplit('/',1)[-1] if 'atomsk.univ-lille.fr' in url else None
  try:
   if local and local.exists():
    content=local.read_text(encoding='utf8',errors='replace');record={'url':url,'local_path':str(local),'retrieved_at':time.time(),'html':content,'origin':'installed_manual'}
   elif cached.exists() and time.time()-cached.stat().st_mtime<604800:record=json.loads(cached.read_text(encoding='utf8'))
   else:
    if urlparse(url).hostname not in HOSTS:raise ValueError('非官方文档域名')
    response=requests.get(url,timeout=(5,15),allow_redirects=False)
    response.raise_for_status()
    if response.is_redirect:raise ValueError('文档地址重定向，需要更新官方目录')
    if len(response.content)>4000000:raise ValueError('文档页面超过读取上限')
    record={'url':url,'retrieved_at':time.time(),'html':response.text,'origin':'official_website'}
    cached.write_text(json.dumps(record),encoding='utf8')
   soup=BeautifulSoup(record['html'],'html.parser')
   for node in soup(['script','style','nav','footer']):node.decompose()
   main=soup.select_one('article') or soup.select_one('[role=main]') or soup
   text=main.get_text(' ',strip=True)
   tokens=set(re.findall(r'[a-zA-Z_]{3,}',op+' '+str(params)+' '+str(error)))|{'positions','center','parameters'}
   chunks=[text[i:i+1800] for i in range(0,len(text),1600)]
   ranked=sorted(enumerate(chunks),key=lambda pair:sum(pair[1].lower().count(w.lower()) for w in tokens),reverse=True)[:2]
   evidence.append(dict(id='manual_'+str(len(evidence)+1),url=url,origin=record['origin'],retrieved_at=record['retrieved_at'],sha256=hashlib.sha256(text.encode()).hexdigest(),excerpts=[{'offset':i*1600,'text':part} for i,part in ranked]))
  except Exception as e:failures.append({'url':url,'error':str(e)[:400]})
 result=dict(operation=op,sources=evidence,fetch_failures=failures,scope='Selected relevant official pages; not exhaustive manual coverage')
 (project/f'repair-manuals-{attempt}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 return result
