"""Independent, source-grounded requirements and executable evidence checks."""
import json
import numpy as np

def filter_conditional_cleanup(items,fragments):
    """Reporting/conditional clauses do not authorize an extra deletion operation."""
    import re
    kept=[];repairs=[]
    for item in items:
        quote=fragments[item['source_index']]
        conditional=re.search(r'若清理|如果.{0,8}清理|如需清理|若需清理',quote)
        if item['op']=='clean_overlap' and conditional:
            repairs.append({'source_index':item['source_index'],'removed_operation':item,
                            'reason':'条件性清理及报告约束保留为待核对要求，不生成独立删除操作'})
        else:kept.append(item)
    items[:]=kept
    return repairs

def normalize_semantic_center(item, fragment):
    """Component-relative centers are computed from geometry, never fractional literals."""
    import re
    if item['op'] not in {'am_vacancy','rotate','crop_region','delete_sphere'}:
        return None
    if 'center' not in item['params'] or not re.search(r'中心|球心', fragment):
        return None
    # Preserve explicit coordinates and unusual center definitions for validation.
    number=r'[-+]?\d+(?:\.\d+)?'
    triple=number+r'\s*[,，]\s*'+number+r'\s*[,，]\s*'+number
    if re.search(triple,fragment) or re.search(r'分数|相对坐标|偏离|偏移|质心',fragment):
        return None
    old=item['params'].pop('center')
    return {'source_index':item['source_index'],'op':item['op'],'removed_center':old,
            'reason':'原文指定组件中心；由执行器按目标组件实际包围盒计算，center参数单位为Å，不是分数坐标'}

