"""Literal region predicates cannot share an action with a different predicate."""
import re,copy
def predicate(text):
 text=re.sub(r'^\s*(?:\d+[.、)]|[-•])\s*','',text)
 m=re.match(r'(保留|删除)半径(?:为|不超过)?\s*(\d+(?:\.\d+)?)\s*(Å|埃|nm)?',text)
 if not m:return None
 return {'keep':'inside' if m[1]=='保留' else 'outside','radius':float(m[2])*(10 if m[3]=='nm' else 1)}

def complete(graph,clauses):
 graph=copy.deepcopy(graph);actions=[];mapping={};repairs=[]
 for old,a in enumerate(graph['actions']):
  mapping[old]=len(actions)
  if a['op']!='crop_region':actions.append(a);continue
  predicates=[(i,predicate(clauses[i])) for i in a['source_indices'] if predicate(clauses[i])]
  distinct=[]
  for i,p in predicates:
   if p not in [v for _,v in distinct]:distinct.append((i,p))
  if len(distinct)>1:
   contexts=[i for i in a['source_indices'] if not predicate(clauses[i])]
   if all(any(b['op']=='crop_region' and b['target']==a['target'] and i in b['source_indices'] and all(b['params'].get(k)==v for k,v in p.items()) for b in graph['actions']) for i,p in distinct):
    a['source_indices']=sorted(set(contexts+[i for i,p in distinct if all(a['params'].get(k)==v for k,v in p.items())]));actions.append(a);continue
   for i,p in distinct:
    clone=copy.deepcopy(a);clone['source_indices']=sorted(set(contexts+[i]));clone['params'].update(p);actions.append(clone)
   repairs.append({'action':old,'reason':'distinct literal region predicates require separate operations','sources':[i for i,_ in distinct]})
  else:actions.append(a)
 for a in actions:
  if 'center_from_step' in a['params']:a['params']['center_from_step']=mapping[a['params']['center_from_step']]
  if a['op']=='crop_region' and any(re.search(r'固定中心|同一中心|裁剪前.*中心',clauses[i]) for i in a['source_indices']):
   creator=next((j for j,b in enumerate(actions) if b.get('name')==a['target']),None)
   if creator is not None and creator<actions.index(a):a['params']['center_from_step']=creator;a['params'].pop('center',None)
 graph['actions']=actions
 return graph,repairs

def validate(graph,clauses):
 for i,text in enumerate(clauses):
  p=predicate(text)
  if p and not any(a['op']=='crop_region' and i in a['source_indices'] and all(a['params'].get(k)==v for k,v in p.items()) for a in graph['actions']):
   raise ValueError('遗漏独立区域裁剪要求：'+text)
