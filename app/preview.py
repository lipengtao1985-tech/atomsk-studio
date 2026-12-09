import sys,json,hashlib,numpy as np
from pathlib import Path

def inspect_structure(path,cache_dir=None):
    from ovito.io import import_file
    d=import_file(str(path)).compute()
    p=np.asarray(d.particles.positions)
    ids=np.linspace(0,len(p)-1,min(12000,len(p)),dtype=int)
    g=d.particles.get('grainID',d.particles.get('Grain'))
    cell=np.asarray(d.cell)
    if not len(p) or not np.isfinite(p).all() or not np.isfinite(cell).all() or abs(np.linalg.det(cell[:,:3]))<1e-9:
        raise ValueError('Empty atoms, non-finite coordinates or singular cell')
    types=d.particles.particle_types
    names={t.id:t.name or str(t.id) for t in types.types}
    unique,counts=np.unique(np.asarray(types),return_counts=True)
    composition={names[int(k)]:int(v) for k,v in zip(unique,counts)}
    digest=hashlib.sha256()
    with open(path,'rb') as source:
        for chunk in iter(lambda:source.read(1024*1024),b''):digest.update(chunk)
    gpu_cache=None
    if len(p)>12000:
        folder=Path(cache_dir) if cache_dir else Path(path).parent
        gpu_cache=folder/('geometry-'+digest.hexdigest()[:16]+'.npz')
        lookup={int(t):i for i,t in enumerate(unique)}
        if not gpu_cache.is_file():np.savez(gpu_cache,points=p.astype(np.float32),types=np.array([lookup[int(t)] for t in types],dtype=np.int32),names=np.array([names[int(t)] for t in unique]),grains=np.asarray(g,dtype=np.int32) if g is not None else np.ones(len(p),dtype=np.int32))
    return dict(source_file=str(Path(path).resolve()),gpu_geometry=str(gpu_cache.resolve()) if gpu_cache else None,count=len(p),cell=cell.tolist(),points=p[ids].tolist(),species=[names[int(t)] for t in np.asarray(types)[ids]],grains=np.asarray(g)[ids].tolist() if g is not None else [1]*len(ids),composition=composition,finite=True,volume_A3=abs(float(np.linalg.det(cell[:,:3]))),bounds_A=[p.min(axis=0).tolist(),p.max(axis=0).tolist()],sha256=digest.hexdigest())

if __name__=='__main__':
    from pathlib import Path
    data=inspect_structure(sys.argv[1],Path(sys.argv[2]).parent)
    with open(sys.argv[2],'w',encoding='utf-8') as target:json.dump(data,target,allow_nan=False)
