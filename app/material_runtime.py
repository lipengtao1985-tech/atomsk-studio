from paths import DATA
import json,os,subprocess
from pathlib import Path
import numpy as np
from paths import BASE,ENGINE
from material_operations import MATERIALS

def python_path():
    import sys
    return Path(os.environ.get('ATOMSK_MATERIALS_PYTHON', str(BASE.parent/'.materials-conda'/('python.exe' if os.name=='nt' else 'bin/python'))))

def invoke(op,params,folder,g=None):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    from geometry_program import BUILD as G_BUILD
    if op in G_BUILD:
        from geometry_program import build
        return build(op,params)
    if op=='polycrystal_cnt':
        from polycrystal_cnt import build
        return build(params,folder)
    if op=='atomsk_bulk':
        from structure_state import read_geometry
        lattice,default=MATERIALS[params['material']]
        if lattice not in ['fcc','bcc','diamond']:raise ValueError('Atomsk块体适配器不支持此原型，请用pymatgen')
        repeats=params.get('repeat',[4,4,4]);args=['--create',lattice,str(params.get('a',default)),params['material'],'-duplicate',*map(str,repeats),'result.cfg']
        if int(np.prod(repeats))*8>500000:raise ValueError('适配器单次构造预算50万原子，请后续分步扩胞')
        proc=subprocess.run([str(ENGINE),*args],cwd=folder,capture_output=True,timeout=120,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        (folder/'engine.log').write_bytes(proc.stdout+proc.stderr)
        if proc.returncode or not (folder/'result.cfg').is_file():raise ValueError('Atomsk块体生成失败：'+proc.stdout.decode(errors='replace')[-1000:])
        result=read_geometry(folder/'result.cfg');result['pbc']=np.array([params.get('periodic',False)]*3);result['components']=np.ones(len(result['positions']),dtype=int)
        return result,{'engine':'Atomsk','operation':op,'argv':args,'count':len(result['positions'])}
    runtime=python_path()
    if not runtime.is_file():raise ValueError('材料工具隔离环境不可用')
    (folder/'request.json').write_text(json.dumps({'op':op,'params':params}),encoding='utf-8')
    if g is not None:np.savez(folder/'input.npz',**g)
    env=dict(os.environ);env['PYTHONIOENCODING']='utf-8';env['PATH']=str(runtime.parent/'Library/bin')+os.pathsep+str(runtime.parent)+os.pathsep+env.get('PATH','')
    env['MPLCONFIGDIR']=str(DATA/'materials-cache');env['MPLBACKEND']='Agg'
    proc=subprocess.run([str(runtime),str(BASE/'material_adapter_worker.py'),str(folder)],env=env,capture_output=True,timeout=240,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    (folder/'engine.log').write_bytes(proc.stdout+proc.stderr)
    if proc.returncode:raise ValueError((proc.stdout+proc.stderr).decode('utf-8',errors='replace')[-2500:])
    with np.load(folder/'output.npz',allow_pickle=False) as data:result={k:data[k] for k in data.files}
    audit=json.loads((folder/'audit.json').read_text(encoding='utf-8'));return result,audit

def append_component(g,new,params,next_id,next_component):
    count=len(new['positions']);labels=np.unique(new['components']);new=dict(new)
    new['ids']=np.arange(next_id,next_id+count);new['components']=np.array(['component_'+str(next_component+int(np.searchsorted(labels,v))) for v in new['components']])
    placement={}
    if g is not None:
        if g['pbc'].any() or new['pbc'].any():raise ValueError('不能自动拼接周期不匹配的组件；有限独立对象需显式使用非周期构造')
        axis='xyz'.index(params.get('axis','z'));side=params.get('side',1);gap=params.get('gap',10)
        delta=(g['positions'].min(0)+g['positions'].max(0)-new['positions'].min(0)-new['positions'].max(0))/2
        delta[axis]=g['positions'][:,axis].max()+gap-new['positions'][:,axis].min() if side==1 else g['positions'][:,axis].min()-gap-new['positions'][:,axis].max()
        new['positions']=new['positions']+delta
        positions=np.r_[g['positions'],new['positions']];lo=positions.min(0)-3;hi=positions.max(0)+3
        merged={k:np.concatenate([g[k],new[k]]) for k in ['positions','species','ids','components']};merged.update(cell=np.column_stack([np.diag(hi-lo),lo]),pbc=np.array([False]*3))
        measured=new['positions'][:,axis].min()-g['positions'][:,axis].max() if side==1 else g['positions'][:,axis].min()-new['positions'][:,axis].max()
        if abs(measured-gap)>1e-6:raise ValueError('新增组件间距检查失败')
        placement={'axis':'xyz'[axis],'side':side,'gap_A':gap,'measured_gap_A':float(measured),'old_coordinates_preserved':True,'common_box_policy':'finite bounding box + 3 Angstrom margin'};new=merged
    return new,next_id+count,next_component+len(labels),placement


def capabilities():
    runtime=python_path()
    if not runtime.is_file():return {'pymatgen':False,'atomman':False}
    code="import importlib.util,json;print(json.dumps({n:importlib.util.find_spec(n) is not None for n in ['pymatgen','atomman']}))"
    try:
        result=subprocess.run([str(runtime),'-c',code],capture_output=True,text=True,timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return json.loads(result.stdout) if result.returncode==0 else {'pymatgen':False,'atomman':False}
    except (OSError,ValueError,subprocess.TimeoutExpired):return {'pymatgen':False,'atomman':False}
