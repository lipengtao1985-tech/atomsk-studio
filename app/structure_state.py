"""Verified, immutable geometry snapshots. Paths are supplied by the host, not the LLM."""
import json,hashlib
from pathlib import Path
import numpy as np

def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for part in iter(lambda:f.read(1048576),b''):h.update(part)
    return h.hexdigest()

def read_geometry(path):
    from ovito.io import import_file
    d=import_file(str(path),sort_particles=True).compute()
    if d.particles.bonds is not None or 'Charge' in d.particles:
        raise ValueError('统一编辑暂不支持带键拓扑/电荷的结构，防止转换丢失信息')
    types=d.particles.particle_types;names={t.id:t.name for t in types.types}
    return dict(positions=np.asarray(d.particles.positions).copy(),species=np.array([names[int(t)] for t in types]),cell=np.asarray(d.cell).copy(),pbc=np.array(d.cell.pbc))

def check(g):
    n=len(g['positions'])
    if not 0<n<=5000000 or g['positions'].shape!=(n,3) or not np.isfinite(g['positions']).all():raise ValueError('原子数或坐标无效')
    if g['cell'].shape!=(3,4) or not np.isfinite(g['cell']).all() or abs(np.linalg.det(g['cell'][:,:3]))<1e-9:raise ValueError('模拟盒无效')
    if len(g['species'])!=n or len(g['ids'])!=n or len(set(g['ids']))!=n or len(g['components'])!=n:raise ValueError('原子身份或组件记录不一致')
    from ase.data import atomic_numbers
    if any(s not in atomic_numbers for s in set(g['species'])):raise ValueError('缺少可靠的元素名称')

def load(project):
    p=Path(project);meta=json.loads((p/'structure-state.json').read_text(encoding='utf-8'))
    if sha(p/'structure-state.npz')!=meta['snapshot_sha256'] or sha(p/meta['file'])!=meta['file_sha256']:raise ValueError('当前结构已被外部修改，请重新导入')
    with np.load(p/'structure-state.npz',allow_pickle=False) as data:g={k:data[k] for k in data.files}
    check(g);return g,meta

def commit(project,filename,g=None,parent=None):
    p=Path(project);source=p/filename
    if g is None:
        g=read_geometry(source);n=len(g['positions']);g['ids']=np.arange(1,n+1);g['components']=np.full(n,'component_1')
        if (p/'lammps-check.json').is_file() or (p/'assembly-check.json').is_file():g['pbc']=np.array([False]*3)
        assembly=p/'assembly-check.json'
        if assembly.is_file():
            a=json.loads(assembly.read_text());old,meta=load(Path(a['source']).parent);k=len(old['ids'])
            if n!=k+a['added_atoms'] or not np.allclose(g['positions'][:k],old['positions'],atol=1e-5,rtol=0) or not np.array_equal(g['species'][:k],old['species']):raise ValueError('组件状态与合并结果不一致')
            label='component_'+str(meta['next_component']);g['ids']=np.r_[old['ids'],np.arange(meta['next_id'],meta['next_id']+n-k)];g['components']=np.r_[old['components'],np.full(n-k,label)];parent=str(Path(a['source']).parent)
    check(g)
    temp=p/'structure-state.tmp.npz';np.savez_compressed(temp,**g);temp.replace(p/'structure-state.npz')
    components=[]
    for name in np.unique(g['components']):
        mask=g['components']==name;positions=g['positions'][mask]
        components.append(dict(id=str(name),count=int(mask.sum()),elements=sorted(set(g['species'][mask])),bounds_A=[positions.min(0).tolist(),positions.max(0).tolist()]))
    next_id=int(g['ids'].max())+1;next_component=max(int(x['id'].split('_')[-1]) for x in components)+1
    if parent and (Path(parent)/'structure-state.json').is_file():
        prev=json.loads((Path(parent)/'structure-state.json').read_text());next_id=max(next_id,prev['next_id']);next_component=max(next_component,prev['next_component'])
    meta=dict(version=1,file=filename,file_sha256=sha(source),snapshot_sha256=sha(p/'structure-state.npz'),parent=parent,count=len(g['ids']),components=components,next_id=next_id,next_component=next_component,pbc=g['pbc'].tolist())
    registry=p/'object-registry.json'
    if registry.is_file():meta['object_registry']=json.loads(registry.read_text(encoding='utf-8'))
    tmp=p/'structure-state.tmp.json';tmp.write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(p/'structure-state.json');return meta

if __name__=='__main__':
    import sys
    try:commit(sys.argv[1],sys.argv[2])
    except Exception as error:print('STATE ERROR: '+str(error),flush=True);sys.exit(1)
