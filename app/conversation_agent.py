"""Bounded local conversation router; never executes model-produced code."""
import json,sys,requests
from pathlib import Path
from ollama_service import tags
from ai_planner import chat

def respond(task):
    session=requests.Session();session.trust_env=False
    available=tags(session);model=task.get('model','qwen3.5:9b')
    if model not in [m['name'] for m in available]:raise ValueError('所选本地模型尚不可用：'+model)
    schema={'type':'object','properties':{'action':{'type':'string','enum':['discuss','build']},'reply':{'type':'string'}},'required':['action','reply'],'additionalProperties':False}
    return chat(model,[{'role':'system','content':'你是 Atomsk 建模协作助手。理解用户当前意图，输出 action 和 reply。用户要求创建、修改、继续执行模型时 action=build，reply 简短解释准备做什么，不声称已经完成。用户咨询原理、比较方法、问进度或要求先讨论时 action=discuss，reply 直接回答，提供有依据的建议，不执行建模。不能声称已运行工具或已经查到文件。缺省参数可由后续官方例子规划器选择，不反复询问。历史是上下文，最新请求优先。'}, {'role':'user','content':json.dumps(task,ensure_ascii=False)}],schema,session,max_tokens=1000)

if __name__=='__main__':
    task=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    result=respond(task)
    Path(sys.argv[2]).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
