"""Independent geometry audit of checkpoints and actual delivered files.

This audits execution against a plan, not whether the plan understood all prose.
It never calls a model or modifies a structure. Distances are Cartesian and are
explicitly not minimum-image distances when periodic boundaries are present.
"""
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree


def snapshot(path):
    with np.load(path, allow_pickle=False) as data:
        return {key: data[key].copy() for key in data.files}


def distance_report(g, cutoff=1.5):
    if not np.isfinite(cutoff) or cutoff <= 0:
        raise ValueError('Distance cutoff must be positive and finite')
    positions = np.asarray(g['positions'])
    tree = cKDTree(positions)
    minimum = None if len(positions) < 2 else float(tree.query(positions, k=2)[0][:, 1].min())
    # count_neighbors counts self-pairs and both pair orientations. nextafter
    # enforces a strictly-less-than threshold without materializing O(N^2) pairs.
    pairs = (int(tree.count_neighbors(tree, np.nextafter(cutoff, -np.inf))) - len(positions)) // 2
    return dict(min_cartesian_distance_A=minimum, cutoff_A=cutoff,
                pairs_strictly_below_cutoff=pairs,
                periodic_images_checked=False,
                scope='finite Cartesian geometry' if not np.any(g['pbc']) else 'Cartesian only; periodic-image distances not checked')


def _assert_same_atoms(before, after, ids, atol=1e-7):
    """Compare identities, species and coordinates, independent of storage order."""
    old = {int(v): i for i, v in enumerate(before['ids'])}
    new = {int(v): i for i, v in enumerate(after['ids'])}
    if any(int(v) not in new for v in ids):
        raise ValueError('Expected preserved atoms were deleted')
    a = [old[int(v)] for v in ids]
    b = [new[int(v)] for v in ids]
    if not np.array_equal(before['species'][a], after['species'][b]):
        raise ValueError('Preserved atom species changed')
    if not np.array_equal(before['components'][a], after['components'][b]):
        raise ValueError('Preserved atom component changed')
    if not np.allclose(before['positions'][a], after['positions'][b], rtol=0, atol=atol):
        raise ValueError('Preserved atom coordinates changed')


def check_export(path, g, fmt, atol=1e-6):
    """Read the user-facing file, not an intermediate tool-N.lmp."""
    path = Path(path)
    if not path.is_file():
        raise ValueError('Missing export: ' + str(path))
    if fmt == 'xyz':
        from ase.io import read
        atoms = read(str(path), format='extxyz')
        positions = atoms.positions
        species = np.asarray(atoms.get_chemical_symbols())
        cell = atoms.cell.array.T
        if not np.array_equal(atoms.pbc, g['pbc']):
            raise ValueError('XYZ periodic flags changed')
        origin = np.asarray(atoms.info.get('origin_A', np.zeros(3)))
        if not np.allclose(origin, g['cell'][:, 3], rtol=0, atol=atol):
            raise ValueError('XYZ origin metadata changed or missing')
    elif fmt == 'lammps-data':
        from structure_state import read_geometry
        reread = read_geometry(path)
        positions, species, cell = reread['positions'], reread['species'], reread['cell'][:, :3]
        if not np.allclose(reread['cell'][:, 3], g['cell'][:, 3], rtol=0, atol=atol):
            raise ValueError('LAMMPS origin changed')
        # A data file does not store LAMMPS boundary commands. Do not infer PBC.
    else:
        raise ValueError('Unsupported export audit format: ' + fmt)
    if positions.shape != g['positions'].shape or not np.array_equal(species, g['species']):
        raise ValueError('Export atom count/order/elements do not match checkpoint')
    if not np.allclose(positions, g['positions'], rtol=0, atol=atol):
        raise ValueError('Export coordinates do not match checkpoint')
    if not np.allclose(cell, g['cell'][:, :3], rtol=0, atol=atol):
        raise ValueError('Export cell does not match checkpoint')
    return dict(file=path.name, format=fmt, atoms=len(positions), count_elements_coordinates_cell_verified=True,
                periodic_flags_verified=(fmt == 'xyz'))


