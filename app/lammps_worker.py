"""Validated Atomsk -> LAMMPS template operations -> OVITO inspection."""
import sys,json,math,shutil
from pathlib import Path
import numpy as np
from ovito.io import import_file,export_file
from lammps_engine import run,RUNTIME,restore_type_names
from preview import inspect_structure

def number(value,lo,hi,label):
    value=float(value)
    if not math.isfinite(value) or not lo<=value<=hi:raise ValueError(label+'参数超出范围')
    return value

def execute(project,filename,job):
    project=Path(project);data=import_file(str(project/filename),sort_particles=True).compute()
    old=np.asarray(data.particles.positions).copy();types={t.id:t.name for t in data.particles.particle_types.types}
    oldtypes=np.asarray(data.particles.particle_types).copy()
    if not types or any(not name.isalpha() for name in types.values()):raise ValueError('缺少元素类型映射')
    cell=np.asarray(data.cell).copy()
    reboxed=not np.allclose(cell[:,:3],np.diag(np.diag(cell[:,:3])))
    if reboxed:
        lo=old.min(0)-2;hi=old.max(0)+2
        cell=np.column_stack([np.diag(hi-lo),lo]);data.cell_[...]=cell
    mode=job['template'];commands=['units metal','atom_style atomic','boundary f f f'];expected=None
    if mode=='wave_surface':
        amplitude=number(job.get('amplitude_A',2),0,100,'振幅');wave=number(job.get('wavelength_A',20),.1,10000,'波长')
        expected=old.copy();expected[:,2]+=amplitude*np.sin(2*np.pi*old[:,0]/wave)
        lo=np.minimum(cell[:,3],expected.min(0)-2);hi=np.maximum(cell[:,3]+np.diag(cell[:,:3]),expected.max(0)+2);data.cell_[...]=np.column_stack([np.diag(hi-lo),lo])
        commands+=['read_data lammps-input.data',f'variable wave atom "{amplitude:.12g}*sin(2*PI*x/{wave:.12g})"','displace_atoms all move 0 0 v_wave units box']
    elif mode=='region_geometry':
        radius=number(job.get('radius_A',10),.1,1000,'半径');center=(old.min(0)+old.max(0))/2
        if radius>min(np.diag(cell[:,:3]))/2:raise ValueError('球半径超出母体盒；先扩大Atomsk母体')
        mask=np.linalg.norm(old-center,axis=1)<=radius+1e-8;expected=old[mask]
        commands+=['read_data lammps-input.data','region outside sphere '+' '.join(f'{x:.12g}' for x in center)+f' {radius:.12g} side out units box','delete_atoms region outside compress no']
    elif mode=='relax_interface':
        if set(types.values())!={'Cu'}:raise ValueError('自动弛豫目前只开放已验证的纯Cu EAM模板；混合元素需要登记适用势函数，不能猜测交互参数')
        lo=np.minimum(cell[:,3],old.min(0)-8);hi=np.maximum(cell[:,3]+np.diag(cell[:,:3]),old.max(0)+8)
        data.cell_[...]=np.column_stack([np.diag(hi-lo),lo])
        source=RUNTIME/'lammps/share/lammps/potentials/Cu_u3.eam'
        if not source.is_file():source=RUNTIME/'lammps/share/lammps/bench/Cu_u3.eam'
        shutil.copy2(source,project/'Cu_u3.eam')
        commands+=['read_data lammps-input.data','pair_style eam','pair_coeff * * Cu_u3.eam','neighbor 2.0 bin','neigh_modify every 1 delay 0 check yes','thermo 1','thermo_style custom step atoms pe fmax','min_style cg','minimize 1.0e-8 1.0e-6 1000 10000']
    else:raise ValueError('未知的可执行LAMMPS模板')
    export_file(data,str(project/'lammps-input.data'),'lammps/data',atom_style='atomic')
    commands+=['write_data lammps-raw.data nocoeff']
    result=run(project,commands)
    output=import_file(str(project/'lammps-raw.data'),sort_particles=True).compute();restore_type_names(output,types)
    actual=np.asarray(output.particles.positions)
    if not len(actual) or not np.isfinite(actual).all():raise ValueError('LAMMPS结果为空或坐标无效')
    if expected is not None and (actual.shape!=expected.shape or not np.allclose(actual,expected,atol=1e-6,rtol=0)):raise ValueError('LAMMPS几何结果未通过逐原子坐标验收')
    wanted=oldtypes[mask] if mode=='region_geometry' else oldtypes
    if not np.array_equal(np.asarray(output.particles.particle_types),wanted):raise ValueError('元素类型或数量变化不符合要求')
    export_file(output,str(project/'lammps-result.lmp'),'lammps/data',atom_style='atomic')
    summary=inspect_structure(project/'lammps-result.lmp');(project/'check-998.json').write_text(json.dumps(summary),encoding='utf-8')
    result.update(reboxed_without_moving_atoms=reboxed,template=mode,input=filename,output='lammps-result.lmp',count=summary['count'],geometry_verified=expected is not None,forcefield='Cu_u3.eam (LAMMPS bundled example)' if mode=='relax_interface' else None,relaxation=mode=='relax_interface')
    if mode=='relax_interface':
        import re
        rows=[]
        for line in (project/'lammps.log').read_text(errors='replace').splitlines():
            parts=line.split()
            if len(parts)==4:
                try:
                    values=list(map(float,parts))
                    if int(values[1])==len(old):rows.append(values)
                except ValueError:pass
        if not rows:raise ValueError('未取得最小化能量与力的验收数据')
        if rows[-1][2]>rows[0][2]+1e-7:raise ValueError('最小化后能量升高，拒绝接受')
        result.update(energy_initial=rows[0][2],energy_final=rows[-1][2],max_force=rows[-1][3],force_tolerance_met=rows[-1][3]<=1e-6,isolated_boundary='f f f; added 8 Angstrom margin')
    (project/'lammps-check.json').write_text(json.dumps(result,indent=2),encoding='utf-8');return result
if __name__=='__main__':
    try:execute(Path(sys.argv[1]),sys.argv[2],json.loads((Path(sys.argv[1])/'lammps-job.json').read_text(encoding='utf-8')))
    except Exception as e:print('LAMMPS ERROR: '+str(e),flush=True);sys.exit(1)
