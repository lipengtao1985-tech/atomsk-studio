"""Source-bound task graph, compiled once and shared by execution and acceptance.

The model interprets language, never runs code. Every clause has a disposition;
every action retains its source clauses. Existing adapter/scene validators still
apply after compilation. This is not a scientific completeness proof.
"""
import copy
import json
import math
import re
from pathlib import Path


class IntentError(ValueError):
    pass


def fragments(query):
    return [part.strip() for part in re.split(r'[。；;\n]+', query) if part.strip()]

def main_clause(text):
    text=re.sub(r'^\s*(?:\d+[.、)]|[-•])\s*','',text)
    return re.sub(r'^(?:在)?(?:旋转|平移|裁剪|创建|构建|生成|建立)(?:完成)?后[，,]\s*','',text)


def imperative(text):
    """Conservative syntax guard independent of the model's dispositions."""
    text = main_clause(text)
    if re.match(r'^(?:此后|之后|随后|接下来)?\s*(?:不再|不允许)',text):return False
    if re.search(r'(?:保留|删除)半径|定位到',text):return True
    # A temporal construction clause sets the scope of a preservation rule;
    # it does not request another constructor. Keep mixed active edits visible.
    temporal=re.match(r'^(?:在)?(?:创建|构建|生成|建立|旋转|平移|裁剪).{0,60}?(?:时|期间|过程中)[，,]\s*(.*)$',text)
    if temporal and re.match(r'^(?:保留|保持|不得|不要|不能)',temporal[1]):
        tail=temporal[1]
        if not re.search(r'(?:再|另|仅|只)(?:将|把)|新增|添加',tail):return False
    if re.match(r'^(?:保留|保持)',text) and re.search(r'(?:仅|只)(?:将|把)|新增|添加|沿.{0,16}平移',text):return True
    if re.match(r'^(?:检查|核对|验证|报告|确认|若|如果|发生错误|最终|注意|不得|不要|禁止|不能|不做|不重新|优先检索|每步保存|未指定|缺省|保留(?:已经|现有|已有|全部)|保持)', text):
        return False
    if re.match(r'^(?:请实际构建|请构建|请生成|请新建)', text) and re.search(r'完成|以下|按|步骤|模型', text):
        return False  # Task title; specific implementation follows.
    if re.search(r'创建|建立|生成|新建|构建',text):return True
    return bool(re.search(r'(?:使用\s*[A-Za-z]+\s*)?(?:独立)?(?:创建|生成|建立)\s*(?:名称|名为|FCC|BCC|diamond|hcp|sc|[A-Z][a-z]?\b|晶体|晶胞|纳米|一根)|(?:挖出|挖掉|挖孔|裁剪成|仅保留半径|保留距|删除距|放置|放在|放到|平移|旋转|导出)|(?:删除.{0,10}(?:单个|一个|1个)原子)', text, re.I))


def candidate_ops(query, schema):
    """Shrink grammar by capabilities, not material names or a fixed template."""
    rules = {
        'ase_crystal': r'晶|fcc|bcc|diamond|hcp|单晶|块体',
        'ase_nanotube': r'碳管|纳米管|nanotube',
        'atomsk_bulk': r'atomsk|创建|构建|生成|新建|建立', 'pmg_bulk': r'pymatgen|默认',
        'pmg_slab': r'pymatgen|薄板|晶面|表面', 'pmg_interface': r'共格|相干|界面|pymatgen',
        'am_dislocation': r'位错|dislocation', 'am_vacancy': r'空位|vacancy|删除.{0,10}(?:一个|1个|单个).{0,6}原子',
        'polycrystal_cnt': r'(?:双相|多晶).*(?:碳管|纳米管)|(?:碳管|纳米管).*(?:双相|多晶)',
        'crop_region': r'球|柱|孔|裁剪|切割|切出|挖|环|保留距|删除距',
        'place_relative': r'上方|下方|旁边|放置|放在|放到|间距|定位|[+-][xyz]\s*侧',
        'clean_overlap': r'清理|去除重叠|删除重叠', 'translate': r'平移|移动|translate',
        'rotate': r'旋转|rotate', 'substitute': r'替换|置换|substitute',
        'remove': r'删除.{0,10}(?:组件|对象)|移除', 'delete_sphere': r'球形孔|球孔',
        'repeat': r'扩胞|复制|重复', 'wave': r'波纹|正弦|sin\s*\(',
        'relax': r'弛豫|relax', 'export': r'导出|输出|xyz|lammps.*data',
    }
    branches = schema['properties']['operations']['items']['oneOf']
    return [b for b in branches if re.search(rules.get(b['properties']['op']['const'], r'(?!)'), query, re.I | re.S)]


