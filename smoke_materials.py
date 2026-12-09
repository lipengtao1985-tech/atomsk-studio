import json
import os
from pathlib import Path
import sys
import tempfile
import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'app'))

with tempfile.TemporaryDirectory(prefix='materials-release-') as temp:
    os.environ['ATOMSK_STUDIO_DATA'] = temp
    from material_runtime import invoke, capabilities
    assert all(capabilities().values()), capabilities()
    g, audit = invoke('pmg_bulk', {'material': 'Cu', 'repeat': [3,3,3], 'periodic': False}, Path(temp)/'bulk')
    assert len(g['positions']) == 108
    g['ids'] = np.arange(1, 109)
    edited, deletion = invoke('am_vacancy', {}, Path(temp)/'vacancy', g)
    assert len(edited['positions']) == 107
    kept = np.isin(g['ids'], edited['ids'])
    assert np.array_equal(g['positions'][kept], edited['positions'])
    report = {'passed': True, 'pymatgen_atoms': 108, 'atomman_atoms_after_vacancy': 107,
              'remaining_coordinates_preserved': True, 'fresh_windows_vm': False}
    (ROOT/'materials-smoke.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
