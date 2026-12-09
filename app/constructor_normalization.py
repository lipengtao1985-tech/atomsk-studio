"""Normalize repeated declarations of one explicitly named composite constructor."""
import re

def normalize(query, plan):
    repairs=[]
    groups={}
    for op in plan['operations']:
        if op['op']=='polycrystal_cnt' and op.get('name'):
            groups.setdefault(op['name'],[]).append(op)
    # Only infer cross-sentence quantities when there is one composite object.
    if len(groups)!=1:return repairs
    name,items=next(iter(groups.items()))
    if not re.search(r'(?:名称为|名为)\s*'+re.escape(name)+r'(?![A-Za-z0-9_-])',query):return repairs
    literal={}
    num=r'(\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*(Å|埃|nm|纳米|米|m(?![A-Za-z]))'
    patterns={
        'clearance':r'(?:孔半径.{0,18}(?:管半径|管径).{0,4}(?:加|\+)|金属[—－-]碳.{0,8}(?:间隙|间距)(?:为)?)\s*'+num,
        'cleanup':r'(?:晶界[^。；\n]{0,20}?)(?:采用|进行|使用)?\s*'+num+r'[^。；\n]{0,12}(?:重叠清理|清理|阈值)',
        'a_fe':r'(?:Fe|铁)\s*晶格常数\s*(?:为|采用|=)?\s*'+num,
        'a_cu':r'(?:Cu|铜)\s*晶格常数\s*(?:为|采用|=)?\s*'+num,
        'bond':r'C\s*[—－-]\s*C\s*键长\s*(?:为|采用|=)?\s*'+num,
        'tube_length':r'(?:目标管长|碳管长度)\s*(?:为|采用|=)?\s*'+num,
    }
    for key,pattern in patterns.items():
        hits=list(re.finditer(pattern,query))
        factors={'Å':1,'埃':1,'nm':10,'纳米':10,'米':1e10,'m':1e10}
        values={float(m[1])*factors[m[2]] for m in hits}
        if len(values)>1:raise ValueError('同一对象的'+key+'存在冲突，请保留明确的单一要求')
        if values:literal[key]=(values.pop(),hits[0].group())
    merged={}
    for item in items:
        for key,value in item['params'].items():
            if key in merged and merged[key]!=value and key not in literal:
                raise ValueError('重复创建对象 '+name+' 的参数冲突：'+key)
            merged[key]=value
    for key,(value,quote) in literal.items():
        repairs.append(dict(operation='polycrystal_cnt',name=name,parameter=key,previous=merged.get(key),value=value,quote=quote))
        merged[key]=value
    items[0]['params']=merged
    if len(items)>1:
        drop={id(x) for x in items[1:]}
        plan['operations']=[x for x in plan['operations'] if id(x) not in drop]
        repairs.append(dict(operation='polycrystal_cnt',name=name,merged_declarations=len(items)))
    return repairs
