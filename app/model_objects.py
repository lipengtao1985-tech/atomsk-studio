"""Resolve semantic object names to stable components; ambiguous names never guess."""
import copy

def created_objects(op):
    p=op['params'];kind=op['op']
    if kind=='pmg_interface':return [p['material'],p['film']]
    if kind=='polycrystal_cnt':return ['grain_'+str(i+1) for i in range(p.get('grains',12))]+['C']
    if kind=='ase_nanotube':return ['C']
    return [p.get('material',p.get('element','object'))]

def resolve(plan,meta):
    from material_operations import BUILDERS
    result=copy.deepcopy(plan);registry={}
    def add(name,component):
        registry.setdefault(name,[])
        if component not in registry[name]:registry[name].append(component)
    for item in meta.get('components',[]):
        add(item['id'],item['id'])
        if len(item['elements'])==1:add(item['elements'][0],item['id'])
    for name,components in meta.get('object_registry',{}).items():
        for component in components:
            if component in registry:add(name,component)
    def lookup(name):
        if name=='all':return name
        options=registry.get(name,[])
        if len(options)!=1:raise ValueError('对象名称不存在或不唯一：'+name+'；可选对象：'+str({k:v for k,v in registry.items() if len(v)==1}))
        return options[0]
    next_id=meta.get('next_component',1)
    for op in result['operations']:
        if op['op'] in BUILDERS:
            if op['target']!='new':
                if op['target'] in registry or op['target']=='all':raise ValueError('创建不能覆盖已有对象')
                op.setdefault('name',op['target']);op['target']='new'
            labels=created_objects(op);name=op.get('name')
            if name and name in registry:raise ValueError('对象名称已存在：'+name)
            for j,label in enumerate(labels):
                component='component_'+str(next_id);next_id+=1
                add(component,component);add(label,component)
                if name:add(name if len(labels)==1 else name+':'+label,component)
        else:
            if op['op'] in ['export','repeat'] and len({c for group in registry.values() for c in group})==1:op['target']='all'
            op['target']=lookup(op['target'])
            if 'reference' in op['params']:op['params']['reference']=lookup(op['params']['reference'])
    return result,registry
