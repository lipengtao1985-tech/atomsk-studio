"""Select a concrete local example, fill parameters, validate, then execute its tested stages."""
import json,sys,requests
from pathlib import Path
from model_recipes import BY_ID,new_steps
from ai_planner import chat as model_chat,schema_for,knowledge,normalize_inactive,validate_plan,validate_request
from ollama_service import tags

def chat(model,messages,schema,session,**kwargs):
    try:return model_chat(model,messages,schema,session,**kwargs)
    except ValueError as e:
        if '截断' not in str(e):raise
        # One bounded retry; preserve request, shorten prose, increase output budget.
        options=dict(kwargs);options['max_tokens']=min(5000,options.get('max_tokens',2500)*2)
        return model_chat(model,messages+[{'role':'user','content':'上次输出长度超限。只给紧凑JSON，理由一句话，不重复历史，不输出思考过程。'}],schema,session,**options)

POLICY='''你是实例驱动的 Atomsk 建模助手。用户已授权先构建合理的第一版：未指定尺寸、晶向、半径、晶粒数、格式时直接采用所选例子的默认值，写入 assumptions，不询问是否采用默认值。明确给定的要求必须保留。根据材料采用合理的晶格类型和晶格常数，声明示例近似值，不能声称已做能量弛豫。仅输出可由例子真实实现的几何模型。普通缺省参数不得放 questions；只有例子不能表达核心结构或明确要求互相矛盾时才报告具体限制。后续修改沿用 previous_plan 中未要求改变的参数。输出 steps 的参数，不输出任意代码。'''

def generate(task,project):
    model=task.get('model','qwen3.5:9b');s=requests.Session();s.trust_env=False
    if model not in [m['name'] for m in tags(s)]:raise ValueError('本地模型不可用')
    menu=[{'id':k,'title':v['title'],'summary':v['summary']} for k,v in BY_ID.items()]
    schema={'type':'object','properties':{'route':{'type':'string','enum':list(BY_ID)},'reason':{'type':'string','maxLength':100}},'required':['route','reason'],'additionalProperties':False}
    context={k:task.get(k) for k in ['query','previous_plan','execution_feedback','task_state','modeling_methods']}
    if context.get('previous_plan'):context['previous_plan']={k:v for k,v in context['previous_plan'].items() if k not in ['summary','decomposition','assumptions']}
    print('本地模型正在匹配最接近的实例…',flush=True)
    selected=chat(model,[{'role':'system','content':POLICY+'从 examples 中选择最接近的现成实例，优先专用例子，组合结构才选择 five_step。'},{'role':'user','content':json.dumps({'context':context,'examples':menu},ensure_ascii=False)}],schema,s,max_tokens=900)
    route=selected['route'];defaults={x['key']:x['params'] for x in new_steps(route)};docs=knowledge(route)
    (project/'ai-example.json').write_text(json.dumps({'selection':selected,'defaults':defaults,'sources':docs},ensure_ascii=False,indent=2),encoding='utf-8')
    from repair_knowledge import POLICY as REPAIR_POLICY,diagnosis
    messages=[{'role':'system','content':POLICY+'\n'+REPAIR_POLICY},{'role':'user','content':json.dumps({'context':context,'selected_example':BY_ID[route],'defaults':defaults,'manual':docs},ensure_ascii=False)}]
    for attempt in range(2):
        print('将需求代入实例参数，未指定项沿用实例…',flush=True)
        try:
            plan=chat(model,messages,schema_for(route,task['query']),s,max_tokens=3500 if not attempt else 4500);plan['route']=route
            (project/f'example-response-{attempt}.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
            removed=normalize_inactive(plan)
            (project/f'example-normalization-{attempt}.json').write_text(json.dumps({'inactive_fields_removed':removed},ensure_ascii=False),encoding='utf-8')
            validate_request(task['query'],plan);validate_plan(plan)
            if plan['questions']:raise ValueError('请自行采用默认参数完成；仅确实无法表达核心结构才报告失败：'+'；'.join(plan['questions']))
            break
        except (ValueError,KeyError,TypeError) as e:
            report=diagnosis(locals().get('plan',{'route':route}),e)
            (project/f'example-repair-{attempt}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            if attempt:raise
            messages.extend([{'role':'assistant','content':json.dumps(locals().get('plan',{}),ensure_ascii=False)},{'role':'user','content':'按诊断修复且不改变原要求：'+json.dumps(report,ensure_ascii=False)}])
    plan['summary']='参考实例：'+BY_ID[route]['title']+'。'+selected['reason']+'\n'+plan['summary']
    result={'plan':plan,'model':model,'status':'ready','example':selected}
    (project/'ai-plan.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result

if __name__=='__main__':
    try:generate(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')),Path(sys.argv[1]).parent)
    except Exception as e:print('ERROR: '+str(e),flush=True);sys.exit(1)
