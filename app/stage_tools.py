"""Bounded helper tasks run outside the UI process; no shell execution."""
import sys,shutil
from pathlib import Path
import numpy as np

def run(args):
    if args[0]=='copy':
        source=Path(args[1]);target=Path(args[2])
        if target.name!=str(target) or not target.name.isascii():raise ValueError('Invalid project asset name')
        with source.open('rb') as inp,target.open('wb') as out:shutil.copyfileobj(inp,out,1024*1024)
        print('Imported asset:',target)
    elif args[0]=='check_poscar':
        if Path('POSCAR').exists():raise ValueError('Existing POSCAR in project: rename it before export to preserve previous data.')
    elif args[0]=='collect_poscar':
        target=Path(args[1])
        if target.name!=str(target) or not target.name.isascii() or target.exists():raise ValueError('Invalid or existing POSCAR checkpoint target')
        Path('POSCAR').rename(target);print('Stored VASP checkpoint:',target)
    elif args[0]=='interface':
        from ovito.io import import_file
        a=import_file(args[1]).compute();b=import_file(args[2]).compute();axis='xyz'.index(args[3]);ca=np.asarray(a.cell)[:,:3];cb=np.asarray(b.cell)[:,:3]
        for c in [ca,cb]:
            if not np.allclose(c,np.diag(np.diag(c)),atol=1e-7) or np.any(np.diag(c)<=0):raise ValueError('Interface import requires positive orthogonal cells')
        other=[i for i in range(3) if i!=axis]
        if not np.allclose(ca[:,other],cb[:,other],rtol=1e-6,atol=1e-5):raise ValueError('In-plane cell sizes do not match. Prepare commensurate slabs before merging; automatic straining is disabled.')
        print('Interface in-plane periodicity check passed')
    else:raise ValueError('Unknown helper task')

if __name__=='__main__':
    try:run(sys.argv[1:])
    except Exception as e:print('ERROR:',e,flush=True);sys.exit(1)
