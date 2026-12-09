"""Targeted geometry diagnostics backed by native Atomsk command semantics."""
def geometry_issues(plan):
    errors=[];commands=plan.get('commands',[])
    for index,c in enumerate(commands):
        args=c.get('argv',[])
        if args[:2]==['--create','box']:errors.append(f'步骤{index+1}：Atomsk 没有 --create box；模拟盒是晶胞边界，不是需要生成原子的独立组件。')
        if len(args)>1 and not args[0].startswith('-') and args[0] in c.get('inputs',[]) and args[1] in c.get('inputs',[]):errors.append(f'步骤{index+1}：不能把两个输入结构直接并列传入普通模式；应使用 --merge，并明确相对位置。')
    analysis=plan.get('requirements',{})
    for component in analysis.get('components',[]):
        if not any(w in component['title'].lower() for w in ['纳米球','nanosphere']):continue
        mapping=next((m for m in plan.get('five_step_map',[]) if m['component_id']==component['id']),None)
        if not mapping:continue
        ids={i for s in mapping['stages'].values() for i in s['commands'] if 0<=i<len(commands)}
        argv=[a for i in ids for a in commands[i]['argv']]
        if '--polycrystal' in argv and not any(a.lower()=='sphere' for a in argv):errors.append(component['title']+'：--polycrystal 只生成多晶，不自动生成球形；需要明确球半径、扩胞和球形裁剪步骤。')
    return errors

def domain_questions(analysis):
    ambiguous=[c for c in analysis['components'] if c['title'].strip().lower() in ['盒子','模拟盒','模拟盒子','计算盒','simulation box','box']]
    if not ambiguous:return []
    return ['这里的“盒子”是仅定义空间边界的模拟盒，还是有原子组成的实体容器？模拟盒不应作为第三个原子组件。', '请给出各原子组件的尺寸（纳米球应给半径）、盒子三边长度，以及组件间和组件到边界的最小间距；也可以明确授权使用演示参数。']