def audit(project, g, plan, cutoff=1.5):
    """Return a JSON-serializable report; callers must reject passed=False.

    All step checkpoints must already have been written, but final commit is not
    required. Requested exports are checked against their own step's geometry.
    """
    from material_operations import BUILDERS
    from structure_state import load
    project = Path(project)
    checks, failures = [], []
    previous = None
    jobpath = project / 'tool-job.json'
    if jobpath.exists():
        job = json.loads(jobpath.read_text(encoding='utf8'))
        if job.get('source_project'):
            previous, _ = load(job['source_project'])
    for index, op in enumerate(plan['operations']):
        try:
            after = snapshot(project / f'step-{index}.npz')
            name, target, params = op['op'], op['target'], op['params']
            record = dict(step=index, operation=name, atoms_after=len(after['ids']))
            if previous is not None:
                selected = np.ones(len(previous['ids']), bool) if target == 'all' else previous['components'] == target
                if name in BUILDERS:
                    selected = np.zeros(len(previous['ids']), bool)
                untouched = previous['ids'][~selected]
                _assert_same_atoms(previous, after, untouched)
                record['untouched_atoms_verified'] = len(untouched)
                record['atoms_before'] = len(previous['ids'])
                if name in ('crop_region', 'delete_sphere'):
                    original = previous['positions'][selected]
                    center = params.get('center', (original.min(0) + original.max(0)) / 2)
                    if 'center_from_step' in params:
                        source_index = params['center_from_step']
                        if source_index >= index:
                            raise ValueError('Crop center refers to current/future step')
                        source = snapshot(project / f'step-{source_index}.npz')
                        xyz = source['positions'][source['components'] == target]
                        center = (xyz.min(0) + xyz.max(0)) / 2
                    delta = previous['positions'] - center
                    shape = params.get('shape', 'sphere')
                    if shape == 'sphere':
                        inside = np.linalg.norm(delta, axis=1) <= params['radius']
                    elif shape == 'cylinder':
                        inside = np.linalg.norm(np.delete(delta, 'xyz'.index(params.get('axis', 'z')), axis=1), axis=1) <= params['radius']
                    elif shape == 'box':
                        inside = np.all(np.abs(delta) <= np.asarray(params['extent']) / 2, axis=1)
                    else:
                        raise ValueError('Unsupported region: ' + shape)
                    keep = ~selected | (inside if params.get('keep', 'outside') == 'inside' else ~inside)
                    if set(map(int, after['ids'])) != set(map(int, previous['ids'][keep])):
                        raise ValueError('Crop kept/deleted identities differ from exact region predicate')
                    _assert_same_atoms(previous, after, previous['ids'][keep])
                    record.update(deleted_atoms=int((~keep).sum()), crop_center_A=np.asarray(center).tolist(), exact_crop_verified=True)
                if name == 'place_relative':
                    xyz = after['positions'][after['components'] == target]
                    ref = after['positions'][after['components'] == params['reference']]
                    axis = 'xyz'.index(params['axis'])
                    gap = xyz[:, axis].min() - ref[:, axis].max() if params['side'] == 1 else ref[:, axis].min() - xyz[:, axis].max()
                    if not np.isclose(gap, params['gap'], rtol=0, atol=1e-7):
                        raise ValueError('Measured surface gap differs from plan')
                    center_delta = (xyz.min(0)+xyz.max(0)-ref.min(0)-ref.max(0))/2
                    if not np.allclose(np.delete(center_delta, axis), 0, rtol=0, atol=1e-7):
                        raise ValueError('Transverse component centers are not aligned')
                    record.update(measured_gap_A=float(gap), transverse_alignment_verified=True)
                if name == 'translate':
                    expected = {k: np.copy(v) for k, v in previous.items()}
                    expected['positions'][selected] += params['vector']
                    if set(map(int, previous['ids'])) != set(map(int, after['ids'])):
                        raise ValueError('Translation changed atom identities')
                    _assert_same_atoms(expected, after, previous['ids'])
                    record['translation_verified'] = True
            if name == 'export':
                suffix = 'xyz' if params['format'] == 'xyz' else 'lmp'
                record['export'] = check_export(project / f'export-{index}.{suffix}', after, params['format'])
            checks.append(record)
            previous = after
        except Exception as error:
            failures.append(dict(step=index, error=str(error)))
            # Do not use an older frame as the predecessor of the next step.
            try: previous = snapshot(project / f'step-{index}.npz')
            except Exception: previous = None
    if previous is not None:
        try:
            if set(map(int, previous['ids'])) != set(map(int, g['ids'])):
                raise ValueError('Final structure differs from last checkpoint')
            _assert_same_atoms(previous, g, previous['ids'])
        except ValueError as error:
            failures.append(dict(step='final', error=str(error)))
    report = dict(passed=not failures, checks=checks, failures=failures,
                  counts={str(e): int(np.sum(g['species'] == e)) for e in np.unique(g['species'])},
                  components={str(c): int(np.sum(g['components'] == c)) for c in np.unique(g['components'])},
                  cell_A=np.asarray(g['cell']).tolist(), pbc=np.asarray(g['pbc']).tolist(),
                  distances=distance_report(g, cutoff),
                  scope='Independent checkpoint/export audit of supported geometric invariants; not a proof of prose coverage or equilibrium')
    return report


