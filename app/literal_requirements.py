"""Compile explicit geometric quantities without asking a model to reinterpret numbers.

Unrecognized prose remains visible as manual review; this is not a universal NL parser.
"""
import re

NUMBER=r'[+−-]?\d+(?:\.\d+)?'

def compile_literals(query):
    fragments=[s.strip() for s in re.split(r'[。；;\n]+',query) if s.strip()]
    requirements=[];covered=set();current=None;center=None
    if any(word in query for word in ['双相','Voronoi','共格','Atomsk','pymatgen']):return []
    def emit(i,op,target,params):
        requirements.append(dict(kind='operation',source_index=i,quote=fragments[i],op=op,target=target,params=params,origin='literal_parser'));covered.add(i)
    for i,fragment in enumerate(fragments):
        named=re.search(r'(?:名称|名为)\s*([A-Za-z_][A-Za-z0-9_-]*)',fragment)
        if named:current=named[1]
        crystal=re.search(r'(?<![A-Za-z])([A-Z][a-z]?)\s*(FCC|BCC|HCP|diamond|sc)',fragment,re.I)
        lattice_a=re.search(r'(?:晶格常数|a\s*=)\s*('+NUMBER+')',fragment)
        repeat=re.search(r'(?:重复|扩胞)\s*(\d+)\s*[xX×*]\s*(\d+)\s*[xX×*]\s*(\d+)',fragment)
        if crystal and lattice_a and repeat and re.search(r'创建|构建|新增|生成',fragment):
            element=crystal[1][0].upper()+crystal[1][1:].lower();current=current or element
            params=dict(element=element,lattice=crystal[2].lower(),a=float(lattice_a[1]),repeat=list(map(int,repeat.groups())))
            if '非周期' in fragment:params['periodic']=False
            emit(i,'ase_crystal','new',params)
        coords=re.search(r'[\[（(]\s*('+NUMBER+r')\s*[,，]\s*('+NUMBER+r')\s*[,，]\s*('+NUMBER+r')\s*[\]）)]\s*(?:Å|埃|A)?\s*(?:为)?(?:共同)?(?:球心|中心)',fragment)
        if coords:center=[float(v.replace('−','-')) for v in coords.groups()]
        for cut in re.finditer(r'(保留|删除|移除|挖除)\s*(?:半径(?:为)?\s*)('+NUMBER+r')\s*(Å|埃|nm|纳米)?\s*(?:的)?\s*(球|圆柱)(内|外)',fragment):
            if not current:continue
            verb,value,unit,shape,side=cut.groups();radius=float(value.replace('−','-'))*(10 if unit in ['nm','纳米'] else 1)
            keep='inside' if (verb=='保留')==(side=='内') else 'outside'
            params=dict(shape='sphere' if shape=='球' else 'cylinder',keep=keep,radius=radius)
            if center is not None:params['center']=center
            emit(i,'crop_region',current,params)
        placement=re.search(r'将\s*([A-Za-z_][A-Za-z0-9_-]*)\s*放在\s*([A-Za-z_][A-Za-z0-9_-]*)\s*的\s*([+−-]?)([xyzXYZ])\s*侧.*?表面间距\s*('+NUMBER+r')\s*(Å|埃|nm|纳米)',fragment)
        if placement:
            target,reference,sign,axis,gap,unit=placement.groups()
            emit(i,'place_relative',target,dict(reference=reference,axis=axis.lower(),side=-1 if sign in ['-','−'] else 1,gap=float(gap)*(10 if unit in ['nm','纳米'] else 1)))
        if re.search(r'导出|输出',fragment) and not re.search(r'不要|禁止|无需|不必',fragment):
            if 'xyz' in fragment.lower():emit(i,'export','all',{'format':'xyz'})
            if 'lammps' in fragment.lower():emit(i,'export','all',{'format':'lammps-data'})
    # Do not bypass the model-based extractor merely because a request names an export.
    if not any(r['op']!='export' for r in requirements):return []
    for i,fragment in enumerate(fragments):
        if i not in covered:requirements.append(dict(kind='review',source_index=i,quote=fragment,op='',target='',params={},origin='unmapped_literal'))
    return requirements

def bind_literals(requirements,plan,registry):
    """Apply exact user parameters only when the corresponding operation is unique."""
    repairs=[]
    for req in requirements:
        if req.get('origin')!='literal_parser' or req['kind']!='operation':continue
        targets=registry.get(req['target'],[req['target']])
        if len(targets)!=1:continue
        candidates=[o for o in plan['operations'] if o['op']==req['op'] and o['target']==targets[0]]
        for key in ['keep','shape','element','format']:
            if key in req['params'] and len(candidates)>1:candidates=[o for o in candidates if o['params'].get(key)==req['params'][key]]
        if len(candidates)!=1:continue
        operation=candidates[0]
        for key,value in req['params'].items():
            if key=='reference':
                names=registry.get(value,[value])
                if len(names)!=1:continue
                value=names[0]
            previous=operation['params'].get(key)
            if previous!=value:
                operation['params'][key]=value
                repairs.append(dict(operation=operation['op'],target=operation['target'],parameter=key,previous=previous,value=value,source=req['quote']))
        if operation['op']=='crop_region' and operation['params']['shape']!='box':operation['params'].pop('extent',None)
    return repairs