def demanded_families(text):
    """Citing an action clause is not enough: the graph must execute its family."""
    from material_operations import BUILDERS
    from requirement_batches import vacancy_intent
    text=main_clause(text)
    if not imperative(text):return []
    families=[]
    if re.search(r'(?:独立)?(?:创建|生成|建立|新建|构建)',text):families.append(set(BUILDERS))
    if re.search(r'挖出|挖掉|挖孔|裁剪成|仅保留半径|保留距|删除距|保留半径|删除半径|球形孔|圆柱孔',text):families.append({'crop_region','delete_sphere','polycrystal_cnt'})
    if re.search(r'放置|放在|放到|移到|定位到',text):families.append({'place_relative'})
    if re.search(r'平移|translate',text,re.I):families.append({'translate'})
    if re.search(r'旋转|rotate',text,re.I):families.append({'rotate'})
    if re.search(r'导出|输出.*(?:XYZ|data)|export',text,re.I):families.append({'export'})
    if vacancy_intent(text):families.append({'am_vacancy'})
    return families


def graph_schema(query, clauses):
    from tool_planner import SCHEMA
    branches = copy.deepcopy(candidate_ops(query, SCHEMA))
    # Export is harmless but never stands in for a missing constructor.
    if not branches:
        branches = copy.deepcopy(SCHEMA['properties']['operations']['items']['oneOf'])
    sources = {'type': 'array', 'items': {'type': 'integer', 'minimum': 0, 'maximum': len(clauses)-1}, 'minItems': 1, 'maxItems': len(clauses), 'uniqueItems': True}
    for branch in branches:
        branch['properties']['source_indices'] = sources
        branch['required'].append('source_indices')
    return {'type': 'object', 'properties': {
        'summary': {'type': 'string', 'maxLength': 600},
        'actions': {'type': 'array', 'items': {'oneOf': branches}, 'maxItems': 32},
        'clauses': {'type': 'array', 'minItems': len(clauses), 'maxItems': len(clauses), 'items': {'type': 'object', 'properties': {
            'source_index': {'type': 'integer', 'minimum': 0, 'maximum': len(clauses)-1},
            'role': {'enum': ['action', 'check', 'context', 'unsupported']},
        }, 'required': ['source_index', 'role'], 'additionalProperties': False}},
        'unsupported': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'source_index': {'type': 'integer', 'minimum': 0, 'maximum': len(clauses)-1},
            'reason': {'type': 'string', 'minLength': 1, 'maxLength': 240},
        }, 'required': ['source_index', 'reason'], 'additionalProperties': False}, 'maxItems': 20},
    }, 'required': ['summary', 'actions', 'clauses', 'unsupported'], 'additionalProperties': False}


def _numbers(value):
    if isinstance(value, bool):
        return []
    if isinstance(value, (int, float)):
        return [value]
    if isinstance(value, list):
        return [n for v in value for n in _numbers(v)]
    return []


