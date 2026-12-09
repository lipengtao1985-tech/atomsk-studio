"""Advisory retrieval only; these cards never bypass validation or execute as plans."""
import json,re
from paths import BASE

def retrieve(query,op=None,limit=3,focus=None):
 from material_operations import ENGINES
 engine=ENGINES.get(op,'LAMMPS' if op in ('wave','relax') else 'ASE' if op else '')
 aliases={'纳米球':'球体 sphere','球壳':'球体 sphere','实心球':'球体 sphere','共格':'相干 coherent','波纹':'displace_atoms','刃型':'边缘 dislocation','碳纳米管':'nanotube','空位':'vacancy'}
 query=query+' '+ ' '.join(v for k,v in aliases.items() if k in query)
 tokens=set(re.findall(r'[a-zA-Z_]{2,}',query.lower()))
 chinese=''.join(re.findall(r'[\u4e00-\u9fff]+',query));tokens.update(chinese[i:i+2] for i in range(len(chinese)-1))
 root=BASE/'learned-examples';manifest=root/'manifest.json'
 if not manifest.exists():return []
 try:index=json.loads(manifest.read_text(encoding='utf8'))
 except (OSError,ValueError):return []
 ranked=[]
 preferred=[]
 for pattern,paths in [(r'球|spher|shell',['tutorial_Si_sphere','/ase/build/build.html']),(r'多晶|polycrystal',['tutorial_polycrystal']),(r'位错|dislocation',['tutorial_Al_edge','4._Defect']),(r'界面|interface',['pymatgen.analysis.interfaces','/ase/build/surface.html']),(r'薄板|表面|slab|surface',['/ase/build/surface.html','pymatgen.core']),(r'纳米管|碳管|nanotube',['/ase/build/build.html'])]:
  if focus and re.search(pattern,focus,re.I):preferred=paths;break
 for group in index.get('groups',[]):
  if group['status'] not in ('learned','cached'):continue
  try:cards=json.loads((root/group['file']).read_text(encoding='utf8'))['cards']
  except (OSError,ValueError,KeyError):continue
  for card in cards:
   if card.get('semantic_review')!='source_reviewed':continue
   text=json.dumps(card['lesson'],ensure_ascii=False).lower()
   score=sum(3 if word.isascii() else 1 for word in tokens if word in text)+(3 if engine and card['engine'].lower() in engine.lower() else 0)
   if preferred:
    matches=[i for i,path in enumerate(preferred) if path in card['source']['url']]
    if not matches:continue
    score+=100-20*min(matches)
   if score:ranked.append((score,card))
 return [dict(id=c['id'],engine=c['engine'],lesson=c['lesson'],source=c['source'],status=c['status'],warning='官方资料学习笔记，未经本机执行验证，不能直接作为可执行计划') for _,c in sorted(ranked,key=lambda x:x[0],reverse=True)[:limit]]
