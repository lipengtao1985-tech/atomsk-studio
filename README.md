# Atomsk Studio

A Windows desktop workbench for building, inspecting, and exporting atomistic structures, with an experimental local-AI modeling assistant.

**Source preview — not a standalone Windows installer.** Choose Start-EN.cmd or Start-ZH.cmd. The English edition localizes the main controls. Some diagnostics, generated content and upstream materials may retain their original language. This is an independent integration project, not an official Atomsk, OVITO, LAMMPS, or Ollama product.

[中文安装与操作说明](README.zh-CN.md)

## Start here

1. Read the [installation guide](INSTALL.md).
2. Install Python 3.11 x64 and run `Install-Dependencies.cmd`.
3. Install Atomsk separately and run `Start-AtomskStudio.cmd`. The first launch can help you select `atomsk.exe`.
4. Follow the [operation manual](OPERATION_MANUAL.md) for manual workflows, projects, AI conversations, and exports.

Optional: install the material tools with `Install-Materials.cmd` from a Miniforge Prompt, and LAMMPS with `Install-LAMMPS.cmd`. AI requires a separately installed Ollama service and model.

## What is included

- A five-stage workflow: crystal → supercell → geometry/interfaces → cleanup → export.
- Structure display, an expert command workspace, and an OVITO-based DXA integration.
- ASE geometry operations; optional pymatgen and atomman adapters; optional LAMMPS operations.
- An experimental conversational planner using local Ollama models, constrained operation schemas, checkpoints, and result checks.
- Version-pinned installation files, installation diagnostics, and reproducible smoke tests.

The application does **not** include an Atomsk executable, model weights, force fields, personal projects, or the developer's private experience library. Engine capabilities are not equivalent to unlimited GUI or AI adapter coverage.

## Verification status

| Check | Result for this source preview |
|---|---|
| Fresh Python virtual environment, without inherited system packages | Passed on the development Windows machine |
| GUI construction and visible window startup | Passed |
| 256-atom Cu structure; extended XYZ and LAMMPS atomic data readback | Passed |
| External Atomsk execution | Passed using a separately installed engine |
| Separately installed LAMMPS, 256-atom structure creation | Passed |
| Fresh Conda material environment: pymatgen 108 atoms → atomman vacancy 107 atoms | Passed; surviving coordinates checked |
| Relocated source and extracted archive smoke test | Passed using the isolated interpreter |
| Fresh Windows VM, broad GPU compatibility, arbitrary AI modeling | **Not validated** |

These are scoped engineering checks, not evidence that all modeling tasks work or that generated structures are physically equilibrated. See [known limitations](RELEASE-BLOCKERS.txt) and [validation details](release-validation.json).

## Documentation

- [Installation and troubleshooting](INSTALL.md)
- [Operation manual](OPERATION_MANUAL.md)
- [License scope](LICENSE-SCOPE.txt)
- [Third-party notices](THIRD-PARTY-NOTICES.txt)

## License

Application source: **GPL-3.0-or-later**, subject to the scope and third-party notices above. Included Atomsk documentation retains its original attribution and GPL license. Separately installed dependencies retain their upstream licenses. This source distribution is not a license clearance for a future bundled executable.
