"""Requirement-first planning, five-stage component routes, explicit interface decisions."""
import json,hashlib,copy,re
STAGES={'foundation':'1 基础晶胞','supercell':'2 大晶胞','structure':'3 结构与界面','cleanup':'4 表面/界面清理','export':'5 输出组件'}
def obj(p):return {'type':'object','properties':p,'required':list(p),'additionalProperties':False}
S={'type':'string'}
A={'type':'array','items':S}
OPTION=obj({'title':S,'method':S,'tradeoff':S})
INTERFACE=obj({'id':S,'title':S,'participants':A,'options':obj({k:OPTION for k in 'ABC'})})
SCHEMA=obj({'requirements':{'type':'array','minItems':1,'maxItems':12,'items':obj({'id':S,'text':S})},'components':{'type':'array','minItems':1,'maxItems':8,'items':obj({'id':S,'title':S,'requirement_ids':A,'five_steps':obj({k:S for k in STAGES})})},'assembly_required':{'type':'boolean'},'assembly_goal':S,'interfaces':{'type':'array','maxItems':8,'items':INTERFACE},'questions':A})
RULES='''先分清操作者的要求，暂不生成命令。把一句话中的独立要求逐项编号，不能漏项。区分独立模型和同一模型的尺寸/元素/缺陷约束：约束不应被误建成单独模型。每个组件对应有关的要求编号，分别列出五步法：基础晶胞、大晶胞、结构与界面、清理、输出组件；不需要的操作说明为什么不需要，检查可以由软件完成。所有要求必须映射到组件。模拟盒、真空区域、边界条件和放置顺序是组合约束，不是第三个原子组件；相关要求映射到已有粒子/材料组件。只有明确说明有材料、厚度或实体容器壁时才将容器作为独立组件。不确定“盒子”含义时提出问题，不自行构建盒壁。纳米球半径、盒尺寸、相对位置和间距缺失且未授权默认值时须提出问题，不把多晶命令当成球形裁剪。components.id 是组件唯一编号（例如 c1、c2）；interfaces.participants 只能逐字引用 components.id，不能填写组件名称、要求编号或新编号。只有用户要求拼接/组合/接触等才 assembly_required=true。组件分别完成后才能组合。
组合的核心是界面处理。为每个待组合界面给出恰好A/B/C三种有区别的候选：说明方法、需要的晶向/周期匹配/应变/间距或去重阈值等参数和代价。不编造“最优界面”、不把几何去重说成能量弛豫。不擅自执行界面选择。任何缺失的关键参数在questions中简洁提出。用户已有明确要求应保留，选项不能违背它；可提供保守预览、配准后清理、保留间隙等适合当前要求的具体方案，不能机械套用。如果要最小化能量，明确需要外部求解器，不能声称Atomsk已完成。另有软件提供的自定义路径，因此options中只列ABC。文字简短，每阶段一句话，每个候选方法不超过80字，取舍不超过40字。返回完整JSON。'''
def validate_analysis(data):
    import jsonschema
    try:jsonschema.validate(data,SCHEMA)
    except jsonschema.ValidationError as e:raise ValueError(e.message)
    req=[r['id'] for r in data['requirements']];comp=[c['id'] for c in data['components']];interfaces=[i['id'] for i in data['interfaces']]
    if any(len(v)!=len(set(v)) for v in [req,comp,interfaces]):raise ValueError('需求、组件或界面编号重复')
    refs={r for c in data['components'] for r in c['requirement_ids']}
    if refs!=set(req):raise ValueError('每条需求必须映射到组件，不得遗漏或引用不存在的要求')
    if data['assembly_required'] and not data['interfaces']:raise ValueError('组合任务缺少界面讨论方案')
    if not data['assembly_required'] and data['interfaces']:raise ValueError('未要求组合却添加了组合界面')
    for i in data['interfaces']:
        if not i['participants'] or not set(i['participants'])<=set(comp):raise ValueError('界面 '+i['id']+' 引用了不存在的组件 '+repr([x for x in i['participants'] if x not in comp])+'；可用组件编号为 '+repr(comp))
        if len({o['method'] for o in i['options'].values()})!=3:raise ValueError('A/B/C 必须是不同的方法')
    return data

