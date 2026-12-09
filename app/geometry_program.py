"""Bounded geometry instruction set: no eval, exec, shell, imports or file paths in plans."""
import numpy as np
from scipy.spatial import cKDTree
from ase.build import bulk,nanotube
from ase.data import atomic_numbers

BUILD={'ase_crystal','ase_nanotube'}
EDIT={'crop_region','place_relative','clean_overlap'}
VEC={'type':'array','items':{'type':'number'},'minItems':3,'maxItems':3}
PARAMS={
 'center_from_step':{'type':'integer','minimum':0,'maximum':31},
 'lattice':{'type':'string','enum':['fcc','bcc','diamond','hcp','sc']},
 'c':{'type':'number','minimum':1,'maximum':30},
 'shape':{'type':'string','enum':['sphere','cylinder','box']},
 'keep':{'type':'string','enum':['inside','outside']},
 'extent':{'type':'array','items':{'type':'number','exclusiveMinimum':0,'maximum':10000},'minItems':3,'maxItems':3},
 'reference':{'type':'string','minLength':1,'maxLength':80},
 'cutoff':{'type':'number','exclusiveMinimum':0,'maximum':5},
 'length':{'type':'number','minimum':2,'maximum':500},
}
REQUIRED={'ase_crystal':{'element','lattice','a','repeat'},'ase_nanotube':{'chirality','length'},'crop_region':{'shape','keep'},'place_relative':{'reference','axis','side','gap'},'clean_overlap':{'reference','cutoff'}}
ALLOWED={
 'ase_crystal':REQUIRED['ase_crystal']|{'c','periodic','gap','axis','side'},
 'ase_nanotube':REQUIRED['ase_nanotube']|{'bond','periodic','gap','axis','side'},
 'crop_region':REQUIRED['crop_region']|{'radius','center','axis','extent','center_from_step'},
 'place_relative':REQUIRED['place_relative'],
 'clean_overlap':REQUIRED['clean_overlap'],
}
def fixed_center(project,step,target):
    from pathlib import Path
    with np.load(Path(project)/f'step-{step}.npz',allow_pickle=False) as data:
        mask=np.ones(len(data['ids']),bool) if target=='all' else data['components']==target
        positions=data['positions'][mask]
        if not len(positions):raise ValueError('固定中心引用的步骤没有该对象')
        return ((positions.min(0)+positions.max(0))/2).tolist()
RULES='''通用受限建模程序（逐步组合，不执行任意Python）：
ase_crystal(target=new,element元素符号,lattice=fcc/bcc/diamond/hcp/sc,a晶格常数Å,repeat三个整数,c仅hcp可选,periodic默认false)建立任意合法元素的指定晶格，晶格常数必须有来源，不凭空声称稳定相；常规晶胞用于fcc/bcc/diamond，hcp用六方晶胞。
ase_nanotube(target=new,chirality=[n,m],length目标长度Å,bond默认1.42,periodic默认false)创建开口单壁碳管，管轴z，按完整轴向周期取整。
crop_region(target对象,shape=sphere/cylinder/box,keep=inside/outside,radius球/柱半径,axis圆柱轴默认z,extent盒三个边长,center可选默认目标包围盒中心)保留区域内/外原子。圆柱沿指定轴贯通。球粒、空心球、纳米线、孔洞和复杂形状可多次裁剪得到，其他对象不变。
place_relative(target对象,reference另一个对象,axis=x/y/z,side=+1/-1,gap表面间距Å)将目标在参考对象上方/旁边定位，横向中心对齐；计算实际表面间距，不猜坐标。仅非周期。
clean_overlap(target被清理对象,reference保持不变的另一个对象,cutoff阈值Å)只删除目标内离参考原子小于阈值的原子；不会修改参考对象。
创建操作可添加name字段给对象命名，例如name=gold_particle；后续target/reference直接用该名称或唯一元素名，不猜组件编号。两个同元素对象必须用不同name。多组件构造器的子对象通过元素名或name:Cu引用。全部步骤构成受限程序，可反复组合上述操作与已有工具。'''

