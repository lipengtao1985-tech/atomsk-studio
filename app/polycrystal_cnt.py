"""Finite BCC-Fe/FCC-Cu Voronoi composite. Geometry only, no force field."""
import json
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from ase import Atoms
from ase.build import nanotube
from ase.io import write

def build(p,folder):
    box=np.array(p.get('box',[120,120,120]),float);ng=p.get('grains',12)
    seed=p.get('seed',20261130);rng=np.random.default_rng(seed)
    if ng%2:raise ValueError('双相示例要求偶数晶粒，两相各半')
    bond=p.get('bond',1.42);n,m=p.get('chirality',[10,10]);length=p.get('tube_length',100)
    unit=nanotube(n,m,length=1,bond=bond);period=float(unit.cell[2,2]);repeats=max(1,round(length/period))
    tube=nanotube(n,m,length=repeats,bond=bond);tube.pbc=False
    tube.positions-= (tube.positions.min(0)+tube.positions.max(0))/2
    tube.positions+=box/2
    tube_tree=cKDTree(tube.positions)
    nearest=tube_tree.query(tube.positions,k=2)[0][:,1]
    coordination=np.array([len(v)-1 for v in tube_tree.query_ball_point(tube.positions,bond*1.15)])
    inner=(tube.positions[:,2]>tube.positions[:,2].min()+2*bond)&(tube.positions[:,2]<tube.positions[:,2].max()-2*bond)
    if nearest.min()<bond*.9 or not np.all(coordination[inner]==3) or np.any(coordination==0):raise ValueError('碳管完整性检查失败')
    radius=float(np.linalg.norm(tube.positions[:,:2]-box[:2]/2,axis=1).mean())
    hole=radius+p.get('clearance',2.5)
    if tube.positions[:,2].min()<2 or tube.positions[:,2].max()>box[2]-2 or hole>min(box[:2])*.3:raise ValueError('碳管与盒尺寸不兼容，需保留端部和径向金属空间')
    # Stratified centers avoid a small or empty grain; arbitrary counts use rejection sampling.
    if ng==12:
        centers=(np.indices((3,2,2)).reshape(3,-1).T+.5+rng.uniform(-.22,.22,(12,3)))/[3,2,2]*box
    else:
        centers=[]
        for _ in range(10000):
            c=rng.uniform(.08,.92,3)*box
            if not centers or np.min(np.linalg.norm(np.array(centers)-c,axis=1))>min(box)*.22:centers.append(c)
            if len(centers)==ng:break
        if len(centers)!=ng:raise ValueError('给定盒内无法生成足够分离的晶粒中心')
        centers=np.array(centers)
    phases=np.array(['Fe']*(ng//2)+['Cu']*(ng//2));rng.shuffle(phases)
    tree=cKDTree(centers);rotations=Rotation.random(ng,random_state=rng).as_matrix()
    vertices=np.array(np.meshgrid(*[[0,x] for x in box],indexing='ij')).reshape(3,-1).T
    positions=[];labels=[];records=[]
    for i,(center,rotation,element) in enumerate(zip(centers,rotations,phases)):
        a=p.get('a_fe',2.866) if element=='Fe' else p.get('a_cu',3.615)
        basis=np.array([[0,0,0],[.5,.5,.5]]) if element=='Fe' else np.array([[0,0,0],[0,.5,.5],[.5,0,.5],[.5,.5,0]])
        local=(vertices-center)@rotation;lo=np.floor(local.min(0)/a).astype(int)-1;hi=np.ceil(local.max(0)/a).astype(int)+1
        grid=np.array(np.meshgrid(*[np.arange(l,h+1) for l,h in zip(lo,hi)],indexing='ij')).reshape(3,-1).T
        xyz=((grid[:,None,:]+basis)*a).reshape(-1,3)@rotation.T+center
        xyz=xyz[np.all((xyz>=0)&(xyz<box),axis=1)]
        xyz=xyz[tree.query(xyz)[1]==i]
        positions.append(xyz);labels.append(np.full(len(xyz),i+1))
        records.append(dict(grain=i+1,element=str(element),lattice='BCC' if element=='Fe' else 'FCC',a_A=a,center_A=center.tolist(),rotation_local_to_global=rotation.tolist(),count_initial=len(xyz)))
        print(f'Voronoi grain {i+1}/{ng}: {element} {len(xyz)}',flush=True)
    pos=np.concatenate(positions);grain=np.concatenate(labels);species=phases[grain-1]
    def checkpoint(name,xyz,sym,ids):
        atoms=Atoms(symbols=sym.tolist(),positions=xyz,cell=box,pbc=False);atoms.new_array('grain_id',ids)
        write(str(folder/name),atoms,format='extxyz')
    checkpoint('01-metal.xyz',pos,species,grain)
    # Remove cross-grain overlaps only; no carbon exists in this operation.
    cutoff=p.get('cleanup',2.0);pairs=cKDTree(pos).query_pairs(cutoff,output_type='ndarray')
    pairs=pairs[grain[pairs[:,0]]!=grain[pairs[:,1]]];drop=np.zeros(len(pos),bool)
    for i,j in pairs:
        if not drop[i] and not drop[j]:drop[j]=True
    removed_cleanup={e:int(np.sum(drop&(species==e))) for e in ['Fe','Cu']}
    pos,species,grain=pos[~drop],species[~drop],grain[~drop]
    checkpoint('02-clean-metal.xyz',pos,species,grain)
    radial=np.linalg.norm(pos[:,:2]-box[:2]/2,axis=1);cut=radial<hole
    removed_hole={e:int(np.sum(cut&(species==e))) for e in ['Fe','Cu']}
    pos,species,grain=pos[~cut],species[~cut],grain[~cut]
    checkpoint('03-holed-metal.xyz',pos,species,grain)
    write(str(folder/'04-tube.xyz'),tube,format='extxyz')
    distance=float(cKDTree(pos).query(tube.positions)[0].min())
    if distance<p.get('clearance',2.5)-1e-6:raise ValueError('金属—碳距离未达到指定间隙')
    xyz=np.r_[pos,tube.positions];sym=np.r_[species,np.full(len(tube),'C')];groups=np.r_[grain,np.full(len(tube),ng+1)]
    if len(np.unique(grain))!=ng:raise ValueError('清理后出现空晶粒')
    checkpoint('05-composite.xyz',xyz,sym,groups)
    np.savetxt(folder/'atom-grains.csv',np.column_stack([np.arange(1,len(xyz)+1),groups]),fmt='%d',delimiter=',',header='file_atom_id,grain_id',comments='')
    # Independent topology classification, excluding surfaces, hole and grain boundaries.
    from ovito.io import import_file
    from ovito.modifiers import CommonNeighborAnalysisModifier
    pipe=import_file(str(folder/'05-composite.xyz'));pipe.modifiers.append(CommonNeighborAnalysisModifier());data=pipe.compute()
    structure=np.asarray(data.particles['Structure Type'])[:len(pos)]
    own=centers[grain-1];own_d=np.sum((pos-own)**2,axis=1);margin=np.full(len(pos),np.inf)
    for j,c in enumerate(centers):
        separation=np.linalg.norm(c-own,axis=1);mask=separation>1e-8
        values=np.full(len(pos),np.inf);values[mask]=(np.sum((pos[mask]-c)**2,axis=1)-own_d[mask])/(2*separation[mask]);margin=np.minimum(margin,values)
    interior=(margin>6)&(pos.min(1)>6)&((box-pos).min(1)>6)&(np.linalg.norm(pos[:,:2]-box[:2]/2,axis=1)>hole+6)
    verification={}
    for e,code in [('Fe',3),('Cu',1)]:
        mask=interior&(species==e);fraction=float(np.mean(structure[mask]==code)) if mask.any() else 0
        verification[e]=dict(interior_atoms=int(mask.sum()),expected_structure='BCC' if e=='Fe' else 'FCC',recognized_fraction=fraction)
        if mask.sum()<20 or fraction<.95:raise ValueError('晶粒内部晶格验收失败：'+e)
    for r in records:r['count_final']=int(np.sum(grain==r['grain']))
    samples=rng.uniform(0,1,(100000,3))*box;owners=tree.query(samples)[1]
    fractions={e:float(np.mean(phases[owners]==e)) for e in ['Fe','Cu']}
    report=dict(engine='ASE + SciPy + OVITO',operation='polycrystal_cnt',parameters=p,seed=seed,box_A=box.tolist(),pbc=[False]*3,grains=records,estimated_voronoi_volume_fraction=fractions,volume_fraction_samples=100000,removed_cleanup=removed_cleanup,removed_hole=removed_hole,cleanup_A=cutoff,tube=dict(chirality=[n,m],bond_A=bond,radius_A=radius,repeat_period_A=period,repeats=repeats,axial_repeat_length_A=period*repeats,atomic_span_A=float(np.ptp(tube.positions[:,2])),atoms=len(tube),open_ends=True),min_metal_carbon_A=distance,hole_radius_A=hole,counts={e:int(np.sum(sym==e)) for e in ['Fe','Cu','C']},crystal_validation=verification,relaxed=False)
    report['tube']['integrity']={'nearest_CC_range_A':[float(nearest.min()),float(nearest.max())],'interior_threefold_verified':True,'isolated_atoms':0,'unpassivated_end_coordination':{str(k):int(np.sum(coordination==k)) for k in np.unique(coordination)}}
    (folder/'audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    g=dict(positions=xyz,species=sym,cell=np.column_stack([np.diag(box),np.zeros(3)]),pbc=np.array([False]*3),components=groups)
    np.savez_compressed(folder/'output.npz',**g)
    return g,report
