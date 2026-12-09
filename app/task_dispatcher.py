import json,sys,requests
from pathlib import Path
from ollama_service import tags
from task_understanding import interpret

def generate(task,project):
    from importlib.util import find_spec
    from paths import ENGINE,BASE
    from material_runtime import python_path,capabilities
    materials=capabilities()
    catalog={'Atomsk':{'available':ENGINE.is_file(),'role':'新建晶体、缺陷、独立新增组件'},'ASE':{'available':find_spec('ase') is not None,'role':'基于完整结构的组件平移、旋转、元素替换、删除、扩胞、导出'},'LAMMPS':{'available':find_spec('lammps') is not None,'role':'新增组件合并；已验证的非周期波形与纯Cu弛豫'},'pymatgen':{'available':False,'role':'尚未接入'},'atomman':{'available':False,'role':'尚未接入'}}
    catalog['pymatgen']={'available':materials['pymatgen'],'role':'晶体、指定晶面表面、共格界面匹配；隔离环境'}
    catalog['atomman']={'available':materials['atomman'],'role':'FCC位错独立组件、指定组件单空位；隔离环境'}
    catalog['polycrystal_cnt']={'available':find_spec('ase') is not None,'role':'Fe/Cu双相Voronoi多晶与单壁碳管嵌入、金属清理、晶格验收，有限非周期'}
    (project/'tool-catalog.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
    s=requests.Session();s.trust_env=False;model=task.get('model','qwen3.5:9b')
    if model not in [x['name'] for x in tags(s)]:raise ValueError('模型不可用')
    print('理解当前任务、对象与保留条件…',flush=True)
    state=interpret(task,s,model,project);intent=state['intent']
    if intent['action'] in ['discuss','compare','undo']:
        result={'assistant_action':intent['action'],'reply':intent['reply'],'task_state':state}
        (project/'ai-plan.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return result
    # Route specialized constructors and mixed recipes into the same transaction runner.
    specialized=any(word in task['query'].lower() for word in ['相对定位','空心','裁剪','圆柱孔','纳米线','纳米管','碳纳米管','双相','pymatgen','atomman','混合调用','联合调用','共格','晶格匹配','异质界面','指定晶面','切表面','空位'])
    if intent['action'] in ['modify','remove','export'] or specialized or intent.get('workflow')=='tools':
        from tool_planner import generate as edit
        print('选择工具、解析步骤依赖并规划结构构建/修改…',flush=True)
        result=edit(task,state,s,model,project)
        (project/'tool-selection.json').write_text(json.dumps(result['tools'],ensure_ascii=False,indent=2),encoding='utf-8')
        (project/'ai-plan.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return result
    from modeling_methods import retrieve
    methods=retrieve(task['query'])
    (project/'modeling-methods.json').write_text(json.dumps(methods,ensure_ascii=False,indent=2),encoding='utf-8')
    enriched=dict(task);enriched['modeling_methods']=methods;enriched['query']=task['query']+ '\n任务解释：'+intent['request']+'\n必须保留：'+'；'.join(intent['preserve'])+'\n采用默认解释：'+'；'.join(intent['defaults']);enriched['task_state']=state
    incremental=None
    if intent['action']=='add':
        from ai_planner import chat
        import hashlib
        schema={'type':'object','properties':{'new_request':{'type':'string'},'axis':{'type':'string','enum':['x','y','z']},'side':{'type':'integer','enum':[-1,1]},'gap_A':{'type':'number','minimum':0,'maximum':10000}},'required':['new_request','axis','side','gap_A'],'additionalProperties':False}
        placement=chat(model,[{'role':'system','content':'提取新增组件单独的建模要求new_request，不包含旧组件，不合并。必须保留新增组件的材料、形状、尺寸；缺省用例子默认。另提取放置轴、方向和表面间距Å。上方+z，下方-z，旁边默认+x；未给间距默认10Å。只输出JSON。'},{'role':'user','content':task['query']}],schema,s,max_tokens=800)
        import jsonschema
        jsonschema.validate(placement,schema)
        source=Path(task['previous_project'])/state['scene'][0]['file']
        incremental=dict(placement,source=str(source),sha256=hashlib.sha256(source.read_bytes()).hexdigest())
        (project/'incremental.json').write_text(json.dumps(incremental,ensure_ascii=False,indent=2),encoding='utf-8')
        enriched['query']=placement['new_request'];enriched['previous_plan']=None;enriched['task_state']={};enriched['execution_feedback']=[]
        from example_planner import generate as build
    elif intent['action']=='remove':
        # Multi-component requests require the unrestricted validated command route.
        from command_plan import generate as build
        enriched['query']+='\n自动选择可由Atomsk完成的界面方案和缺省参数，先输出完整几何模型。原有组件参数：'+json.dumps(state['scene'],ensure_ascii=False)
        enriched['autonomous_interfaces']=True
    else:
        from example_planner import generate as build
    from joint_planner import choose
    joint=choose(enriched['query'],model,s)
    if joint:
        (project/'lammps-job.json').write_text(json.dumps(joint,ensure_ascii=False,indent=2),encoding='utf-8')
        enriched['query']=joint['base_request']
    result=build(enriched,project);result['task_state']=state
    if joint:
        result['lammps']=joint
        result['plan']['summary']+='\n联合执行：Atomsk构建基础结构 → LAMMPS '+joint['template']+' → 验收与显示。'
        result['plan']['assumptions'].append('LAMMPS模板参数：'+json.dumps({k:v for k,v in joint.items() if k!='base_request'},ensure_ascii=False))
    if incremental:result['incremental']=incremental
    selected=['Atomsk']+(['LAMMPS'] if joint or incremental else [])
    (project/'tool-selection.json').write_text(json.dumps({'engines':selected,'reason':'创建基础结构并按需执行已验证的联合操作'},ensure_ascii=False,indent=2),encoding='utf-8')
    (project/'ai-plan.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return result
if __name__=='__main__':
    try:generate(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')),Path(sys.argv[1]).parent)
    except Exception as e:print('ERROR: '+str(e),flush=True);sys.exit(1)
