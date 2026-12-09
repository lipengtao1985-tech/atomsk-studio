"""Isolated GUI construction and ASE/OVITO roundtrip; no AI/service startup."""
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['ATOMSK_RENDERER'] = 'cpu'
sys.path.insert(0, str(ROOT/'app'))

def main():
    with tempfile.TemporaryDirectory(prefix='atomsk-release-') as temp:
        os.environ['ATOMSK_STUDIO_DATA'] = temp
        from PySide6.QtWidgets import QApplication
        from app import Window
        from paths import PROJECTS
        app = QApplication([])
        window = Window()
        from ase.build import bulk
        from ase.io import write, read
        atoms = bulk('Cu', 'fcc', a=3.615, cubic=True).repeat((4, 4, 4))
        atoms.pbc = False
        xyz = Path(temp)/'cu.xyz'
        data = Path(temp)/'cu.data'
        write(xyz, atoms, format='extxyz')
        write(data, atoms, format='lammps-data', atom_style='atomic')
        assert len(read(xyz)) == 256
        assert len(read(data, format='lammps-data', atom_style='atomic')) == 256
        from ovito.io import import_file
        assert import_file(str(xyz)).compute().particles.count == 256
        assert PROJECTS.parent == Path(temp)
        report = {'passed': True, 'gui_constructed': True, 'atoms': 256,
                  'isolated_venv': sys.prefix != sys.base_prefix,
                  'python_version': sys.version.split()[0],
                  'exports_read_back': ['extxyz', 'lammps atomic'],
                  'ovito_readback': True, 'isolated_user_data': True,
                  'gpu_tested': False, 'ai_end_to_end_tested': False,
                  'fresh_windows_vm': False}
        print(json.dumps(report, indent=2))
        (ROOT/'clean-environment-test.json').write_text(json.dumps(report, indent=2))
        window.deleteLater()
        app.processEvents()

if __name__ == '__main__':
    main()
