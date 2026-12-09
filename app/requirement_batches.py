"""Bounded, resumable extraction batches; truncation never publishes partial JSON."""
import copy,hashlib,json,re


def vacancy_intent(text):
    """Require a positive vacancy operation, not the word in a check/negation.

    This gate protects one destructive adapter. It is deliberately not a
    general language parser: unrecognized wording must not authorize deletion.
    Each comma/semicolon clause is evaluated separately, so an unrelated
    prohibition cannot hide a later explicit operation.
    """
    text=re.sub(r'^\s*(?:[-*]|\d+[.)、])\s*','',text).strip()
    for clause in re.split(r'[，,；;。\n]+',text):
        clause=clause.strip()
        if not clause:continue
        if re.search(r'^(?:请)?(?:检查|核对|验证|确认|报告|统计|记录|确保)|\b(?:check|verify|report|count|inspect|validate)\b',clause,re.I):continue
        if re.search(r'(?:不要|不得|不能|不应|不做|无需|无需再|禁止|避免|不需要|不允许|并非|不是|无空位|不含空位)|\b(?:no|not|never|without|avoid)\b',clause,re.I):continue
        if re.search(r'(?:删除|移除|去掉|去除).{0,12}(?:一个|1\s*个|单个).{0,8}原子',clause):return True
        if re.search(r'(?:创建|构建|生成|形成|引入|制造|加入|添加|设置).{0,24}空位|am_vacancy\s*\(',clause,re.I):return True
        if re.search(r'\b(?:create|build|generate|introduce|add|make)\b.{0,40}\bvacanc(?:y|ies)\b',clause,re.I):return True
        if re.search(r'\b(?:delete|remove)\s+(?:a\s+single|one|1|a)\s+(?:[A-Z][a-z]?\s+)?atom\b',clause,re.I):return True
    return False


def eligible_sources(op,indices,fragments):
    if op=='am_vacancy':return [i for i in indices if vacancy_intent(fragments[i])]
    if op=='place_relative':return [i for i in indices if re.search(r'放置|放在|移到|定位|place_relative|(?:上方|下方|旁边|[+-][xyz]侧)',fragments[i],re.I)]
    return list(indices)

def concise_error(error):
    """Expose only the selected operation's errors, not every oneOf branch."""
    instance=getattr(error,'instance',None)
    if isinstance(instance,dict) and instance.get('op'):
        op=instance['op'];branches=getattr(error,'schema',{}).get('oneOf',[])
        branch=next((b for b in branches if b.get('properties',{}).get('op',{}).get('const')==op),None)
        if branch:
            import jsonschema
            errors=list(jsonschema.Draft7Validator(branch).iter_errors(instance))
            return op+': '+'; '.join('/'.join(map(str,e.path))+': '+e.message for e in errors)[:700]
    return str(getattr(error,'message',error))[:700]

