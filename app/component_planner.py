"""Plan physical parts and their assembly before selecting executable actions."""
import json,copy,re
from pathlib import Path

def schema(n):
 text={'type':'string','minLength':1,'maxLength':400}
 refs={'type':'array','items':{'type':'integer','minimum':0,'maximum':n-1},'minItems':1,'uniqueItems':True}
 def obj(props):return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}
 feature=obj({'goal':text,'source_indices':refs})
 component=obj({'name':text,'state':{'enum':['new','existing']},'existing_ref':{'type':'string'},'material':text,'shape':text,'source_indices':refs,'features':{'type':'array','items':feature,'maxItems':12}})
 interface=obj({'target':text,'reference':text,'method':text,'source_indices':refs})
 return obj({'components':{'type':'array','items':component,'minItems':1,'maxItems':16},'interfaces':{'type':'array','items':interface,'maxItems':24},'preservation':{'type':'array','items':feature,'maxItems':20},'global_conditions':{'type':'array','items':feature,'maxItems':20}})

def validate(blueprint,meta):
 names=[c['name'] for c in blueprint['components']]
 if len(names)!=len(set(names)):raise ValueError('组件名称必须唯一；同元素对象也必须分开')
 existing={c['id'] for c in meta.get('components',[])}|set(meta.get('object_registry',{}))
 for c in blueprint['components']:
  if c['state']=='existing' and c['existing_ref'] not in existing:raise ValueError('组件引用不存在的当前结构：'+c['existing_ref'])
  if c['state']=='new' and c['existing_ref']:raise ValueError('新组件不能冒充已有结构')
 for relation in blueprint['interfaces']:
  if relation['target'] not in names or relation['reference'] not in names:raise ValueError('组合关系引用未知组件')
  if relation['target']==relation['reference']:raise ValueError('不能把对象放置到自身界面')

def normalize(blueprint,clauses):
 """A local rotation belongs to a part; literal placements bind their named sides."""
 names={c['name']:c for c in blueprint['components']};relations=[];seen=set()
 for r in blueprint['interfaces']:
  if r['target']==r['reference'] and r['target'] in names and any('旋转' in clauses[i] for i in r['source_indices']):
   names[r['target']]['features'].append({'goal':'局部旋转：'+'；'.join(clauses[i] for i in r['source_indices']),'source_indices':r['source_indices']});continue
  matches=[]
  for i in r['source_indices']:
   m=re.search(r'将\s*([A-Za-z_][\w]*)\s*(?:放到|放在|放置在|定位到)\s*([A-Za-z_][\w]*)',clauses[i])
   if m and m[1] in names and m[2] in names:matches.append({'target':m[1],'reference':m[2],'method':clauses[i],'source_indices':[i]})
  for item in matches or [r]:
   key=(item['target'],item['reference'],tuple(item['source_indices']))
   if key not in seen:relations.append(item);seen.add(key)
 blueprint['interfaces']=relations
 return blueprint

def prepare(task,meta,model,session,project,clauses,chat):
 import jsonschema
 from learned_knowledge import retrieve
 from experience_store import related
 project=Path(project);s=schema(len(clauses))
 prompt='''先做物理建模分解，不写命令。说明使用中文，材料使用元素符号。读取当前真实结构，然后把最终模型拆成独立实体组件。
孔洞、内腔、空位、位错是所属组件的features，不是独立实体；保留其他对象是preservation，不是创建动作。
同元素的两个对象必须分别命名。新组件state=new且existing_ref为空；已有组件须引用scene的真实id或注册名称。
每个组件写材料、最终形状及必须完成的局部特征；球壳必须同时列出内腔和外表面，不能只列球体。
先确定每个组件的目标，再用interfaces表达组件之间的定位、嵌入、匹配、界面清理以及修改后的重新定位，按用户要求顺序保留多次关系操作。
所有内容必须引用原文编号，不添加未要求的组件或操作。global_conditions记录盒子、周期边界、导出等全局条件。
只说明要得到什么及组合意图，下一阶段会检索各工具例子并选择方法。不要声称已执行。'''
 messages=[{'role':'system','content':prompt},{'role':'user','content':json.dumps({'sources':dict(enumerate(clauses)),'scene':meta.get('components',[]),'registry':meta.get('object_registry',{})},ensure_ascii=False)}]
 for attempt in range(2):
  b=None
  try:
   print(f'先分析实体组件、局部特征与界面关系，第 {attempt+1}/2 轮…',flush=True)
   b=chat(model,messages,s,session,max_tokens=3300,context_tokens=16384)
   (project/f'component-blueprint-draft-{attempt}.json').write_text(json.dumps(b,ensure_ascii=False,indent=2),encoding='utf8')
   from intent_slots import deduplicate_sources
   deduplicate_sources(b);jsonschema.validate(b,s);normalize(b,clauses);validate(b,meta);break
  except (ValueError,jsonschema.ValidationError) as e:
   if attempt:raise
   if b:messages.append({'role':'assistant','content':json.dumps(b,ensure_ascii=False)})
   messages.append({'role':'user','content':'修正组件分解，不改变原要求：'+str(getattr(e,'message',e))[:900]})
 for c in b['components']:
  ids=sorted(set(c['source_indices']+[i for f in c['features'] for i in f['source_indices']]))
  query=' '.join([c['material'],c['shape']]+[clauses[i] for i in ids])
  for f in c['features']:
   f['model_interpretation']=f['goal'];f['goal']='；'.join(clauses[i] for i in f['source_indices'])
  c['example_candidates']=retrieve(query,limit=2,focus=c['shape'])
  c['verified_workflow_candidates']=related(query,limit=1)
  c['construction_order']=['基础结构与材料参数','扩胞与取向','目标几何及局部特征','组件独立检查'] if c['state']=='new' else ['读取已验证结构','仅修改要求的局部特征','检查保留条件']
 b['scene_snapshot_sha256']=meta.get('snapshot_sha256');b['status']='planned_not_executed'
 (project/'component-blueprint.json').write_text(json.dumps(b,ensure_ascii=False,indent=2),encoding='utf8')
 print('组件分解：'+'；'.join(c['name']+'（'+c['material']+'，'+c['shape']+'）' for c in b['components'])+'。接下来分别借鉴例子，再安排组合。',flush=True)
 return b

