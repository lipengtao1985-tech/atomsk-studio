"""Reuse only an unchanged, completed prefix from an owned project revision."""
import json,shutil
from pathlib import Path
from project_lifecycle import validate as owned
from command_plan import validate

def reuse_completed(source,target,plan):
    if not source:return {'steps':0}
    if not Path(source).exists():return {'steps':0,'reason':'上一版工程已不在磁盘上'}
    source=owned(source);target=owned(target)
    if source==target:return {'steps':0}
    path=source/'command-execution.json'
    if not path.is_file():return {'steps':0}
    record=json.loads(path.read_text(encoding='utf-8'));oldplan=json.loads((source/'ai-plan.json').read_text(encoding='utf-8'))['plan']
    if oldplan.get('files')!=plan.get('files'):return {'steps':0,'reason':'辅助参数已变化'}
    steps=validate(plan);count=0
    for i,s in enumerate(steps):
        if i>=len(record['steps']):break
        old=record['steps'][i];c=s['command'];previous=old.get('command',{})
        if old.get('status')!='done' or any(c.get(k)!=previous.get(k) for k in ['argv','inputs','outputs']):break
        artifacts=old.get('artifacts',{})
        names={f['name'] for f in c['outputs']}
        if set(artifacts)!=names:break
        if any(not (source/n).is_file() or [(source/n).stat().st_size,(source/n).stat().st_mtime_ns]!=stat for n,stat in artifacts.items()):break
        # No copying arbitrary directory contents, only declared validated outputs and check evidence.
        for n in names:
            if (target/n).exists():raise ValueError('复用目标文件已存在：'+n)
            shutil.copy2(source/n,target/n)
        for n in [f'check-{i}.json',f'command-{i}-engine.log',f'command-{i}-check.log']:
            if (source/n).is_file():shutil.copy2(source/n,target/n)
        s.update({k:v for k,v in old.items() if k not in ['title','description','params','fields','command']});s['command']=c;s['reused_from']=str(source);count+=1
    if count:(target/'command-execution.json').write_text(json.dumps({'steps':steps,'status':f'复用前 {count} 个已完成步骤'},ensure_ascii=False,indent=2),encoding='utf-8')
    return {'steps':count,'source':str(source)}
