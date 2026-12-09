"""Grounded task interpretation shared by all modeling routes."""
import json,copy,re
from pathlib import Path
from ai_planner import chat

ACTIONS=['create','modify','add','remove','export','undo','discuss','compare']
SCHEMA={'type':'object','properties':{'action':{'type':'string','enum':ACTIONS},'request':{'type':'string','maxLength':1600},'targets':{'type':'array','items':{'type':'string'},'maxItems':8},'preserve':{'type':'array','items':{'type':'string'},'maxItems':12},'defaults':{'type':'array','items':{'type':'string'},'maxItems':8},'reply':{'type':'string','maxLength':700}},'required':['action','request','targets','preserve','defaults','reply'],'additionalProperties':False}
SCHEMA['properties']['workflow']={'type':'string','enum':['legacy','tools']}
SYSTEM='''你是原子建模任务理解器，不是模板选择器。只输出简短 JSON，不复述思考过程。识别最新话语是创建create、修改modify、添加add、删除组件remove、导出export、撤销undo、咨询discuss或比较compare。否定、先不要执行、解释原因属于discuss；“在这个结构旁边再建”是add，不能覆盖原对象；“其余不变”写入preserve。targets只能引用scene中的id，新建对象不要放targets；一个现有对象时“这个”指它。识别多个要求，在request完整保留元素、单位、尺寸、关系和否定约束；直径不要误写成半径。只有请求涉及空间关系才给方向默认值；普通新建晶胞不得添加方向假设。默认下面=-Z，旁边=+X，距离为表面间距，写defaults，不询问普通缺省参数。保留明确条件。scene是已执行证据，memory是过去的解释，不得把尚未完成的操作当作已执行。咨询直接在reply回答，不声称执行。不能实现的操作也忠实识别，不伪装为单个模板。'''

def explicit_creation(query):
    """Protect direct build requests without requiring a fixed noun phrase.

    Questions, quoted commands and explicit planning-only requests remain for
    the dialogue classifier. Negating relaxation or 'only provide a plan' is
    not permission to downgrade an otherwise positive modeling request.
    """
    text=query.strip()
    if not re.match(r'^(?:(?:请(?:你)?\s*)?(?:帮我\s*)?)(?:(?:实际|直接|立即|马上)\s*)?(?:新建|创建|构建|生成|建立)\s*\S',text):return False
    # An imperative-looking topic can still be a question about construction.
    first=re.split(r'[。；;\n]',text,maxsplit=1)[0]
    if re.search(r'如何|怎么|为何|为什么|是否|能否|需要什么|有什么|什么意思|可行吗|可以吗|行吗|吗[？?]?$|(?:方法|步骤|流程|原理|语法|命令)(?:是|有|怎么)|[？?]',first):return False
    # Remove negation of *only describing*, then detect actual no-execution
    # clauses. Keep local exclusions such as '不要执行能量弛豫' intact.
    text=re.sub(r'(?:不要|不能|不得)\s*(?:只|仅)\s*(?:提供|给出|输出|解释|描述|讨论|返回|生成)[^，,。；;\n]*','',text)
    for clause in re.split(r'[，,。；;\n]+',text):
        if re.search(r'(?:只(?:需要|需|要)?|仅(?:需要|需|要)?)\s*(?:解释|讨论|提供方案|给出方案|输出方案|生成方案|分析|说明)',clause):return False
        m=re.search(r'(?:先不要|暂不|不要|不必|无需|禁止|不需要|不允许|先不)\s*(?:实际)?(?:执行|运行|建模|构建|生成|创建)',clause)
        if m:
            remaining=clause[m.end():].strip()
            if not re.match(r'(?:能量)?弛豫|(?:分子动力学|MD)模拟|优化|最小化',remaining,re.I):return False
    return True