def bind_routes(graph,blueprint,project):
 """Check entity ownership and preserve a reviewable component/assembly schedule."""
 from material_operations import BUILDERS
 from model_objects import created_objects
 actions=graph['actions'];routes=[];assembly=[]
 known={c['name'] for c in blueprint['components']}
 for c in blueprint['components']:
  owned=[]
  aliases={c['name'],c.get('existing_ref') or c['name']}
  for a in actions:
   if a['op'] in BUILDERS and a.get('name')==c['name']:
    aliases.update(created_objects(a));aliases.update(c['name']+':'+label for label in created_objects(a))
  for i,a in enumerate(actions):
   if (a.get('name')==c['name'] and a['op'] in BUILDERS) or a['target'] in aliases or (a['target']=='all' and a['op'] not in BUILDERS|{'export'}):owned.append(i)
  creators=[i for i in owned if actions[i]['op'] in BUILDERS]
  if c['state']=='new' and len(creators)!=1:raise ValueError('组件必须恰好创建一次：'+c['name'])
  if c['state']=='existing' and creators:raise ValueError('已有组件不能重新创建：'+c['name'])
  for feature in c['features']:
   if not any(set(feature['source_indices'])&set(actions[i]['source_indices']) for i in owned):raise ValueError('组件局部特征没有对应构建步骤：'+c['name']+' / '+feature['goal'])
  routes.append({'name':c['name'],'state':c['state'],'goal':c['shape'],'features':c['features'],'steps':owned,'examples':c['example_candidates']})
 for i,a in enumerate(actions):
  if a['op'] in BUILDERS and a.get('name') not in known:raise ValueError('执行计划新增了未规划组件：'+str(a.get('name')))
  if a['op'] in ('place_relative','clean_overlap'):assembly.append(i)
 for relation in blueprint['interfaces']:
  if not any(set(relation['source_indices'])&set(a['source_indices']) for a in actions):raise ValueError('组合关系没有对应步骤：'+relation['method'])
 schedule={'components':routes,'interfaces':blueprint['interfaces'],'assembly_steps':assembly,'preservation':blueprint['preservation'],'status':'compiled_not_executed'}
 Path(project,'component-execution-plan.json').write_text(json.dumps(schedule,ensure_ascii=False,indent=2),encoding='utf8')
 return schedule

def context(blueprint):
 """Shared examples occur once in model context, even for same-material parts."""
 result={'components':[],'interfaces':blueprint['interfaces'],'preservation':blueprint['preservation'],'examples':{}}
 for c in blueprint['components']:
  part={k:c[k] for k in ('name','state','existing_ref','material','shape','source_indices','construction_order')}
  part['feature_sources']=[f['source_indices'] for f in c['features']]
  part['example_ids']=[e['id'] for e in c['example_candidates']]
  part['verified_patterns']=[{'source_project':r['project'],'operations':[o['op'] for o in r['operations']],'role':'advisory_only'} for r in c.get('verified_workflow_candidates',[])]
  for e in c['example_candidates']:
   result['examples'][e['id']]={'engine':e['engine'],'lesson':e['lesson'],'source':e['source']['url'],'status':e['status']}
  result['components'].append(part)
 return result