def validate_graph(graph, clauses, meta):
    """Independent source/coverage checks; no partial graph is accepted."""
    from material_operations import BUILDERS
    from region_contracts import validate as validate_regions
    validate_regions(graph,clauses)
    from model_objects import resolve
    from tool_planner import validate, require_executable_structure, validate_requested_steps
    if graph['unsupported']:
        raise IntentError('当前适配器无法表达的要求：' + '; '.join(clauses[x['source_index']]+' — '+x['reason'] for x in graph['unsupported']))
    dispositions = graph['clauses']
    if len(dispositions) != len(clauses) or {x['source_index'] for x in dispositions} != set(range(len(clauses))):
        raise IntentError('原文覆盖不完整或片段重复，不能省略要求')
    covered = {i for action in graph['actions'] for i in action['source_indices']}
    roles={x['source_index']:x['role'] for x in dispositions}
    for item in dispositions:
        i = item['source_index']
        if item['role']=='unsupported':
            raise IntentError('未支持的要求必须明确列出：'+clauses[i])
        if item['role']=='action' and i not in covered:
            raise IntentError('标记为动作的原文未生成操作：'+clauses[i])
        if imperative(clauses[i]) and (item['role']!='action' or i not in covered):
            raise IntentError('不能把明确的建模动作归入说明或检查：'+clauses[i])
        for family in demanded_families(clauses[i]):
            if not any(i in action['source_indices'] and action['op'] in family for action in graph['actions']):
                raise IntentError('引用原文不能替代执行：此片段缺少对应动作 '+str(sorted(family))+'：'+clauses[i])
    plan = {'summary': graph['summary'], 'operations': []}
    requirements = []
    for action_index, action in enumerate(graph['actions']):
        op = action['op']; indices = action['source_indices']
        quote = '；'.join(clauses[i] for i in indices)
        if not any(roles[i]=='action' for i in indices):
            raise IntentError('操作必须引用至少一个动作片段，不能把检查或说明变成操作：'+quote)
        positive='；'.join(clauses[i] for i in indices if roles[i]=='action' and not re.match(r'^(?:\d+[.、)]\s*)?(?:不要|不做|禁止|不得|不能|检查|报告|验证)',clauses[i]))
        authorizations={'translate':r'平移|移动|translate','rotate':r'旋转|rotate','relax':r'弛豫|最小化|relax','wave':r'波纹|正弦|sin','crop_region':r'球|柱|孔|环|裁剪|切割|半径|距.*轴','delete_sphere':r'球|孔','remove':r'删除|移除','substitute':r'替换|置换','place_relative':r'上方|下方|旁边|间距|放置|放在|放到|定位|侧','clean_overlap':r'清理|去除重叠|删除重叠'}
        if op in authorizations and not re.search(authorizations[op],positive,re.I):
            raise IntentError('操作缺少正向动作依据：'+op+'；'+quote)
        # A correct object reference is not evidence for an unrelated operation.
        from requirement_batches import vacancy_intent
        if op=='am_vacancy' and not any(vacancy_intent(clauses[i]) for i in indices):
            raise IntentError('空位操作没有原文依据；创建晶体不能变成 am_vacancy：'+quote)
        if op in BUILDERS and not re.search(r'创建|生成|建立|构建|新建|create|build', quote, re.I):
            raise IntentError('创建动作缺少对应原文：'+quote)
        if op in BUILDERS and re.search(r'使用\s*ASE\s*(?:独立)?创建',quote,re.I) and op not in ('ase_crystal','ase_nanotube'):
            raise IntentError('原文明确指定 ASE 创建，不能替换为其他创建器')
        if op=='export':
            format_word = 'xyz' if action['params']['format']=='xyz' else 'lammps'
            if format_word not in quote.lower() or not re.search(r'导出|输出|export', quote, re.I):
                raise IntentError('导出格式必须引用实际要求：'+quote)
        p=action['params']
        if 'center' in p and re.search(r'自身|包围盒|几何中心|固定中心|同一中心', quote):
            raise IntentError('自身中心必须引用真实结构，不能输出猜测的 center 坐标')
        if 'center_from_step' in p:
            prior=p['center_from_step']
            if not 0<=prior<action_index or not re.search(r'记录|固定|同一|裁剪前', quote):
                raise IntentError('固定中心必须引用之前步骤及记录中心的原文')
        clean=re.sub(r'(?m)^\s*\d+[.、)]\s*','',quote.replace('−','-'))
        numbers=[float(n) for n in re.findall(r'[+-]?\d+(?:\.\d+)?',clean)]
        for key,value in p.items():
            if key in ('center_from_step','side'):continue # structural references/directions
            for number in _numbers(value):
                if number==0 and key in ('vector','miller','film_miller'):continue
                if key=='repeat' and number==1 and re.search(r'不重复|不复制|默认|厚度方向', quote):continue
                options=list(numbers)
                if re.search(r'\bnm\b|纳米[，,。\s]|纳米$',quote,re.I):options += [10*n for n in numbers]
                if key=='radius' and '直径' in quote:options += [n/2 for n in options]
                if not any(math.isclose(number,n,rel_tol=1e-7,abs_tol=1e-9) for n in options):
                    raise IntentError(f'参数 {key}={number} 没有引用片段中的数值来源；可选默认参数应省略，不编造')
        compiled={k:copy.deepcopy(v) for k,v in action.items() if k!='source_indices'}
        plan['operations'].append(compiled)
        requirements.append(dict(kind='operation',source_index=indices[0],evidence_indices=indices,quote=quote,op=op,target=action['target'],params=copy.deepcopy(p),origin='semantic_task_graph'))
    require_executable_structure(plan,bool(meta.get('components')))
    resolved,_=resolve(plan,meta)
    # The resolver canonicalizes whole-structure exports for a single object.
    # Keep the immutable contract in the same scope as the executable plan.
    for i,(raw,actual) in enumerate(zip(plan['operations'],resolved['operations'])):
        if raw['op'] in ('export','repeat') and actual['target']=='all':
            raw['target']='all';requirements[i]['target']='all'
    validate(resolved)
    validate_requested_steps('。'.join(clauses),plan)
    for item in dispositions:
        if item['role'] in ('check','context'):
            i=item['source_index'];requirements.append(dict(kind='review',source_index=i,quote=clauses[i],op='',target='',params={},origin='semantic_task_graph',disposition=item['role']))
    return plan, requirements, []