def scene(task):
    result=[];root=task.get('previous_project')
    if not root:return result
    p=Path(root)
    execution=p/'ai-execution.json'
    if not execution.is_file():return result
    try:
        if not json.loads(execution.read_text(encoding='utf-8')).get('success'):return result
        if (p/'structure-state.json').is_file():
            from structure_state import load
            _,meta=load(p)
            return [{'id':'current_model','file':meta['file'],'summary':{'count':meta['count']},'components':meta['components'],'snapshot_sha256':meta['snapshot_sha256'],'object_registry':meta.get('object_registry',{})}]
        recipe=p/'model-project.json'
        data=json.loads((recipe if recipe.is_file() else p/'command-execution.json').read_text(encoding='utf-8'))
        done=[s for s in data['steps'] if s.get('status')=='done' and s.get('output') and (p/s['output']).is_file()]
        if done:
            from structure_state import commit
            commit(p,done[-1]['output'])
            last=done[-1];result.append({'id':'current_model','route':data.get('model','commands'),'file':last['output'],'summary':last.get('summary',{}),'parameters':{s['key']:s.get('params',{}) for s in done}})
    except (OSError,ValueError,KeyError):pass
    return result

def interpret(task,session,model,project):
    evidence=scene(task)
    memory=task.get('task_state') or {}
    context={'query':task['query'],'scene':evidence,'memory':memory,'recent_dialogue':task.get('conversation',[])[-6:]}
    catalog=project/'tool-catalog.json'
    if catalog.is_file():context['installed_tools']=json.loads(catalog.read_text(encoding='utf-8'))
    routing='通用受限程序支持ase_crystal任意合法元素的fcc/bcc/diamond/hcp/sc晶体、ase_nanotube碳管、crop_region球柱盒裁剪、place_relative按对象定位、clean_overlap跨对象清理。此类自由组合选tools。另返回workflow选择执行路线：tools支持pymatgen晶体/晶面薄板/共格界面，atomman FCC位错独立组件/单空位，Atomsk单元素块体，ASE编辑与组件拼接，LAMMPS非周期波形及纯Cu弛豫，可以多步骤混用。Fe/Cu双相Voronoi多晶嵌碳管由polycrystal_cnt工具完整构建，选tools；其他多晶Voronoi、晶界、复杂Atomsk切割等未被上述适配器覆盖的新建任务选legacy。对现有结构编辑优先tools。根据任务内容选择，不要求操作者说出工具名称。'
    instructions='你是本机软件中的规划器，结构化计划由软件执行器运行，不需要你直接执行代码。不得因语言模型本身没有工具而把执行请求改为咨询，也不得模拟结果。否定局部操作（不要弛豫、不要只提供方案）不等于禁止建模。只有用户要求不执行或明确咨询才用discuss；执行能力以installed_tools为准。'
    messages=[{'role':'system','content':SYSTEM+'\n'+routing+'\n'+instructions},{'role':'user','content':json.dumps(context,ensure_ascii=False)}]
    for attempt in range(2):
        try:
            intent=chat(model,messages,SCHEMA,session,max_tokens=1800 if not attempt else 2800)
            import jsonschema
            jsonschema.validate(intent,SCHEMA)
            if explicit_creation(task['query']):
                intent.update(action='create',targets=[],reply='')
            if evidence and intent['action']=='create' and re.search(r'(?:保留|保持).{0,40}(?:当前|现有|原有|已有)',task['query']):
                intent.update(action='add',workflow='tools',reply='')
            allowed={name for x in evidence for name in x.get('object_registry',{})}|{x['id'] for x in evidence}|{c['id'] for x in evidence for c in x.get('components',[])}
            if set(intent['targets'])-allowed:raise ValueError('引用未知对象；targets只能使用这些已存在对象：'+', '.join(sorted(allowed)))
            if intent['action'] in ['modify','add','remove','export'] and not evidence:raise ValueError('当前没有经过执行检查的结构，不能假定对象已经存在')
            if intent['action'] in ['discuss','compare','undo']:intent['defaults']=[]
            break
        except (ValueError,KeyError) as e:
            if attempt:raise
            messages.append({'role':'user','content':'修正输出，保持简短：'+str(e)})
    state={'revision':int(memory.get('revision',0))+1,'intent':intent,'scene':evidence,'status':'interpreted_not_executed'}
    (project/'task-state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
    return state