def extract(task,session,model,project,ops,params):
    from ai_planner import chat
    from literal_requirements import compile_literals
    literal=compile_literals(task['query'])
    if literal:
        (project/'requirements.json').write_text(json.dumps({'requirements':literal,'extractor_model':None,'method':'literal_compiler'},ensure_ascii=False,indent=2),encoding='utf-8')
        print('明确几何参数已由程序直接编译为验收条件。',flush=True)
        return literal
    extractor=model
    print('验收清单提取模型：'+extractor,flush=True)
    (project/'requirements-stage.json').write_text(json.dumps({'stage':'extracting','model':extractor}),encoding='utf-8')
    import re
    fragments=[part.strip() for part in re.split(r'[。；;\n]+',task['query']) if part.strip()]
    schema={'type':'object','properties':{'requirements':{'type':'array','maxItems':max(40,len(fragments)*4),'items':{'type':'object','properties':{'kind':{'type':'string','enum':['operation','review']},'source_index':{'type':'integer','minimum':0,'maximum':len(fragments)-1},'op':{'type':'string','enum':['']+ops},'target':{'type':'string'},'params':{'type':'object','properties':params,'additionalProperties':False}},'required':['kind','source_index','op','target','params'],'additionalProperties':False}}},'required':['requirements'],'additionalProperties':False}
    from material_operations import ALLOWED,BUILDERS
    from tool_planner import REQUIRED
    branches=[]
    common={'source_index':{'type':'integer','minimum':0,'maximum':len(fragments)-1},'target':{'type':'string'}}
    for name in ops:
        allowed=ALLOWED.get(name,REQUIRED[name]|({'center'} if name in ['rotate','delete_sphere'] else set()))
        branch_common=dict(common)
        if name in BUILDERS:branch_common['target']={'const':'new'}
        elif name in ['repeat','export','wave','relax']:branch_common['target']={'const':'all'}
        branches.append({'type':'object','properties':dict(branch_common,kind={'const':'operation'},op={'const':name},params={'type':'object','properties':{k:params[k] for k in allowed},'required':sorted(REQUIRED[name]),'additionalProperties':False}),'required':['kind','source_index','op','target','params'],'additionalProperties':False})
    schema['properties']['requirements']['items']={'oneOf':branches}
    schema['properties']['requirements']['minItems']=1
    system='''独立提取原子建模验收合同，不规划步骤，不根据已有计划改变用户要求。输出requirements。source_index必须选择对应原文片段的编号；op从提供的操作名选择；target使用用户命名对象或唯一元素名，创建用new，整体用all；params只写用户明确给出的参数，不猜默认值。把每项明确的创建、尺寸、旋转、平移、孔洞和导出分别列出。只输出可执行要求，kind必须是operation。无法自动验证的片段不要编造操作，程序会另行列为待核对。创建普通晶体用ase_crystal，球柱盒裁剪用crop_region，相对定位用place_relative，导出用export；明确指定其他工具时用相应操作。至少提取一项真正可执行要求。新晶体的重复数写入创建参数repeat，不另加repeat操作；只有用户要求对已有模型扩胞时才用repeat。球形裁剪必须提取radius与keep，不能遗漏。没有指定晶格常数时选择有默认材料参数的atomsk_bulk或pmg_bulk，不要编造ase_crystal的a。组件编号由程序分配，不凭空编造。'''
    RULES='字段约定：尺寸Å，角度度，晶胞数量repeat，球/柱radius，中心center，旋转angle/axis，平移vector，相对定位reference/axis/side/gap。ase_crystal用element/lattice/a/repeat；ase_nanotube用chirality/length；crop_region用shape/keep/radius或extent；pmg_interface创建基底与薄膜两个对象；polycrystal_cnt封装Fe/Cu双相多晶嵌碳管全部内部步骤，不把内部步骤另算成外部操作。不要把物理验证或显示要求臆造为执行器支持的操作。' 
    import jsonschema
    messages=[{'role':'system','content':system+'\n'+RULES},{'role':'user','content':json.dumps({'source_fragments':[{'source_index':i,'text':part} for i,part in enumerate(fragments)],'operations':ops},ensure_ascii=False)}]
    from requirement_batches import collect
    def batch_call(batch_messages,batch_schema,budget):
        return chat(extractor,batch_messages,batch_schema,session,keep='3m',max_tokens=budget,context_tokens=8192)
    conditional_repairs=[]
    def validate_batch(items):
        conditional_repairs.extend(filter_conditional_cleanup(items,fragments))
        for item in items:
            quote=fragments[item['source_index']]
            if item['op']=='am_vacancy' and not re.search(r'空位|删除.{0,12}(?:一个|1个|单个).{0,6}原子',quote):
                raise ValueError('am_vacancy必须引用明确要求删除单个原子或空位的本批次原文；厚度、晶体创建、验收描述不能编造空位操作。错误原文：'+quote)
    result={'requirements':collect(fragments,schema,system+'\n'+RULES,ops,batch_call,project/'requirement-batches',validate=validate_batch)}
    if not result['requirements']:raise ValueError('未提取任何可执行验收要求')
    jsonschema.validate(result,schema)
    repairs=list(conditional_repairs)
    for item in result['requirements']:
        item['quote']=fragments[item['source_index']]
        repair=normalize_semantic_center(item,item['quote'])
        if repair:repairs.append(repair)
        if item['kind']=='operation' and not item['op']:raise ValueError('验收条件缺少操作')
        evidence_indices={item['source_index']}
        numbers=[float(x) for x in re.findall(r'[-+]?\d+(?:\.\d+)?',item['quote'].replace('−','-'))]
        def numeric_values(v):
            if isinstance(v,bool):return []
            if isinstance(v,(int,float)):return [v]
            if isinstance(v,list):return [n for x in v for n in numeric_values(x)]
            return []
        for key,value in item['params'].items():
            for number in numeric_values(value):
                if number in [0,1,-1]:continue
                if not any(np.isclose(number,n) or ('nm' in item['quote'] or '纳米' in item['quote']) and np.isclose(number,10*n) for n in numbers):
                    supporting=[j for j,fragment in enumerate(fragments) if any(np.isclose(number,float(n)) or ('nm' in fragment or '纳米' in fragment) and np.isclose(number,10*float(n)) for n in re.findall(r'[-+]?\d+(?:\.\d+)?',fragment.replace('−','-')))]
                    if not supporting:raise ValueError('验收参数在原文中没有数值来源：'+key+'='+str(number))
                    evidence_indices.update(supporting)
        item['evidence_indices']=sorted(evidence_indices)
        item['quote']='；'.join(fragments[j] for j in sorted(evidence_indices))
    if not result['requirements']:raise ValueError('未提取任何验收要求')
    covered={r['source_index'] for r in result['requirements']}
    for i,fragment in enumerate(fragments):
        if i not in covered:result['requirements'].append(dict(kind='review',source_index=i,quote=fragment,op='',target='',params={}))
    result['extractor_model']=extractor
    result['parameter_repairs']=repairs
    if repairs:print(f'已自动纠正 {len(repairs)} 项验收提取错误；条件性要求保留待核对，组件中心按真实结构计算。',flush=True)
    (project/'requirements.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result['requirements']

def equal(a,b):
    if isinstance(a,(int,float,list)) and not isinstance(a,bool):
        try:return bool(np.shape(a)==np.shape(b) and np.allclose(a,b,atol=1e-8,rtol=1e-8))
        except (TypeError,ValueError):return a==b
    return a==b

def match(requirements,plan,registry):
    matches=[]
    for req in requirements:
        if req['kind']=='review':continue
        target=req['target'];names=registry.get(target,[target])
        if len(names)!=1:raise ValueError('验收对象不唯一：'+target)
        expected=dict(req['params'])
        if 'reference' in expected:
            references=registry.get(expected['reference'],[expected['reference']])
            if len(references)!=1:raise ValueError('参考对象不唯一')
            expected['reference']=references[0]
        candidates=[]
        for i,op in enumerate(plan['operations']):
            if op['op']!=req['op'] or op['target']!=names[0]:continue
            if all(key in op['params'] and equal(value,op['params'][key]) for key,value in expected.items()):candidates.append(i)
        if not candidates:raise ValueError('计划未满足原文要求：'+req['quote']+'；需要'+json.dumps(req,ensure_ascii=False))
        matches.append((req,candidates[0]))
    return matches

def verify_result(project,g,requirements,plan):
    from structure_state import read_geometry
    registry=json.loads((project/'object-registry.json').read_text(encoding='utf-8')) if (project/'object-registry.json').exists() else {}
    failures=[];verified=[]
    try:matches=match(requirements,plan,registry)
    except ValueError as e:return {'passed':False,'failures':[str(e)],'verified':[]}
    for req,index in matches:
        op=plan['operations'][index];p=op['params'];name=op['op']
        try:
            summary=json.loads((project/f'check-{index}.json').read_text(encoding='utf-8'))
            if summary['operation']!=name:raise ValueError('操作证据不一致')
            if name=='export':
                suffix='xyz' if p['format']=='xyz' else 'lmp'
                if not (project/f'export-{index}.{suffix}').is_file():raise ValueError('缺少导出文件')
            with np.load(project/f'step-{index}.npz',allow_pickle=False) as d:after={k:d[k] for k in d.files}
            mask=np.ones(len(after['ids']),bool) if op['target']=='all' else after['components']==op['target']
            if name in ['crop_region','delete_sphere','rotate','translate','am_vacancy','place_relative']:
                if index>0:
                    with np.load(project/f'step-{index-1}.npz',allow_pickle=False) as d:before={k:d[k] for k in d.files}
                else:
                    job=json.loads((project/'tool-job.json').read_text(encoding='utf-8'))
                    from structure_state import load
                    before,_=load(job['source_project'])
                bm=np.ones(len(before['ids']),bool) if op['target']=='all' else before['components']==op['target']
                old=before['positions'][bm];new=after['positions'][mask]
                if name in ['crop_region','delete_sphere']:
                    if 'center_from_step' in p:
                        from geometry_program import fixed_center
                        p=dict(p,center=fixed_center(project,p['center_from_step'],op['target']))
                    center=np.array(p.get('center',(old.min(0)+old.max(0))/2));delta=new-center
                    shape=p.get('shape','sphere')
                    if shape=='sphere':inside=np.linalg.norm(delta,axis=1)<=p['radius']
                    elif shape=='cylinder':inside=np.linalg.norm(np.delete(delta,'xyz'.index(p.get('axis','z')),axis=1),axis=1)<=p['radius']
                    else:inside=np.all(abs(delta)<=np.array(p['extent'])/2,axis=1)
                    if not np.all(inside if p.get('keep','outside')=='inside' else ~inside):raise ValueError('裁剪后仍有不符合区域要求的原子')
                if name=='am_vacancy' and len(new)!=len(old)-1:raise ValueError('空位不是删除一个原子')
                if name=='translate' and not np.allclose(new,old+p['vector'],atol=1e-7):raise ValueError('平移坐标不符合合同')
                if name=='rotate':
                    from ase import Atoms
                    a=Atoms('H'*len(old),positions=old);a.rotate(p['angle'],p['axis'],center=p.get('center',(old.min(0)+old.max(0))/2))
                    if not np.allclose(new,a.positions,atol=1e-7):raise ValueError('旋转坐标不符合合同')
                if name=='place_relative':
                    ref=after['positions'][after['components']==p['reference']];axis='xyz'.index(p['axis'])
                    gap=new[:,axis].min()-ref[:,axis].max() if p['side']==1 else ref[:,axis].min()-new[:,axis].max()
                    if not np.isclose(gap,p['gap'],atol=1e-7):raise ValueError('间距不符合合同')
            verified.append({'quote':req['quote'],'step':index,'operation':name,'status':'passed'})
        except Exception as error:failures.append({'quote':req['quote'],'step':index,'error':str(error)})
    return dict(passed=not failures,verified=verified,failures=failures,manual_review=[r['quote'] for r in requirements if r['kind']=='review'],scope='Explicit extracted requirements plus executor invariants; not a proof of all natural-language semantics or equilibrium stability')
