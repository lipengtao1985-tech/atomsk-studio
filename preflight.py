import importlib.util,json,sys,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'app'))
from paths import DATA,ENGINE,DOC
core=['PySide6','numpy','scipy','ase','ovito','requests','jsonschema','bs4','OpenGL']
found={n:importlib.util.find_spec(n) is not None for n in core}
from material_runtime import capabilities
optional=capabilities();optional['lammps']=importlib.util.find_spec('lammps') is not None
report={'core_modules_discovered':found,'optional_modules_discovered':optional,'atomsk_available':ENGINE.is_file(),'manuals_available':(DOC/'index.html').is_file(),'data_directory':str(DATA),'note':'Module discovery is not DLL/import or model validation. Ollama not started.'}
print(json.dumps(report,indent=2))
sys.exit(0 if all(found.values()) else 1)
