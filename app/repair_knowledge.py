"""Actionable repair guidance; never relax validation or clamp physical values."""
POLICY='''修复顺序：1读取报错字段、实际值、范围和操作阶段；2判断字段是否适用于所选晶格/操作；3检查长度单位(1nm=10Å)、半径/直径、数量整数、依赖与几何尺寸；4若是不适用字段只删除该字段，不改材料；若是有效参数按原始明确要求修正单位或数值，不能随意夹到范围内；5缺省值从相同材料的例子取并记录；6仅修正失败处，保留已有模型和未要求改变的参数；7重新校验并执行，成功必须以实际结构验收。c 对 FCC/BCC/SC 等单晶格参数结构无效，但对HCP、四方和石墨等双参数结构必须有效，不能一律删除。若模板不能表达用户的波浪形/多层等要求，换方法或明确能力缺口，不能把平面/单层冒充完成。'''
def diagnosis(plan,error):
    from model_recipes import new_steps,LATTICES
    fields=[]
    for stage in new_steps(plan['route']):
        values={**stage['params'],**plan.get('steps',{}).get(stage['key'],{})}
        for field in stage['fields']:
            if field['key'] in str(error) or field['label'] in str(error):
                fields.append({'stage':stage['key'],'field':field['key'],'value':values.get(field['key']),'unit_label':field['label'],'range':[field.get('min'),field.get('max')],'lattice':values.get('lattice'),'active':not(field['key']=='c' and values.get('lattice') in LATTICES and LATTICES[values['lattice']][0]==1)})
    return {'error':str(error),'fields':fields,'repair_policy':POLICY}
