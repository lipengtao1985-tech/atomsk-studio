"""Bind only unambiguous, literal quantities to constructor parameters. No unit guessing."""
import re
from material_operations import BUILDERS
ALIASES={'Cu':['铜'],'Ni':['镍'],'Al':['铝'],'Au':['金'],'Fe':['铁'],'Si':['硅'],'SrTiO3':['钛酸锶','钙钛矿']}

def bind(query,plan):
    evidence=[]
    labels={};next_component=1
    for item in plan['operations']:
        if item['op'] in BUILDERS:
            if item['op']=='polycrystal_cnt':
                next_component+=item['params'].get('grains',12)+1
                continue
            materials=[item['params'].get('material',item['params'].get('element','C' if item['op']=='ase_nanotube' else 'object'))]
            if item['op']=='pmg_interface':materials.append(item['params']['film'])
            for material in materials:
                labels['component_'+str(next_component)]=material;next_component+=1
    for clause in re.split(r'[；;。\n]',query):
        moves=list(re.finditer(r'沿\s*([xXyYzZ])\s*轴(?:方向)?\s*平移\s*([+−-]?\d+(?:\.\d+)?)\s*(Å|埃|nm|纳米)',clause))
        if len(moves)==1:
            targets=[key for key,material in labels.items() if re.search(r'(?<![A-Za-z])'+material+r'(?![A-Za-z])',clause)]
            edits=[item for item in plan['operations'] if item['op']=='translate' and item['target'] in targets]
            if len(targets)==1 and len(edits)>1 and len(re.findall(r'平移',query))==1:
                raise ValueError('用户只要求一次平移，但计划包含多次translate。构造器gap已自动完成表面定位，不可再用translate重复施加间距；保留用户明确要求的那一次平移。')
            if len(targets)==1 and len(edits)==1:
                m=moves[0];v=[0.,0.,0.];v['xyz'.index(m[1].lower())]=float(m[2].replace('−','-'))*(10 if m[3] in ['nm','纳米'] else 1)
                evidence.append(dict(operation='translate',parameter='vector',previous=edits[0]['params'].get('vector'),value=v,quote=m.group()))
                edits[0]['params']['vector']=v
        for item in plan['operations']:
            if item['op'] not in ['rotate','delete_sphere','am_vacancy'] or 'center' not in item['params']:continue
            material=labels.get(item['target'])
            if not material or not re.search(r'(?<![A-Za-z])'+material+r'(?![A-Za-z])',clause):continue
            if re.search(r'(?:组件几何中心|组件中心|自身中心)',clause) and not re.search(r'中心\s*[为是:(（\[]*\s*[-+]?\d',clause):
                evidence.append(dict(operation=item['op'],parameter='center',previous=item['params'].pop('center'),value='computed_component_center',quote=clause))
    for clause in re.split(r'[；;。\n]',query):
        candidates=[]
        # A trailing preservation constraint names the old material, not another constructor.
        construction_clause=re.split(r'[,，]\s*(?:保留|保持)',clause)[0]
        for op in plan['operations']:
            if op['op'] not in BUILDERS or op['op']=='polycrystal_cnt':continue
            material=op['params'].get('material',op['params'].get('element','C' if op['op']=='ase_nanotube' else 'object'));names=[material]+ALIASES.get(material,[])
            if any((re.search(r'(?<![A-Za-z])'+re.escape(name)+r'(?![A-Za-z])',construction_clause) if name.isascii() else name in construction_clause) for name in names):candidates.append(op)
        if len(candidates)!=1:continue
        op=candidates[0];p=op['params']
        def put(key,value,quote):
            previous=p.get(key);p[key]=value;evidence.append(dict(operation=op['op'],parameter=key,value=value,previous=previous,quote=quote))
        repeat=re.search(r'(?<![\d.])(\d+)\s*[xX×*]\s*(\d+)\s*[xX×*]\s*(\d+)\s*(?:个)?\s*(?:常规)?(?:晶胞|单胞)',clause)
        if repeat and op['op'] in ['atomsk_bulk','pmg_bulk']:
            put('repeat',list(map(int,repeat.groups())),repeat.group())
            if 'size' in p:
                evidence.append(dict(operation=op['op'],parameter='size',previous=p.pop('size'),value=None,quote=repeat.group()))
        lateral=re.search(r'面内重复\s*(\d+)\s*[xX×*]\s*(\d+)',clause)
        if lateral and op['op'] in ['pmg_interface','pmg_slab']:put('repeat',[int(lateral[1]),int(lateral[2]),1],lateral.group())
        if op['op']=='pmg_interface':
            both=re.search(r'厚度\s*(?:均为|都为|各为)\s*(\d+(?:\.\d+)?)\s*(Å|埃|nm|纳米)',clause)
            if both:
                value=float(both[1])*(10 if both[2] in ['nm','纳米'] else 1)
                put('thickness',value,both.group());put('film_thickness',value,both.group())
            interface_gap=re.search(r'界面间距\s*(\d+(?:\.\d+)?)\s*(Å|埃|nm|纳米)',clause)
            if interface_gap:put('gap',float(interface_gap[1])*(10 if interface_gap[2] in ['nm','纳米'] else 1),interface_gap.group())
            strain=re.search(r'(?:最大允许匹配应变|应变不超过)\s*(\d+(?:\.\d+)?)\s*%',clause)
            if strain:put('max_strain',float(strain[1])/100,strain.group())
        gap=re.search(r'表面间距\s*(\d+(?:\.\d+)?)\s*(Å|埃|nm|纳米)',clause)
        if gap and ('上方' in clause or '下方' in clause):
            put('gap',float(gap[1])*(10 if gap[2] in ['nm','纳米'] else 1),gap.group());put('axis','z',gap.group());put('side',-1 if '下方' in clause else 1,gap.group())
        placement=re.search(r'(上方|下方|左侧|右侧|旁边)\s*(\d+(?:\.\d+)?)\s*(Å|埃|[Aa](?![A-Za-z])|nm|纳米)',clause)
        if placement:
            direction,value,unit=placement.groups();factor=10 if unit in ['nm','纳米'] else 1
            put('gap',float(value)*factor,placement.group());put('axis','z' if direction in ['上方','下方'] else 'x',placement.group());put('side',-1 if direction in ['下方','左侧'] else 1,placement.group())
    waves=[op for op in plan['operations'] if op['op']=='wave']
    if len(waves)==1:
        for word,key in [('振幅','amplitude'),('波长','wavelength')]:
            matches=list(re.finditer(word+r'\s*(\d+(?:\.\d+)?)\s*(Å|埃|[Aa](?![A-Za-z])|nm|纳米)',query))
            if len(matches)==1:
                m=matches[0];value=float(m[1])*(10 if m[2] in ['nm','纳米'] else 1);old=waves[0]['params'].get(key);waves[0]['params'][key]=value;evidence.append(dict(operation='wave',parameter=key,value=value,previous=old,quote=m.group()))
    return evidence
