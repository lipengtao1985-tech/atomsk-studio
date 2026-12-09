"""Separate semantic topology from typed parameter slots (no union parameter bag)."""
import copy,json,re

def deduplicate_sources(data):
 if isinstance(data,dict):
  for key,value in data.items():
   if key in ('source_indices','unsupported_indices') and isinstance(value,list) and all(isinstance(v,int) for v in value):data[key]=list(dict.fromkeys(value))
   else:deduplicate_sources(value)
 elif isinstance(data,list):
  for value in data:deduplicate_sources(value)

def bind_sources(outline,clauses):
 """Resolve action evidence inside its declared object's section, not by guessed IDs."""
 from intent_graph import demanded_families,imperative
 from material_operations import BUILDERS
 creators={};changes=[]
 for k,a in enumerate(outline['actions']):
  if a['op'] in BUILDERS:
   source=[i for i in a['source_indices'] if any(a['op'] in f for f in demanded_families(clauses[i]))]
   if source:
    start=min(source);creators[a['name']]=(k,start)
    support=[]
    for j in range(start+1,len(clauses)):
     if imperative(clauses[j]) or re.match(r'^[一二三四五六七八九十]+、',clauses[j]):break
     if re.search(r'晶格常数|重复|手性|键长|目标长度|BCC|FCC|diamond|hcp',clauses[j],re.I) and not re.match(r'^(?:\d+[.、)]\s*)?(?:检查|报告|最终|不要|禁止)',clauses[j]):support.append(j)
    if support:
     old=a['source_indices'];a['source_indices']=sorted(set(old+support))
     changes.append({'action':k,'old_sources':old,'new_sources':a['source_indices'],'reason':'adjacent parameter declarations before next action'})
 starts=sorted(start for _,start in creators.values())
 for k,a in enumerate(outline['actions']):
  if a['op'] in BUILDERS:continue
  start=creators.get(a['target'],(-1,-1))[1]
  end=next((s for s in starts if s>start),len(clauses)) if start>=0 else len(clauses)
  candidates=[i for i in range(max(0,start),end) if any(a['op'] in f for f in demanded_families(clauses[i]))]
  valid=[i for i in a['source_indices'] if i in candidates]
  if not valid and len(candidates)==1:
   changes.append({'action':k,'old_sources':a['source_indices'],'new_sources':candidates,'reason':'unique matching action in object section'})
   a['source_indices']=candidates
 return changes

def outline_schema(allowed,n,blueprint=None):
 sources={'type':'array','items':{'type':'integer','minimum':0,'maximum':n-1},'minItems':1,'maxItems':16,'uniqueItems':True}
 item={'type':'object','properties':{'op':{'enum':allowed},'target':{'type':'string'},'name':{'type':'string'},'source_indices':sources},'required':['op','target','name','source_indices'],'additionalProperties':False}
 result={'type':'object','properties':{'summary':{'type':'string'},'actions':{'type':'array','items':item,'minItems':1,'maxItems':32},'unsupported_indices':{'type':'array','items':{'type':'integer','minimum':0,'maximum':n-1},'uniqueItems':True}},'required':['summary','actions','unsupported_indices'],'additionalProperties':False}
 if blueprint:
  methods={}
  for c in blueprint['components']:
   ids=[e['id'] for e in c['example_candidates']]
   methods[c['name']]={'type':'object','properties':{'reason':{'type':'string'},'example_ids':{'type':'array','items':{'enum':ids} if ids else {'type':'string'},'maxItems':len(ids)},'steps':{'type':'array','items':{'type':'string'},'minItems':1,'maxItems':5}},'required':['reason','example_ids','steps'],'additionalProperties':False}
  result['properties']['component_methods']={'type':'object','properties':methods,'required':list(methods),'additionalProperties':False};result['required'].append('component_methods')
 return result

def parameter_schema(outline,clauses):
 from tool_planner import SCHEMA
 branches={b['properties']['op']['const']:b for b in SCHEMA['properties']['operations']['items']['oneOf']}
 slots={}
 for i,a in enumerate(outline['actions']):
  p=copy.deepcopy(branches[a['op']]['properties']['params'])
  quote='；'.join(clauses[j] for j in a['source_indices'])
  if re.search(r'自身|包围盒中心|几何中心',quote):p['properties'].pop('center',None)
  if a['op']=='ase_crystal' and re.search(r'\bfcc\b|\bbcc\b|diamond',quote,re.I):p['properties'].pop('c',None)
  from parameter_literals import values
  for key,value in values(a['op'],quote).items():
   if key in p['properties']:
    p['properties'][key]={'const':value}
    if key not in p['required']:p['required'].append(key)
  if a['op']=='crop_region':
   p['properties'].pop('center_from_step',None)
   shape='sphere' if re.search(r'球心|球形|球内|球外|球体|纳米球',quote) else 'cylinder' if re.search(r'圆柱|距.*轴|纳米环',quote) else None
   if shape:
    p['properties']['shape']={'const':shape}
    if shape=='sphere':p['properties'].pop('axis',None)
    p['properties'].pop('extent',None)
    p['required']=sorted(set(p['required'])|{'radius'})
    m=re.search(r'(?:半径(?:为)?|不超过)\s*([\d.]+)\s*(Å|埃|nm)?',quote)
    if m:p['properties']['radius']={'const':float(m[1])*(10 if m[2]=='nm' else 1)}
    if re.search(r'保留距|仅保留半径|保留半径',quote):p['properties']['keep']={'const':'inside'}
    elif re.search(r'删除距|删除半径|挖出|挖掉|挖孔',quote):p['properties']['keep']={'const':'outside'}
    prior=next(((j,b) for j,b in enumerate(outline['actions'][:i]) if b.get('name')==a['target']),None)
    if prior:
     start=min(prior[1]['source_indices']);end=min(a['source_indices'])
     evidence=[j for j in range(start,end) if re.search(r'固定中心|同一中心|裁剪前.*中心',clauses[j])]
     if evidence:
      p['properties']['center_from_step']={'const':prior[0]};p['required'].append('center_from_step')
      a['source_indices']=sorted(set(a['source_indices']+evidence))
  slots[str(i)]={'type':'object','properties':{'params':p,'source_indices':{'type':'array','items':{'type':'integer','minimum':0,'maximum':len(clauses)-1},'minItems':1,'maxItems':16,'uniqueItems':True}},'required':['params','source_indices'],'additionalProperties':False}
 return {'type':'object','properties':slots,'required':list(slots),'additionalProperties':False}

