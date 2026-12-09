from paths import DATA
"""Persistent verified examples. Exact reuse is version- and source-bound."""
import hashlib,json,time,re
from pathlib import Path
from paths import BASE

def signature():
 h=hashlib.sha256()
 for name in ('material_operations.py','geometry_program.py','tool_worker.py','tool_planner.py','requirement_contract.py','intent_graph.py','intent_slots.py','parameter_literals.py','region_contracts.py','component_planner.py','model_result_audit.py'):
  if not (BASE/name).exists():continue
  h.update((BASE/name).read_bytes())
 return h.hexdigest()

def key(query,source):return hashlib.sha256(json.dumps([query.strip(),source],ensure_ascii=False).encode()).hexdigest()

def remember(project):
 project=Path(project)
 task=json.loads((project/'ai-task.json').read_text(encoding='utf8'))
 job=json.loads((project/'tool-job.json').read_text(encoding='utf8'))
 acceptance=json.loads((project/'acceptance.json').read_text(encoding='utf8'))
 if not acceptance['passed'] or not (project/'structure-state.json').exists():raise ValueError('未验收的任务不能写入成功经验库')
 folder=DATA/'verified-experiences';folder.mkdir(exist_ok=True)
 record=dict(query=task['query'],model=task.get('model'),source_sha256=job['source_sha256'],signature=signature(),project=str(project),saved_at=time.time(),plan=job['plan'],requirements=job['requirements'],scope='Executor and extracted requirements passed; manual-review items remain unverified')
 repair=project/'execution-repair.json'
 if repair.exists():record['repair']=json.loads(repair.read_text(encoding='utf8'))
 path=folder/(key(record['query'],record['source_sha256'])+'.json')
 temp=path.with_suffix('.tmp');temp.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8');temp.replace(path)
 return str(path)

def recall(query,source):
 path=DATA/'verified-experiences'/(key(query,source)+'.json')
 if not path.exists():return None
 r=json.loads(path.read_text(encoding='utf8'))
 if r['signature']!=signature():return None
 project=Path(r['project'])
 from structure_state import load
 load(project) # verify immutable snapshot; missing/changed evidence is not a trusted cache
 if not json.loads((project/'acceptance.json').read_text(encoding='utf8'))['passed']:return None
 return r

def suggestions(op,limit=2):
 results=[]
 for path in sorted((DATA/'verified-experiences').glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True):
  try:
   r=json.loads(path.read_text(encoding='utf8'))
   for attempt in r.get('repair',{}).get('attempts',[]):
    if attempt.get('status')=='passed' and attempt.get('after',{}).get('op')==op:
     results.append(dict(project=r['project'],error=attempt['error'],before=attempt['before'],after=attempt['after'],evidence=attempt.get('evidence',[])[:1],version_matches=r['signature']==signature()))
   if len(results)>=limit:break
  except (OSError,ValueError,KeyError):continue
 return results[:limit]

def related(query,limit=2):
 """Retrieve previous successful workflows as advice, NEVER exact replay authority.

 Numeric values and object names belong to the original request. The new graph
 must bind its own parameters and pass normal validation even for a close match.
 """
 def terms(text):
  text=text.lower()
  words=set(re.findall(r'[a-z_]{2,}',text))
  for segment in re.findall(r'[\u4e00-\u9fff]+',text):
   words.update(segment[i:i+2] for i in range(len(segment)-1))
  return words
 wanted=terms(query);ranked=[]
 if not wanted:return []
 for path in (DATA/'verified-experiences').glob('*.json'):
  try:
   r=json.loads(path.read_text(encoding='utf8'));found=terms(r['query'])
   score=len(wanted&found)/max(1,len(wanted|found))
   if score<.12:continue
   p=Path(r['project']);acceptance=json.loads((p/'acceptance.json').read_text(encoding='utf8'))
   if not acceptance.get('passed') or not (p/'structure-state.json').exists():continue
   ranked.append((score,r))
  except (OSError,ValueError,KeyError,TypeError):continue
 output=[];seen=set()
 for score,r in sorted(ranked,key=lambda pair:pair[0],reverse=True):
  fingerprint=json.dumps(r['plan'].get('operations',[]),sort_keys=True)
  if fingerprint in seen:continue
  seen.add(fingerprint)
  output.append(dict(query=r['query'][:1800],operations=r['plan'].get('operations',[]),project=r['project'],similarity=round(score,3),role='advisory_only',warning='历史流程仅作思路参考；当前需求的对象、数值、边界及工具能力必须重新绑定和验收，不能整套照搬。'))
  if len(output)>=limit:break
 return output
