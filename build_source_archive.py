"""Build a source-only archive from explicit roots; never include environments."""
import ast
import hashlib
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parent
TOP = '''README.md README.zh-CN.md Start-EN.cmd Start-ZH.cmd release-default.json INSTALL.md OPERATION_MANUAL.md README.txt LICENSE LICENSE-SCOPE.txt THIRD-PARTY-NOTICES.txt
RELEASE-BLOCKERS.txt resources.json dependency-licenses.json materials-conda-provenance.json
requirements-core.lock.txt requirements-lammps.lock.txt materials-conda-win64.lock.txt
Start-AtomskStudio.cmd Install-Dependencies.cmd Install-Materials.cmd Install-LAMMPS.cmd
Configure-Atomsk.cmd launch.py configure.py preflight.py smoke_release.py smoke_materials.py
collect_licenses.py lock_from_report.py build_source_archive.py .gitignore .gitattributes release-validation.json'''.split()

def files():
    selected = [ROOT/name for name in TOP]
    selected += [p for p in (ROOT/'app').iterdir() if p.is_file() and p.suffix in ('.py', '.json')]
    for directory in ('docs', 'licenses', 'ci'):
        selected += [p for p in (ROOT/directory).rglob('*') if p.is_file()]
    for p in selected:
        if not p.is_file():
            raise ValueError('Missing public artifact: '+str(p.relative_to(ROOT)))
        if p.suffix == '.py':
            ast.parse(p.read_text(encoding='utf8'), filename=p.name)
    return sorted(set(selected))

def build():
    selected = files()
    findings = []
    for p in selected:
        if p.suffix not in ('.py', '.json', '.txt', '.cmd', '.yml'):
            continue
        text = p.read_text(encoding='utf8', errors='replace')
        # Deliberately high-confidence rules; not a full secrets/security audit.
        patterns = [r'(?i)C:[/\\]+Users[/\\]+hp', r'-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY-----',
                    r'gh[pousr]_[A-Za-z0-9]{30,}', r'sk-[A-Za-z0-9]{32,}']
        if any(re.search(pattern, text) for pattern in patterns):
            findings.append(str(p.relative_to(ROOT)))
    if findings:
        raise ValueError('Public-file scan needs review: '+', '.join(findings))
    manifest = [{'path':p.relative_to(ROOT).as_posix(), 'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
                for p in selected]
    destination = ROOT.parent/('AtomskStudio-'+json.loads((ROOT/'release-default.json').read_text())['language']+'.zip')
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as archive:
        for p in selected:
            archive.write(p, 'AtomskStudio-preview/'+p.relative_to(ROOT).as_posix())
        archive.writestr('AtomskStudio-preview/public-manifest.json', json.dumps(manifest, indent=2))
    report = {'archive':destination.name, 'files':len(manifest)+1,
              'bytes':destination.stat().st_size, 'sha256':hashlib.sha256(destination.read_bytes()).hexdigest(),
              'scan':'limited high-confidence pattern scan passed',
              'excluded':['virtual environments','private projects','credentials/configuration','logs','model weights','engine binaries'],
              'published':False}
    (ROOT/'source-package-report.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

if __name__ == '__main__':
    build()
