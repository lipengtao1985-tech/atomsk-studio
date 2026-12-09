from paths import DATA
"""Versioned complete offline manual corpus; bounded, source-linked retrieval."""
import hashlib,json,re
from paths import BASE,DOC
from catalog import load

def build():
    from bs4 import BeautifulSoup
    pages={}
    for p in sorted(DOC.glob('*.html')):
        raw=p.read_bytes(); soup=BeautifulSoup(raw,'html.parser')
        for el in soup(['script','style']):el.decompose()
        pages[p.name]={'file':p.name,'url':'https://atomsk.univ-lille.fr/doc/en/'+p.name,
            'sha256':hashlib.sha256(raw).hexdigest(),'text':soup.get_text(' ',strip=True)}
    catalog=load();missing=sorted({e['doc'] for e in catalog['entries']}-pages.keys())
    if missing:raise ValueError('Missing manuals: '+str(missing))
    data={'version':catalog['version'],'pages':pages,'entries':catalog['entries'],
          'coverage':{'pages':len(pages),'entries':len(catalog['entries']),
          'syntax_variants':sum(len(e['syntax']) for e in catalog['entries']),
          'missing':missing,'semantic_validation':'Template routes only; other commands require review'}}
    (DATA/'command-knowledge.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    return data

def retrieve(files,budget=10000):
    path=DATA/'command-knowledge.json'
    data=json.loads(path.read_text(encoding='utf-8')) if path.exists() else build()
    result=[];files=list(dict.fromkeys(files));size=max(300,budget//max(1,len(files)))
    for name in files:
        p=data['pages'].get(name)
        if p is None:raise ValueError('Unknown manual '+name)
        result.append({k:p[k] for k in ['file','url','sha256']}|{'excerpt':p['text'][:size],'truncated':len(p['text'])>size})
    return result

if __name__=='__main__':print(json.dumps(build()['coverage'],ensure_ascii=False))