def signature(interface):return hashlib.sha256(json.dumps(interface,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def decisions_for(analysis,decisions):
    accepted={}
    for d in decisions:
        i=next((i for i in analysis['interfaces'] if i['id']==d.get('id')),None)
        if not i or d.get('signature')!=signature(i):raise ValueError('界面需求或选项已改变，请重新选择')
        choice=d.get('choice')
        if choice not in ['A','B','C','custom']:raise ValueError('未知界面选择')
        text=d.get('text','').strip() if choice=='custom' else i['options'][choice]['method']
        if not text or len(text)>4000:raise ValueError('请填写自定义界面方法（1—4000字符）')
        if i['id'] in accepted:raise ValueError('同一界面重复选择')
        accepted[i['id']]={'choice':choice,'method':text}
    return accepted

def normalize_component_refs(analysis):
    """Only resolve exact, unique names/IDs; never infer positions or create components."""
    import unicodedata
    key=lambda s:unicodedata.normalize('NFKC',s).strip().casefold()
    aliases={};ids={c['id'] for c in analysis['components']};changes=[]
    for c in analysis['components']:
        for alias in [c['id'],c['title']]:aliases.setdefault(key(alias),set()).add(c['id'])
    for interface in analysis['interfaces']:
        refs=[]
        for ref in interface['participants']:
            candidates=aliases.get(key(ref),set())
            replacement=next(iter(candidates)) if ref not in ids and len(candidates)==1 else ref
            if replacement!=ref:changes.append({'interface':interface['id'],'from':ref,'to':replacement})
            if replacement not in refs:refs.append(replacement)
        interface['participants']=refs
    return changes

def normalize_constraint_components(analysis):
    """Keep boxes, boundary conditions, and file formats as constraints, not atoms."""
    if len(analysis['components'])<2:return False
    markers=('模拟盒','边界条件','周期性边界','输出组件','输出格式','cfg 输出','文件格式','计算盒','命令映射','工具映射')
    constraints=[c for c in analysis['components'] if any(x in c['title'].casefold() for x in markers)]
    materials=[c for c in analysis['components'] if c not in constraints]
    if not constraints or len(materials)!=1:return False
    material=materials[0]
    material['requirement_ids']=list(dict.fromkeys(material['requirement_ids']+[r for c in constraints for r in c['requirement_ids']]))
    analysis['components']=[material]
    retained=[]
    for interface in analysis['interfaces']:
        if '晶粒' in interface['title'] or '晶界' in interface['title']:
            interface['participants']=[material['id']]
            retained.append(interface)
    analysis['interfaces']=retained
    analysis['assembly_required']=bool(retained)
    if not retained:analysis['assembly_goal']='无需组件组合，约束均属于同一原子结构。'
    return True

def normalize_single_material_polycrystal(analysis,query):
    if not any(x in query.casefold() for x in ['多晶','polycrystal','晶粒']):return False
    import re
    from paths import BASE
    elements={e['symbol'] for e in json.loads((BASE/'elements.json').read_text(encoding='utf-8'))['elements']}
    symbols={s for s in re.findall(r'(?<![A-Za-z])[A-Z][a-z]?(?![a-z])',query) if s in elements}
    if '金' in query or 'gold' in query.casefold():symbols={'Au'}
    if len(symbols)!=1 or len(analysis['components'])<2:return False
    keeper=next((c for c in reversed(analysis['components']) if any(x in c['title'].casefold() for x in ['多晶','polycrystal','组装','集合体'])),analysis['components'][-1])
    keeper['requirement_ids']=[r['id'] for r in analysis['requirements']]
    analysis['components']=[keeper]
    interfaces=[]
    for interface in analysis['interfaces']:
        if '晶粒' in interface['title'] or '晶界' in interface['title']:
            interface['participants']=[keeper['id']];interfaces.append(interface)
    analysis['interfaces']=interfaces;analysis['assembly_required']=bool(interfaces)
    return True

def apply_example_defaults(analysis,query):
    """Reuse a matching built-in/official recipe before asking for common defaults."""
    text=query.casefold()
    if not any(x in text for x in ['多晶','polycrystal','晶粒','纳米多晶']):return []
    defaults=[]
    all_text=' '.join([r['text'] for r in analysis['requirements']]+[c['title'] for c in analysis['components']])
    element=None
    if '金' in query or 'gold' in text or 'au' in text.split():element='Au'
    if element=='Au' and not re.search(r'(?:a\s*=|晶格常数|晶格参数)\s*\d+(?:\.\d+)?',query,re.I) and not re.search(r'a\s*=\s*4\.08|4\.08\s*Å',all_text,re.I):
        analysis['requirements'].append({'id':f"req_example_{len(analysis['requirements'])+1}",'text':'按 Atomsk Au 纳米柱教程的 Au FCC 晶格常数 a=4.08 Å'})
        defaults.append('材料参数采用 Atomsk 官方 Au 纳米柱示例：FCC Au，a=4.08 Å。')
    dims=re.search(r'(?:盒|尺寸|体积)?\s*(\d+(?:\.\d+)?)\s*[x×*]\s*(\d+(?:\.\d+)?)\s*[x×*]\s*(\d+(?:\.\d+)?)',query,re.I)
    has_box=bool(dims)
    has_grains=bool(re.search(r'\d+\s*(?:个)?\s*(?:晶粒|grains?)',query,re.I))
    if not has_box:
        analysis['requirements'].append({'id':f"req_example_{len(analysis['requirements'])+1}",'text':'采用软件三维等轴多晶例子的默认盒尺寸 60×60×60 Å'})
        defaults.append('尺寸沿用软件“三维等轴多晶”路线示例：60×60×60 Å。')
    if not has_grains:
        analysis['requirements'].append({'id':f"req_example_{len(analysis['requirements'])+1}",'text':'采用软件三维等轴多晶例子的默认晶粒数 8'})
        defaults.append('晶粒数沿用软件“三维等轴多晶”路线示例：8 个。')
    if defaults:
        ids=[r['id'] for r in analysis['requirements']]
        for component in analysis['components']:
            if len(analysis['components'])==1 or any(x in component['title'] for x in ['多晶','晶粒','集合体','Fe','Au']):component['requirement_ids']=list(dict.fromkeys(component['requirement_ids']+ids))
        if len(analysis['components'])==1:analysis['components'][0]['requirement_ids']=ids
    return defaults

def analyze(task,context,model,session,project):
    from ai_planner import chat
    from dialogue_state import collect,resolved_text,filter_questions,restore_methods
    confirmed=collect(task)
    previous=task.get('previous_requirements');trace=[];example_defaults=[]
    if task.get('action')=='resolve_interfaces' and previous:
        analysis=validate_analysis(copy.deepcopy(previous))
    else:
        analysis=chat(model,[{'role':'system','content':RULES+'\n以下是从用户回复保存的已确认参数，必须执行，不得再次要求确认：\n'+resolved_text(confirmed)},{'role':'user','content':json.dumps({'request':task['query'],'context':context,'previous_requirements':previous},ensure_ascii=False)}],SCHEMA,session,max_tokens=4000)
        (project/'ai-requirements-raw.json').write_text(json.dumps(analysis,ensure_ascii=False,indent=2),encoding='utf-8')
        import jsonschema
        try:jsonschema.validate(analysis,SCHEMA)
        except jsonschema.ValidationError as e:raise ValueError('需求拆分格式不完整：'+e.message)
        if normalize_single_material_polycrystal(analysis,task['query']):trace.append({'normalization':'merged single-material polycrystal stages into one component'})
        elif normalize_constraint_components(analysis):trace.append({'normalization':'merged non-atomic box/boundary/export constraints into the material component'})
        example_defaults=apply_example_defaults(analysis,task['query'])
        if example_defaults:trace.append({'example_defaults_applied':example_defaults})
        changes=normalize_component_refs(analysis);trace.append({'normalizations':changes})
        # In a single-component task every listed constraint belongs to that
        # component; fill omissions deterministically before asking the model.
        if len(analysis['components'])==1:
            all_ids=[r['id'] for r in analysis['requirements']]
            component=analysis['components'][0]
            if set(component['requirement_ids'])!=set(all_ids):
                component['requirement_ids']=all_ids
                trace.append({'single_component_requirement_mapping':'completed all explicit requirements'})
        # A request for the software's documented default orientation already
        # answers the orientation question.
        if '默认晶向' in task['query']:
            before=len(analysis['questions'])
            analysis['questions']=[q for q in analysis['questions'] if not ('晶向' in q and ('默认' in q or '具体' in q))]
            if len(analysis['questions'])!=before:trace.append({'resolved_from_request':'default crystal orientation'})
        ids=[c['id'] for c in analysis['components']]
        bad=[i for i in analysis['interfaces'] if not i['participants'] or not set(i['participants'])<=set(ids)]
        if bad:
            print('正在修正界面与已定义组件的对应关系（保留原要求和组件）…',flush=True)
            schema=copy.deepcopy(INTERFACE);schema['properties']['participants']={'type':'array','minItems':1,'uniqueItems':True,'items':{'type':'string','enum':ids}}
            repair_schema=obj({'interfaces':{'type':'array','minItems':len(analysis['interfaces']),'maxItems':len(analysis['interfaces']),'items':schema}})
            repaired=chat(model,[{'role':'system','content':'只修正界面的 participants。只能从给定 components.id 枚举选择，不能创建、删除或改名组件；保持界面的id、标题和ABC方案原样，不改变任何科学要求。返回完整interfaces。'},{'role':'user','content':json.dumps({'request':task['query'],'components':analysis['components'],'interfaces':analysis['interfaces']},ensure_ascii=False)}],repair_schema,session,max_tokens=3000)
            (project/'ai-requirements-repair.json').write_text(json.dumps(repaired,ensure_ascii=False,indent=2),encoding='utf-8')
            jsonschema.validate(repaired,repair_schema)
            repairs={i['id']:i for i in repaired['interfaces']}
            if len(repairs)!=len(analysis['interfaces']) or set(repairs)!={i['id'] for i in analysis['interfaces']}:raise ValueError('界面修正改变了编号；原要求和工作已保留')
            for interface in analysis['interfaces']:
                # Retain all original scientific proposals, copy only the validated reference IDs.
                interface['participants']=repairs[interface['id']]['participants']
            trace.append({'reference_repair':True})
        # Repair only requirement-to-component links. The model cannot alter the
        # user's requirement text, component identities, interface choices, or steps.
        try:
            validate_analysis(analysis)
        except ValueError as original_error:
            if str(original_error)!='每条需求必须映射到组件，不得遗漏或引用不存在的要求':raise
            req_ids=[r['id'] for r in analysis['requirements']]
            component_ids=[c['id'] for c in analysis['components']]
            links_schema=obj({'components':{'type':'array','minItems':len(component_ids),'maxItems':len(component_ids),'items':obj({'id':{'type':'string','enum':component_ids},'requirement_ids':{'type':'array','minItems':1,'uniqueItems':True,'items':{'type':'string','enum':req_ids}}})}})
            print('正在依据校验错误修正要求与组件映射（保留要求和组件原文）…',flush=True)
            repaired=chat(model,[{'role':'system','content':'只修复 requirement_ids 的归属映射。必须让每个 requirement id 恰好映射到一个或多个适用组件，不能遗漏或创建编号。只能使用给定组件 ID 和要求 ID；不得增删、改名组件，不得改写要求、五步说明、界面或科学参数。返回完整 JSON。'},{'role':'user','content':json.dumps({'error':str(original_error),'requirements':analysis['requirements'],'components':[{'id':c['id'],'title':c['title'],'requirement_ids':c['requirement_ids']} for c in analysis['components']]},ensure_ascii=False)}],links_schema,session,max_tokens=2500)
            (project/'ai-requirements-mapping-repair.json').write_text(json.dumps(repaired,ensure_ascii=False,indent=2),encoding='utf-8')
            jsonschema.validate(repaired,links_schema)
            links={c['id']:c['requirement_ids'] for c in repaired['components']}
            if len(links)!=len(component_ids) or set(links)!=set(component_ids):raise ValueError('需求映射修正改变了组件；原始拆分已保留')
            for component in analysis['components']:component['requirement_ids']=links[component['id']]
            validate_analysis(analysis)
            trace.append({'requirement_mapping_repair':True,'trigger':str(original_error)})
        (project/'ai-requirements-trace.json').write_text(json.dumps(trace,ensure_ascii=False,indent=2),encoding='utf-8')
        validate_analysis(analysis)
    accepted=decisions_for(analysis,task.get('interface_decisions',[]) if task.get('action')=='resolve_interfaces' else [])
    restore_methods(analysis,accepted,confirmed)
    if task.get('autonomous_interfaces'):
        pending=[i for i in analysis['interfaces'] if i['id'] not in accepted]
        if pending:
            choice_schema=obj({'choices':{'type':'array','items':obj({'id':S,'choice':{'type':'string','enum':['A','B','C']}})}})
            proposed=chat(model,[{'role':'system','content':'按用户需求为每个界面选择一个可由Atomsk几何操作实现的方案；优先保留已有组件，不选必须依赖外部能量弛豫的方案。只输出id和choice。'},{'role':'user','content':json.dumps({'request':task['query'],'interfaces':pending},ensure_ascii=False)}],choice_schema,session,max_tokens=800)
            for item in proposed['choices']:
                interface=next((i for i in pending if i['id']==item['id']),None)
                if interface and item['choice'] in interface['options']:
                    accepted[item['id']]={'choice':item['choice'],'method':interface['options'][item['choice']]['method']}
                    example_defaults.append('AI 自动选择界面 '+item['id']+'：'+interface['options'][item['choice']]['method'])
    assumptions=list(example_defaults);query=task['query']
    if example_defaults:
        analysis['questions']=[q for q in analysis['questions'] if not any(k in q for k in ['尺寸','盒子','晶粒数','晶粒数量','晶格常数','织构','取向','盒壁','真空层','容器材料'])]
        if any(x in query for x in ['多晶','polycrystal','晶粒']):
            analysis['questions']=[q for q in analysis['questions'] if not ('半径' in q or '直径' in q or '颗粒尺寸' in q)]
    if any(x in query for x in ['自由分布','随机取向','随机分布','取向随机','任意取向']):
        for interface in analysis['interfaces']:
            if '晶粒' in interface['title'] and interface['id'] not in accepted:
                accepted[interface['id']]={'choice':'A','method':interface['options']['A']['method']}
                assumptions.append('按“晶粒取向自由/随机分布”的要求，采用 A 方案：'+interface['options']['A']['title'])
    elif any(x in query.casefold() for x in ['多晶','polycrystal','晶粒','纳米多晶']):
        for interface in analysis['interfaces']:
            if ('晶粒' in interface['title'] or '晶界' in interface['title']) and interface['id'] not in accepted:
                accepted[interface['id']]={'choice':'A','method':interface['options']['A']['method']}
                assumptions.append('按 Atomsk 多晶标准例子的随机节点/取向路线，采用 A 方案：'+interface['options']['A']['title'])
    if any(x in query for x in ['多晶','polycrystal','晶粒']) and not any(x in query for x in ['周期性','非周期','真空边界','固定边界']):
        assumptions.append('未另行指定边界时，按 Atomsk 周期性模拟盒处理；输出仍需人工核对边界条件。')
        analysis['questions']=[q for q in analysis['questions'] if not ('边界条件' in q or ('周期' in q and '真空' in q))]
    elif any(x in query for x in ['周期性','周期边界']) and any(x in query for x in ['30×30×30','30x30x30','30*30*30']):
        analysis['questions']=[q for q in analysis['questions'] if not ('模拟盒' in q and ('周期性' in q or '周期边界' in q))]
    if any(x in query for x in ['不做能量弛豫','不进行能量弛豫','不做弛豫','不需要弛豫']):
        analysis['questions']=[q for q in analysis['questions'] if not ('弛豫' in q or '原子位置优化' in q or '能量' in q)]
    if not any(x in query for x in ['能量最小','能量弛豫','结构弛豫','熔融','熔凝','淬火','LAMMPS','势函数']):
        analysis['questions']=[q for q in analysis['questions'] if not ('LAMMPS' in q or '外部求解器' in q or '能量' in q and '最小化' in q)]
    if any(x in query for x in ['随机取向','随机分布','自由分布','多晶']) and any(x in query for x in ['30×30×30','30x30x30','30*30*30']):
        analysis['questions']=[q for q in analysis['questions'] if not ('Atomsk' in q and ('随机多晶' in q or '随机取向' in q) or '整数倍晶格常数' in q)]
    if 'CFG' in query.upper():
        analysis['questions']=[q for q in analysis['questions'] if not ('CFG' in q.upper() and ('元数据' in q or '注释' in q or '温度' in q))]
    if any(x in query for x in ['随机取向','随机分布','自由分布','取向随机','任意取向']):
        analysis['questions']=[q for q in analysis['questions'] if not ('随机取向' in q or 'Euler' in q)]
    if any(x in query for x in ['允许晶界缺陷','允许界面缺陷','保留晶界缺陷']):
        analysis['questions']=[q for q in analysis['questions'] if not any(x in q for x in ['空位','间隙','重叠','去重阈值','清理阈值'])]
    analysis['questions']=filter_questions(analysis['questions'],confirmed,len(accepted)==len(analysis['interfaces']))
    decisions=[{'id':i['id'],'signature':signature(i),'choice':v['choice'],'text':v['method'] if v['choice']=='custom' else ''} for i in analysis['interfaces'] for v in [accepted.get(i['id'])] if v]
    result={'analysis':analysis,'accepted':accepted,'assumptions':assumptions,'interface_decisions':decisions,'confirmed_constraints':confirmed}
    (project/'ai-requirements.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result

def workflow_schema(analysis):
    indices={'type':'array','items':{'type':'integer','minimum':0,'maximum':39}}
    stage=obj({'commands':indices,'explanation':S})
    return {'five_step_map':{'type':'array','items':obj({'component_id':({'type':'string','enum':[c['id'] for c in analysis['components']]} if analysis else S),'stages':obj({k:stage for k in STAGES})})},'assembly_map':{'type':'array','items':obj({'interface_id':S,'commands':indices,'method':S})}}

def validate_workflow(plan,analysis,accepted=None):
    import jsonschema
    try:jsonschema.validate({k:plan.get(k) for k in ['five_step_map','assembly_map']},obj(workflow_schema(analysis)))
    except jsonschema.ValidationError as e:raise ValueError(e.message)
    maps=plan['five_step_map'];ids=[m['component_id'] for m in maps]
    if len(ids)!=len(set(ids)) or set(ids)!={c['id'] for c in analysis['components']}:raise ValueError('每个组件必须具有独立五步构建说明')
    covered=set();last_component=-1
    for m in maps:
        prev=-1
        for k in STAGES:
            stage=m['stages'][k];indices=stage['commands']
            if not indices and not stage['explanation'].strip():raise ValueError('未执行的阶段必须说明原因')
            if k in ['foundation','export'] and not indices:raise ValueError('组件必须有基础晶胞和输出步骤')
            if indices and min(indices)<prev:raise ValueError('组件五步顺序错误')
            if indices:prev=max(indices);last_component=max(last_component,prev);covered.update(indices)
    interfaces=[m['interface_id'] for m in plan['assembly_map']]
    if len(interfaces)!=len(set(interfaces)) or set(interfaces)!={i['id'] for i in analysis['interfaces']}:raise ValueError('界面组合步骤与讨论的界面不一致')
    for m in plan['assembly_map']:
        if accepted is not None and m['method']!=accepted[m['interface_id']]['method']:raise ValueError('界面组合方法必须逐字保留操作者选定的方案，不能擅自改选')
        if not m['commands'] or min(m['commands'])<=last_component:raise ValueError('必须先完成所有组件，再执行界面组合')
        covered.update(m['commands'])
    if covered!=set(range(len(plan['commands']))):raise ValueError('命令有遗漏映射或无效索引')
    return True


def normalize_stage_notes(plan):
    """Do not present a model's claim of an operation absent from the actual command map."""
    commands=plan.get('commands',[])
    maps=plan.get('five_step_map',[])
    if len(commands)==1 and len(maps)==1 and not plan.get('assembly_map'):
        args=commands[0].get('argv',[])
        if len(args)==9 and args[:1]==['--create'] and args[1] in ['fcc','bcc','sc'] and args[4]=='-duplicate':
            stages=maps[0]['stages']
            for key in ['foundation','supercell','export']:
                stages[key]['commands']=[0]
            stages['supercell']['explanation']='同一条命令中的 -duplicate 完成扩胞；索引 0 指向整条命令。'
    for item in plan.get('five_step_map',[]):
        stages=item['stages']
        # Repair missing stage annotations from this component's already
        # mapped commands. No Atomsk command is created or changed.
        mapped=sorted({i for stage in stages.values() for i in stage['commands'] if isinstance(i,int) and 0<=i<len(plan.get('commands',[]))})
        if mapped:
            if not stages['foundation']['commands']:stages['foundation']['commands']=[mapped[0]]
            if not stages['export']['commands']:stages['export']['commands']=[mapped[-1]]
        if not stages['cleanup']['commands']:stages['cleanup']['explanation']='仅由软件检查结构；本阶段未执行删除、去重或能量弛豫。'
        if not stages['structure']['commands']:stages['structure']['explanation']='沿用当前结构，本阶段没有额外构建命令。'


def count_hints(plan):
    import math
    counts={}
    preserving={'-duplicate','-dup','-shift','-wrap','-rotate','-substitute','-sub','-select','-center','-sort','-deform'}
    for command in plan.get('commands',[]):
        args=command.get('argv',[]);count=None
        try:
            if args[:1]==['--create'] and args[1] in ['fcc','bcc','sc'] and 'orient' not in args:count={'fcc':4,'bcc':2,'sc':1}[args[1]]
            elif args and args[0] in counts:count=counts[args[0]]
            elif args[:1]==['--merge']:
                start=3 if args[1] in ['x','y','z'] else 2;n=int(args[start-1]);files=args[start:start+n]
                if len(files)==n and all(f in counts for f in files):count=sum(counts[f] for f in files)
            if any(a.startswith('-') and len(a)>1 and a[1].isalpha() and a not in preserving for a in args):count=None
            if '-select' in args and any(x in args for x in ['-duplicate','-dup']):count=None
            if count is not None:
                for j,a in enumerate(args):
                    if a in ['-duplicate','-dup']:count*=math.prod(max(1,abs(int(v))) for v in args[j+1:j+4])
                for output in command['outputs']:
                    if output['kind']=='structure':counts[output['name']]=count
        except (ValueError,IndexError,KeyError):continue
    return counts
