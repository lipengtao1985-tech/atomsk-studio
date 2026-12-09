"""Read-only, full-structure OVITO DXA, isolated from the GUI process."""
import hashlib,json,sys
from pathlib import Path
import numpy as np

LATTICES=('FCC','HCP','BCC','CubicDiamond','HexagonalDiamond')

def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def wrapped_edges(points,cell,pbc):
    """Split each polyline edge at periodic boundaries; never bridge the cell."""
    matrix=cell[:,:3];origin=cell[:,3]
    fractional=np.linalg.solve(matrix,(np.asarray(points)-origin).T).T
    edges=[]
    for a,b in zip(fractional[:-1],fractional[1:]):
        delta=b-a;cuts=[0.,1.]
        for axis,periodic in enumerate(pbc):
            if periodic and abs(delta[axis])>1e-12:
                lo,hi=sorted((a[axis],b[axis]))
                for plane in range(int(np.floor(lo))+1,int(np.ceil(hi))):
                    t=(plane-a[axis])/delta[axis]
                    if 1e-10<t<1-1e-10:cuts.append(t)
        cuts=sorted(set(cuts))
        for t0,t1 in zip(cuts[:-1],cuts[1:]):
            shift=np.floor(a+(t0+t1)*.5*delta)*np.asarray(pbc,dtype=int)
            edges.extend(((matrix@(a+t0*delta-shift)+origin).tolist(),(matrix@(a+t1*delta-shift)+origin).tolist()))
    return edges

def analyze(source,lattice):
    from ovito.io import import_file
    from ovito.modifiers import DislocationAnalysisModifier
    if lattice not in LATTICES:raise ValueError('Unsupported DXA lattice')
    before=digest(source)
    pipeline=import_file(str(source));pipeline.modifiers.append(DislocationAnalysisModifier(input_crystal_structure=getattr(DislocationAnalysisModifier.Lattice,lattice)))
    data=pipeline.compute();cell=np.asarray(data.cell)
    segments=[]
    for line in data.dislocations.segments:
        segments.append(dict(id=int(line.id),length_A=float(line.length),burgers_reference=np.asarray(line.true_burgers_vector).tolist(),burgers_spatial=np.asarray(line.spatial_burgers_vector).tolist(),edges=wrapped_edges(line.points,cell,data.cell.pbc)))
    if digest(source)!=before:raise ValueError('Source changed during DXA')
    attributes={k:float(v) for k,v in data.attributes.items() if k.startswith('DislocationAnalysis.')}
    return dict(source_file=str(Path(source).resolve()),sha256=before,lattice=lattice,count=data.particles.count,segments=segments,attributes=attributes,total_length_A=float(data.attributes['DislocationAnalysis.total_line_length']),pbc=list(data.cell.pbc))

if __name__=='__main__':
    try:
        result=analyze(sys.argv[1],sys.argv[2]);Path(sys.argv[3]).write_text(json.dumps(result,allow_nan=False),encoding='utf-8')
    except Exception as error:
        print(str(error),file=sys.stderr);sys.exit(1)
