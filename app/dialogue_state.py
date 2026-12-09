"""Carry explicit user answers across planning passes; never infer them from assistant text."""
import copy,re

def collect(task):
    state=copy.deepcopy(task.get('confirmed_constraints') or {})
    messages=[m['content'] for m in task.get('conversation',[]) if m.get('role')=='user']
    messages.append(task['query'])
    for text in messages:
        for clause in re.split(r'[，,。；;\n]',text):
            if any(w in clause for w in ['盒','尺寸','边长']):
                dims=re.search(r'(\d+(?:\.\d+)?)\s*[x×*]\s*(\d+(?:\.\d+)?)\s*[x×*]\s*(\d+(?:\.\d+)?)(?:\s*(nm|纳米|Å|埃))?',clause,re.I)
                if dims:
                    factor=10 if (dims[4] or '').lower() in ['nm','纳米'] else 1
                    state['box']={'value_A':[float(dims[i])*factor for i in [1,2,3]],'source':clause,'default':False}
                elif re.search(r'(采用|使用|按|用).{0,6}默认',clause):
                    state['box']={'value_A':[60.,60.,60.],'source':clause,'default':True,'reference':'model_recipes.py BOX (built-in example)'}
            if any(w in clause for w in ['晶向','取向']):
                if re.search(r'无.{0,3}(特定|特殊)要求|没有.{0,3}要求|不限',clause):
                    state['orientation']={'value':'无特定相对晶向要求；保持组件原有晶向，无需额外旋转','source':clause}
                elif any(w in clause for w in ['指定','改为','要求','必须']):
                    state.pop('orientation',None)
        # The UI writes the exact chosen method into the user's conversation.
        for id,method in re.findall(r'^([A-Za-z][\w-]*)[：:]\s*(.+)$',text,re.M):
            state.setdefault('interface_methods',{})[id]=method.strip()
    return state

def resolved_text(state):
    parts=[]
    if state.get('box'):
        b=state['box'];parts.append('模拟盒尺寸已确认：'+'×'.join(f'{x:g}' for x in b['value_A'])+' Å；依据：'+b['source'])
    if state.get('orientation'):parts.append('相对晶向已确认：'+state['orientation']['value']+'；依据：'+state['orientation']['source'])
    for id,method in state.get('interface_methods',{}).items():parts.append('此前操作者已选界面方法 '+id+'：'+method+'。组件和界面目标未改变时沿用该方法原文，不再要求选择。')
    return '\n'.join(parts)

def filter_questions(questions,state,interfaces_complete=False):
    kept=[]
    for q in questions:
        box_question=('盒' in q and any(w in q for w in ['尺寸','大小','边长']))
        orientation_question=any(w in q for w in ['晶向','取向','随机旋转'])
        choice_question=('界面' in q and ('A/B/C' in q or 'A / B / C' in q))
        # Mixed questions still need review if they introduce another unresolved quantity.
        unresolved_text=re.sub(r'半径\s*(?:已确认为|为|是|=)\s*\d+(?:\.\d+)?\s*(?:nm|纳米|Å|埃)', '', q)
        extra=any(w in unresolved_text for w in ['半径','化学式','去重阈值','间距'])
        covered=((not box_question or bool(state.get('box'))) and
                 (not orientation_question or bool(state.get('orientation'))) and
                 (not choice_question or interfaces_complete))
        if not extra and covered and (box_question or orientation_question or choice_question):continue
        if q not in kept:kept.append(q)
    return kept

def restore_methods(analysis,accepted,state):
    for interface in analysis['interfaces']:
        if interface['id'] in accepted:continue
        method=state.get('interface_methods',{}).get(interface['id'])
        if not method:continue
        matches=[key for key,option in interface['options'].items() if option['method'].strip()==method]
        if len(matches)==1:accepted[interface['id']]={'choice':matches[0],'method':method}
    return accepted

def validate_confirmed(plan,state):
    """Reject a generated polycrystal box that contradicts a confirmed size."""
    if not state.get('box'):return
    expected=state['box']['value_A']
    files={f['name']:f['text'] for f in plan.get('files',[])}
    for command in plan.get('commands',[]):
        args=command['argv']
        if args[:1]!=['--polycrystal'] or len(args)<3:continue
        content=files.get(args[2],'')
        match=re.search(r'^\s*box\s+(\S+)\s+(\S+)\s+(\S+)',content,re.M|re.I)
        if not match:continue  # Normal command/file validation owns missing data.
        try:actual=[float(match[i]) for i in [1,2,3]]
        except ValueError:raise ValueError('请将已确认模拟盒写为明确的 Å 数值：'+str(expected))
        if any(abs(a-b)>1e-6 for a,b in zip(actual,expected)):
            raise ValueError('多晶盒尺寸与已确认回复不一致：应为 '+str(expected)+' Å，实际 '+str(actual)+'；请仅修正节点参数文件。')
