"""Merge an independently built component without changing existing atom coordinates."""
import json,sys,subprocess,hashlib
from pathlib import Path
import numpy as np
from ovito.io import import_file,export_file
from preview import inspect_structure
from paths import ENGINE

def combine(project,spec,newfile):
    project=Path(project);source=Path(spec['source']);before=hashlib.sha256(source.read_bytes()).hexdigest()
    if before!=spec['sha256']:raise ValueError('前一步结构已改变，停止合并')
    base=import_file(str(source)).compute();added=import_file(str(project/newfile)).compute()
    old=np.asarray(base.particles.positions).copy();p=np.asarray(added.particles.positions).copy();cell=np.asarray(base.cell)
    if not np.allclose(cell[:,:3],np.diag(np.diag(cell[:,:3]))):raise ValueError('当前增量定位仅支持正交盒；原结构保留')
    axis='xyz'.index(spec['axis']);gap=float(spec['gap_A']);delta=old.mean(0)-p.mean(0)
    delta[axis]=(old[:,axis].max()+gap-p[:,axis].min()) if spec['side']==1 else (old[:,axis].min()-gap-p[:,axis].max())
    p+=delta;added.particles_.positions_[:]=p
    lo=np.minimum(cell[:,3],np.minimum(old.min(0),p.min(0))-2)
    hi=np.maximum(cell[:,3]+np.diag(cell[:,:3]),np.maximum(old.max(0),p.max(0))+2)
    common=np.column_stack([np.diag(hi-lo),lo])
    for d in [base,added]:d.cell_[...]=common
    export_file(base,str(project/'preserved_base.lmp'),'lammps/data',atom_style='atomic');export_file(added,str(project/'placed_component.lmp'),'lammps/data',atom_style='atomic')
    target=project/'combined.lmp'
    from lammps_engine import run,restore_type_names
    mapping={t.id:t.name for t in base.particles.particle_types.types}
    offset=max(mapping);new_mapping={t.id:t.name for t in added.particles.particle_types.types}
    mapping.update({i+offset:n for i,n in new_mapping.items()})
    run(project,['units metal','atom_style atomic','boundary f f f',f'read_data preserved_base.lmp extra/atom/types {max(new_mapping)} group original',f'read_data placed_component.lmp add append offset {offset} 0 0 0 0 group added','write_data merged-raw.data nocoeff'],stem='assembly-lammps')
    merged_data=import_file(str(project/'merged-raw.data'),sort_particles=True).compute();restore_type_names(merged_data,mapping)
    export_file(merged_data,str(target),'lammps/data',atom_style='atomic')
    merged=import_file(str(target)).compute();positions=np.asarray(merged.particles.positions)
    def names(d):
        t=d.particles.particle_types;lookup={x.id:x.name for x in t.types};return [lookup[int(x)] for x in t]
    if len(positions)!=len(old)+len(p) or not np.allclose(positions[:len(old)],old,atol=1e-5,rtol=0) or names(merged)[:len(old)]!=names(base):raise ValueError('旧结构保留检查失败，拒绝接受合并结果')
    if not np.allclose(positions[len(old):],p,atol=1e-5,rtol=0):raise ValueError('新增结构定位检查失败')
    actual_gap=(positions[len(old):,axis].min()-positions[:len(old),axis].max()) if spec['side']==1 else (positions[:len(old),axis].min()-positions[len(old):,axis].max())
    if abs(actual_gap-gap)>1e-5:raise ValueError('合并后表面间距不符合要求')
    if hashlib.sha256(source.read_bytes()).hexdigest()!=before:raise ValueError('源文件发生变化')
    summary=inspect_structure(target);(project/'check-999.json').write_text(json.dumps(summary),encoding='utf-8')
    audit={'engine':'LAMMPS read_data add append','source':str(source),'source_sha256':before,'old_atoms':len(old),'added_atoms':len(p),'total':len(positions),'old_coordinates_preserved':True,'common_cell':common.tolist(),'axis':spec['axis'],'gap_A':gap,'measured_gap_A':actual_gap,'output':'combined.lmp'}
    (project/'assembly-check.json').write_text(json.dumps(audit,indent=2),encoding='utf-8');return summary
if __name__=='__main__':
    try:combine(Path(sys.argv[1]),json.loads((Path(sys.argv[1])/'incremental.json').read_text(encoding='utf-8')),sys.argv[2])
    except Exception as e:print(str(e),flush=True);sys.exit(1)