def build(op,p):
    if op=='ase_crystal':
        if p['element'] not in atomic_numbers:raise ValueError('未知元素')
        if int(np.prod(p['repeat']))*8>500000:raise ValueError('单次晶体创建上限50万原子')
        kwargs=dict(a=p['a'])
        if p['lattice']=='hcp':
            if 'c' in p:kwargs['c']=p['c']
        elif 'c' in p:raise ValueError('参数c只用于hcp')
        else:kwargs['cubic']=True
        atoms=bulk(p['element'],p['lattice'],**kwargs).repeat(p['repeat'])
        atoms.pbc=p.get('periodic',False)
    else:
        n,m=p['chirality']
        if not 1<=n<=30 or not 0<=m<=n:raise ValueError('碳管要求1<=n<=30且0<=m<=n')
        bond=p.get('bond',1.42);unit=nanotube(n,m,bond=bond)
        repeats=max(1,round(p['length']/unit.cell[2,2]));atoms=nanotube(n,m,length=repeats,bond=bond)
        atoms.center(vacuum=8,axis=(0,1));atoms.pbc=[False,False,p.get('periodic',False)]
        if not p.get('periodic',False):atoms.center(vacuum=4,axis=2)
    return dict(positions=atoms.positions.copy(),species=np.array(atoms.get_chemical_symbols()),cell=np.column_stack([atoms.cell.array.T,np.zeros(3)]),pbc=np.array(atoms.pbc),components=np.ones(len(atoms),int)),dict(engine='ASE',operation=op,parameters=p,count=len(atoms))

def apply(g,op,mask,p):
    positions=g['positions'];selected=positions[mask]
    report={'operation':op,'selected_before':int(mask.sum())}
    if op=='crop_region':
        center=np.array(p.get('center',(selected.min(0)+selected.max(0))/2));delta=positions-center
        if p['shape']=='sphere':inside=np.linalg.norm(delta,axis=1)<=p['radius']
        elif p['shape']=='cylinder':inside=np.linalg.norm(np.delete(delta,'xyz'.index(p.get('axis','z')),axis=1),axis=1)<=p['radius']
        else:inside=np.all(abs(delta)<=np.array(p['extent'])/2,axis=1)
        keep=~mask | (inside if p['keep']=='inside' else ~inside)
        report.update(center_A=center.tolist(),removed=int((~keep).sum()))
    else:
        ref=g['components']==p['reference']
        if not ref.any() or np.any(ref&mask):raise ValueError('参考对象必须存在且与目标不同')
        if op=='place_relative':
            if g['pbc'].any():raise ValueError('相对定位暂限非周期对象')
            xyz=positions[ref];axis='xyz'.index(p['axis']);side=p['side']
            delta=(xyz.min(0)+xyz.max(0)-selected.min(0)-selected.max(0))/2
            delta[axis]=xyz[:,axis].max()+p['gap']-selected[:,axis].min() if side==1 else xyz[:,axis].min()-p['gap']-selected[:,axis].max()
            positions[mask]+=delta
            measured=positions[mask,axis].min()-xyz[:,axis].max() if side==1 else xyz[:,axis].min()-positions[mask,axis].max()
            if not np.isclose(measured,p['gap'],atol=1e-8):raise ValueError('相对间距验收失败')
            # Finite common box contains all atoms after relocation.
            lo=positions.min(0)-3;hi=positions.max(0)+3;g['cell']=np.column_stack([np.diag(hi-lo),lo])
            report.update(measured_gap_A=float(measured),translation_A=delta.tolist());return report
        if g['pbc'].any():raise ValueError('跨周期重叠清理尚未支持，不能忽略周期像')
        distance=cKDTree(positions[ref]).query(positions[mask])[0]
        keep=np.ones(len(positions),bool);keep[np.where(mask)[0][distance<p['cutoff']]]=False
        report['removed']=int((~keep).sum())
    if not np.any(keep&mask):raise ValueError('操作将删除整个目标对象，请明确使用remove')
    for key in ['positions','species','ids','components']:g[key]=g[key][keep]
    report['selected_after']=int(np.sum(keep&mask));return report
