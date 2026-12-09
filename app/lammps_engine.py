"""Pinned project-local LAMMPS runtime; callers supply trusted template commands only."""
import os,sys,json
from pathlib import Path
from paths import BASE
RUNTIME=BASE/'lammps-runtime'
def run(project,commands,stem='lammps'):
    project=Path(project).resolve();sys.path.insert(0,str(RUNTIME));os.environ['OMP_NUM_THREADS']='2'
    from lammps import lammps
    script='\n'.join(commands)+'\n';(project/(stem+'.in')).write_text(script,encoding='utf-8')
    previous=Path.cwd();os.chdir(project)
    engine=None
    try:
        engine=lammps(cmdargs=['-log',stem+'.log','-screen','none'])
        for command in commands:engine.command(command)
        return {'version':engine.version(),'atoms':int(engine.get_natoms())}
    finally:
        if engine:engine.close()
        os.chdir(previous)

def restore_type_names(data,mapping):
    for t in data.particles_.particle_types_.types:
        if t.id in mapping:t.name=mapping[t.id]