def collect(fragments,schema,system,ops,call,folder,batch_size=5,validate=None):
    import jsonschema
    folder.mkdir(exist_ok=True)
    def run(indices):
        from explicit_fragment import compile_fragment
        deterministic=[compile_fragment(fragments[i],i) for i in indices] if 'atomsk_bulk' in ops else []
        deterministic=[r for r in deterministic if r is not None]
        if deterministic:
            for item in deterministic:
                jsonschema.validate({'requirements':[item]},schema)
            if validate:validate(deterministic)
            handled={r['source_index'] for r in deterministic}
            remaining=[i for i in indices if i not in handled]
            print('明确的Atomsk晶体创建参数已直接解析：'+str(sorted(handled)),flush=True)
            return sorted(deterministic+(run(remaining) if remaining else []),key=lambda r:r['source_index'])
        local=copy.deepcopy(schema);local['properties']['requirements']['minItems']=0;local['properties']['requirements']['maxItems']=12
        def restrict_sources(node):
            if isinstance(node,dict):
                if 'source_index' in node.get('properties',{}):node['properties']['source_index']={'type':'integer','enum':indices}
                for value in node.values():restrict_sources(value)
            elif isinstance(node,list):
                for value in node:restrict_sources(value)
        restrict_sources(local)
        # Constrain source attribution before generation, not only after an
        # invented operation has repeatedly failed validation.
        item_schema=local['properties']['requirements'].get('items',{})
        branches=item_schema.get('oneOf',[])
        eligible_by_source={i:[] for i in indices}
        for branch in list(branches):
            op=branch.get('properties',{}).get('op',{}).get('const')
            eligible=eligible_sources(op,indices,fragments)
            if not eligible:branches.remove(branch);continue
            branch['properties']['source_index']={'type':'integer','enum':eligible}
            for i in eligible:eligible_by_source[i].append(op)
            if op=='place_relative':
                branch['properties']['target']={'type':'string','not':{'enum':['all','new']}}
                branch['properties']['params']['properties']['reference']['not']={'enum':['new','all']}
        if 'oneOf' in item_schema and not branches:local['properties']['requirements']['items']=False
        payload={'context_fragments':[{'source_index':i,'text':text} for i,text in enumerate(fragments)],'extract_only_indices':indices,'operations':ops,'eligible_operations_by_source':eligible_by_source}
        key=hashlib.sha256(json.dumps([payload,local,system],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        file=folder/(key+'.json')
        if file.exists():
            cached=json.loads(file.read_text(encoding='utf-8'))
            try:
                jsonschema.validate({'requirements':cached['requirements']},local)
                if validate:validate(cached['requirements'])
                return cached['requirements']
            except (ValueError,jsonschema.ValidationError):pass
        legacy=copy.deepcopy(schema);legacy['properties']['requirements'].update(minItems=0,maxItems=40)
        legacy_key=hashlib.sha256(json.dumps([payload,legacy,system],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        legacy_file=folder/(legacy_key+'.json')
        if legacy_file.exists() and not validate:
            cached=json.loads(legacy_file.read_text(encoding='utf-8'))
            jsonschema.validate({'requirements':cached['requirements']},local)
            file.write_text(json.dumps(dict(key=key,indices=indices,requirements=cached['requirements']),ensure_ascii=False,indent=2),encoding='utf-8')
            return cached['requirements']
        messages=[{'role':'system','content':system+'\n本次只提取extract_only_indices指定片段，其余片段仅用于对象和跨句参数上下文。eligible_operations_by_source约束各原文可选择的操作；不能将别处的空位要求归给晶体创建。没有可执行要求则返回requirements空数组，不要强行生成操作。最多输出12条，保持简洁。'},{'role':'user','content':json.dumps(payload,ensure_ascii=False)}]
        for attempt in range(2):
            result=None
            try:
                result=call(messages,local,2400 if len(indices)>1 or not attempt else 4000)
                jsonschema.validate(result,local)
                if validate:validate(result['requirements'])
                if any(r['source_index'] not in indices for r in result['requirements']):raise ValueError('输出包含本批次之外的原文编号')
                file.write_text(json.dumps(dict(key=key,indices=indices,requirements=result['requirements']),ensure_ascii=False,indent=2),encoding='utf-8')
                return result['requirements']
            except (ValueError,jsonschema.ValidationError) as error:
                if ('截断' in str(error) or attempt) and len(indices)>1:
                    middle=len(indices)//2
                    print(f'验收输出未通过校验，自动拆分为 {len(indices[:middle])}+{len(indices[middle:])} 个片段…',flush=True)
                    return run(indices[:middle])+run(indices[middle:])
                if attempt:raise ValueError('验收片段 '+str(indices)+'：'+concise_error(error)) from None
                if result is not None:
                    # Keep the actual rejected answer for targeted correction.
                    # An error string alone loses the object/op that was wrong.
                    messages.append({'role':'assistant','content':json.dumps(result,ensure_ascii=False)})
                messages.append({'role':'user','content':'修正上一份本批次JSON；保留正确要求，依据对应原文重新选择错误操作，不重复其他片段。不得用空位替代创建晶体，也不得删除真正的创建要求。错误：'+concise_error(error)})
    requirements=[]
    for start in range(0,len(fragments),batch_size):
        print(f'提取验收片段 {start+1}—{min(start+batch_size,len(fragments))}/{len(fragments)}…',flush=True)
        requirements.extend(run(list(range(start,min(start+batch_size,len(fragments))))))
    return requirements