def audit_demo(project):
    """Independent fixture for the user's Si substrate/Cu ring/Au bead request.

    Expected numerical values here come from that request, not model output.
    This fixture is intentionally separate from generic production auditing.
    """
    from structure_state import load
    project = Path(project)
    g, _ = load(project)
    plan = json.loads((project/'tool-job.json').read_text(encoding='utf8'))['plan']
    result = audit(project, g, plan)
    try:
        expected = {'Si': 7864, 'Cu': 660, 'Au': 80}
        if result['counts'] != expected or len(result['components']) != 3:
            raise ValueError('Fixture atom/component counts differ')
        if np.any(g['pbc']):
            raise ValueError('Fixture requires finite boundaries')
        centers, final = {}, {}
        for element in expected:
            mask = g['species'] == element
            final[element] = g['positions'][mask]
            # Recover the element's initial uncut frame. Compute the net rigid
            # translation from stable IDs; do not recenter after an asymmetric cut.
            first = None
            for i in range(len(plan['operations'])):
                frame = snapshot(project/f'step-{i}.npz')
                if np.any(frame['species'] == element):
                    first = frame
                    break
            original = first['positions'][first['species'] == element]
            center = (original.min(0) + original.max(0))/2
            byid = {int(v): i for i,v in enumerate(first['ids'])}
            initial_survivors = first['positions'][[byid[int(v)] for v in g['ids'][mask]]]
            shifts = final[element] - initial_survivors
            if not np.allclose(shifts, shifts[0], rtol=0, atol=1e-7):
                raise ValueError('Fixture introduced unrequested internal distortion')
            centers[element] = center + shifts[0]
            if element == 'Si' and not np.allclose(shifts, 0, rtol=0, atol=1e-7):
                raise ValueError('Silicon substrate moved')
        si_r = np.linalg.norm((final['Si']-centers['Si'])[:,:2],axis=1)
        cu_r = np.linalg.norm((final['Cu']-centers['Cu'])[:,:2],axis=1)
        au_r = np.linalg.norm(final['Au']-centers['Au'],axis=1)
        if not np.all(si_r > 10) or not np.all((cu_r > 10)&(cu_r <= 18)) or not np.all(au_r <= 7):
            raise ValueError('Requested hole/ring/sphere region violated')
        gaps = [float(final['Cu'][:,2].min()-final['Si'][:,2].max()),float(final['Au'][:,2].min()-final['Cu'][:,2].max())]
        if not np.allclose(gaps,[3,4],rtol=0,atol=1e-7):
            raise ValueError('Requested 3/4 Angstrom gaps violated')
        if not np.allclose(centers['Cu'][:2],centers['Si'][:2],rtol=0,atol=1e-7):
            raise ValueError('Ring is not centered over substrate')
        if not np.allclose(centers['Au'][:2]-centers['Cu'][:2],[5,0],rtol=0,atol=1e-7):
            raise ValueError('Gold bead offset is not +5 Angstrom in x only')
        formats={o['params']['format'] for o in plan['operations'] if o['op']=='export'}
        if formats != {'xyz','lammps-data'}:
            raise ValueError('Missing requested export formats')
        result['fixture'] = dict(passed=True, gaps_A=gaps, fixed_centers_A={k:v.tolist() for k,v in centers.items()}, gold_offset_A=[5,0], geometry_counts_verified=True)
    except Exception as error:
        result['passed']=False
        result['failures'].append(dict(step='request_fixture',error=str(error)))
    return result


if __name__ == '__main__':
    import argparse
    from structure_state import load
    parser = argparse.ArgumentParser()
    parser.add_argument('project')
    parser.add_argument('--output')
    args = parser.parse_args()
    project = Path(args.project)
    geometry, _ = load(project)
    plan = json.loads((project / 'tool-job.json').read_text(encoding='utf8'))['plan']
    result = audit(project, geometry, plan)
    if args.output:
        Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({k: v for k, v in result.items() if k != 'checks'}, ensure_ascii=False))
    raise SystemExit(0 if result['passed'] else 1)