def compile_intent(task, model, session, project, meta):
    from ai_planner import chat
    from material_operations import RULES
    import jsonschema
    import requests
    project=Path(project);clauses=fragments(task['query'])
    if not clauses:raise IntentError('任务为空')
    if len(clauses)>120:raise IntentError('单轮最多 120 个原文片段，请由任务调度分阶段执行')
    if session is None:
        session=requests.Session();session.trust_env=False
    schema=graph_schema(task['query'],clauses)
    allowed=[b['properties']['op']['const'] for b in schema['properties']['actions']['items']['oneOf']]
    related=[]
    try:
        from experience_store import related as related_experience
        related=related_experience(task['query'],limit=2)
    except (ImportError,OSError,ValueError):pass
    from learned_knowledge import retrieve as learned_retrieve
    notes=learned_retrieve(task['query'],limit=2)
    from component_planner import prepare,bind_routes,context as component_context
    blueprint=prepare(task,meta,model,session,project,clauses,chat)
    prompt='''将整个建模要求理解为一个有顺序、有稳定对象身份的任务图。只返回 JSON，不执行代码。不要机械按句拆成独立模型。
先通读全部原文：标题中的英文名称属于后续组件，代词（该晶体、基底、铜环）须联系上下文解析为同一名称。每个组件只创建一次；已有结构只继续修改。
actions 使用受限适配器。每项 action 的 source_indices 引用支持其参数、对象、边界及依赖的所有原文片段。clauses 必须覆盖每个片段恰好一次：action 表示有执行动作且必须关联 actions；check 是结果验收；context 是标题、说明、默认约定、保留条件；真正无法表达的明确动作列 unsupported 并解释，不能伪装为 check。
构建顺序必须与要求一致。创建 target=new 并给 name；后续 target/reference 使用同一 name 或已存在唯一组件名。不要猜 component_N。多个同元素组件必须不同名。不要把创建晶体变成空位。检查/报告中提到原子删除不等于要求删除原子。
数值仅用 source_indices 中有来源的值；Å 不换算为米，nm 换为 Å，直径除以2。没有给数值的可选参数省略，让适配器用已验证默认值；不要编造 center=[0,0,0]。普通自身中心省略 center；连续裁剪共用固定中心时，两次 crop_region 都设置 center_from_step 为该对象裁剪前创建 action 的零起始序号，并引用记录中心的原文。中心不是盒子原点。
首次创建建立结构；后续创建会添加并保留旧对象。place_relative 会整体移动目标使横向中心对齐并设置实际表面间距，不需要另加补偿平移；只有另行要求平移时才 translate。export 输出全结构。不得遗漏导出格式。只做几何时不能添加 relax。
无需模拟执行结果，不声明完成。原文若是同一创建器的多个参数句，合成一个创建动作。保持简洁。'''
    payload={'source_fragments':[{'source_index':i,'text':t} for i,t in enumerate(clauses)],'scene':meta.get('components',[]),'object_registry':meta.get('object_registry',{}),'recent_dialogue_for_object_resolution_only':[x for x in task.get('conversation',[])[-2:] if x.get('content')!=task['query']],'available_operations':allowed,'related_verified_experiences_advisory_only':related,'official_notes_advisory_only':notes}
    payload.pop('related_verified_experiences_advisory_only');payload.pop('official_notes_advisory_only')
    messages=[{'role':'system','content':prompt+'\n'+RULES},{'role':'user','content':json.dumps(payload,ensure_ascii=False)}]
    messages.append({'role':'user','content':'先分别规划下列实体组件：参考每个组件检索到的例子，说明如何从基础结构得到完整目标（局部特征不能遗漏）。再安排界面加工、定位、组合及后续修改。保持原文规定的先后顺序。复用已有组件，不能重建。组件名必须与分解方案一致。feature_sources对应原文局部目标，以原文为准；不同组件未要求共心时各自使用自身中心：'+json.dumps(component_context(blueprint),ensure_ascii=False)})
    if task.get('planning_feedback'):messages.append({'role':'user','content':'此前编译检查错误，须修正：'+task['planning_feedback']})
    traces=[]
    for attempt in range(2):
        graph=None
        try:
            print(f'整体理解任务、绑定对象和来源，第 {attempt+1}/2 轮…',flush=True)
            from intent_slots import generate_graph
            graph=generate_graph(model,messages,allowed,clauses,session,project,attempt,chat,blueprint)
            (project/f'intent-graph-draft-{attempt}.json').write_text(json.dumps(graph,ensure_ascii=False,indent=2),encoding='utf8')
            jsonschema.validate(graph,schema)
            compiled=validate_graph(graph,clauses,meta)
            bind_routes(graph,blueprint,project)
            traces.append({'attempt':attempt,'passed':True,'actions':len(graph['actions']),'source_clauses':len(clauses)})
            (project/'intent-graph.json').write_text(json.dumps({'version':1,'model':model,'graph':graph,'sources':clauses,'trace':traces},ensure_ascii=False,indent=2),encoding='utf8')
            return compiled
        except (ValueError,jsonschema.ValidationError) as error:
            message=getattr(error,'message',str(error))[:1800]
            traces.append({'attempt':attempt,'passed':False,'error':message})
            (project/'intent-graph-trace.json').write_text(json.dumps(traces,ensure_ascii=False,indent=2),encoding='utf8')
            if attempt:raise IntentError('整体任务理解修正后仍未通过校验：'+message) from None
            if graph is not None:messages.append({'role':'assistant','content':json.dumps(graph,ensure_ascii=False)})
            messages.append({'role':'user','content':'程序检查发现以下具体问题，请修正原任务图并保留其他要求，不重新猜测、不删掉失败要求：'+message})
    raise AssertionError('unreachable')