def assemble(outline,slots,clauses=None):
 from material_operations import BUILDERS
 actions=[]
 for i,a in enumerate(outline['actions']):
  action=copy.deepcopy(a)
  if action['op'] not in BUILDERS or not action['name']:action.pop('name')
  action['params']=slots[str(i)]['params']
  action['source_indices']=sorted(set(action['source_indices']+slots[str(i)]['source_indices']))
  actions.append(action)
 if clauses is not None:
  from intent_graph import imperative
  roles={}
  for i,text in enumerate(clauses):
   text=re.sub(r'^\s*\d+[.、)]\s*','',text)
   if i in outline.get('unsupported_indices',[]):role='unsupported'
   elif re.match(r'^(检查|报告|核对|验证|确认|最终)',text):role='check'
   elif re.match(r'^(不要|不做|不得|禁止|不能|保留|每步保存|未指定|缺省|所有长度|[一二三四五六七八九十]+、)',text) and not imperative(text):role='context'
   elif imperative(text) or re.search(r'^(?:请|请实际|请帮我)?(?:创建|构建|新建|生成|建立)',text):role='action' if any(i in a['source_indices'] for a in actions) else 'context'
   else:role='context'
   roles[str(i)]=role
 else:roles=outline['roles']
 return {'summary':outline['summary'],'actions':actions,'clauses':[{'source_index':int(i),'role':role} for i,role in roles.items()],'unsupported':[{'source_index':int(i),'reason':'当前工具无法表达此要求'} for i,role in roles.items() if role=='unsupported']}

def generate_graph(model,messages,allowed,clauses,session,project,attempt,chat,blueprint=None):
 import jsonschema
 oschema=outline_schema(allowed,len(clauses),blueprint)
 topology=chat(model,messages+[{'role':'user','content':'第一阶段只建立动作顺序和对象关系，不填数值参数。name仅创建时填写，其他动作填空字符串。不输出clauses或roles，原文角色由程序归类。无法支持的动作原文编号放unsupported_indices，否则空数组。必须保留所有动作和输出格式；两种导出格式需要两个export动作。'}],oschema,session,max_tokens=3000,context_tokens=16384)
 (project/f'intent-outline-raw-{attempt}.json').write_text(json.dumps(topology,ensure_ascii=False,indent=2),encoding='utf8')
 deduplicate_sources(topology)
 jsonschema.validate(topology,oschema)
 if blueprint:
  blueprint['component_methods']=topology['component_methods']
  (project/'component-blueprint.json').write_text(json.dumps(blueprint,ensure_ascii=False,indent=2),encoding='utf8')
 bindings=bind_sources(topology,clauses)
 (project/f'intent-source-bindings-{attempt}.json').write_text(json.dumps(bindings,ensure_ascii=False,indent=2),encoding='utf8')
 (project/f'intent-outline-{attempt}.json').write_text(json.dumps(topology,ensure_ascii=False,indent=2),encoding='utf8')
 print(f'已建立 {len(topology["actions"])} 个有序动作，正在按各工具参数表绑定数值与来源…',flush=True)
 pschema=parameter_schema(topology,clauses)
 request={'role':'user','content':'第二阶段严格为固定动作逐项填写参数，不改变动作或对象。键0、1等对应actions零起始序号。每项source_indices补充引用其参数、固定中心或边界的原文。crop_region球柱必须radius，不能extent；center_from_step是保存裁剪前中心的创建动作序号，两次环裁剪都必须引用该同一序号。参数来源要完整。固定动作：'+json.dumps(topology,ensure_ascii=False)}
 parameters=chat(model,messages+[request],pschema,session,max_tokens=3400,context_tokens=16384)
 (project/f'intent-params-raw-{attempt}.json').write_text(json.dumps(parameters,ensure_ascii=False,indent=2),encoding='utf8')
 deduplicate_sources(parameters)
 jsonschema.validate(parameters,pschema)
 from region_contracts import complete
 graph,repairs=complete(assemble(topology,parameters,clauses),clauses)
 (project/f'intent-region-bindings-{attempt}.json').write_text(json.dumps(repairs,ensure_ascii=False,indent=2),encoding='utf8')
 return graph
