# Atomsk Studio

[中文版](README.zh-CN.md) · [Download the English source preview](https://github.com/lipengtao1985-tech/atomsk-studio/releases/download/v0.2.0-preview/AtomskStudio-en.zip) · [Installation](INSTALL.md) · [Operation manual](OPERATION_MANUAL.md)

**Build an atomic structure by describing it to a language model running on your own computer.** In Atomsk Studio, the conversation sits beside the 3D viewer. Ask for a copper crystal, inspect it, then ask for a vacancy at its center. You can carry the structure into the next turn and export the coordinates for use in your simulation workflow.

### Try a crystal and a single vacancy

With Ollama and the optional material tools installed, open **AI-assisted Modeling** and try these requests one at a time.

> Use pymatgen to build an FCC copper crystal named copper_block. Use a lattice constant of 3.615 Å and repeat the conventional cell 3 × 3 × 3. Use nonperiodic boundaries in all directions. Show the structure.

After the crystal appears, send a second request in the same conversation.

> Use atomman to remove the one Cu atom nearest the center of copper_block. Keep all other atoms at their current coordinates. Export the result as extended XYZ and LAMMPS atomic data.

You can check the result yourself. A conventional FCC cell contains four atoms, so the block should start with 108 and finish with 107. The release test exercised these two tool operations and checked the surviving coordinates. The prompts above are for trying the experimental planner. [Validation results](release-validation.json)

### How local AI builds the model

- **Plan from the current structure.** The assistant can separate a request into components, choose from supported operations and consult modeling examples. You can specify what to preserve, which component to move and the gap between two surfaces.
- **Run the tools on your computer.** The selected Ollama model proposes the steps. The workbench checks parameters and dependencies, then calls the installed tools. Atomsk and ASE handle crystal and geometry operations. Optional adapters add pymatgen surfaces and interfaces, atomman defects and selected LAMMPS transformations.
- **Inspect before the next edit.** Review the preview, intermediate structures, logs and output files. For supported failures, the assistant can consult manuals and retry from a checkpoint. Use the saved result and the checks for your task to decide whether the structure is ready.

Model inference uses your local Ollama service at `localhost:11434`. Dependency installation, model downloads and online manual lookup need network access. You can also build step by step in the manual workbench and inspect defects with the OVITO-based DXA tools.

### Run the Windows preview

Install Python 3.11 x64, extract the download, run `Install-Dependencies.cmd`, then launch `Start-EN.cmd`. For AI, start Ollama and select a model already installed on your machine. For the vacancy example, run `Install-Materials.cmd` from a Miniforge Prompt. The guide covers separate Atomsk installation and optional LAMMPS support. [Installation guide](INSTALL.md)

**Tested scope.** Isolated environments on the development Windows machine passed GUI startup, Cu structure export and readback, and the crystal-to-vacancy sequence. Open-ended AI planning, fresh Windows installations and large-model GPU performance still need broader testing. [Preview limitations](RELEASE-BLOCKERS.txt)

Atomsk Studio is an independent integration project. Application source is available under GPL-3.0-or-later. [License scope](LICENSE-SCOPE.txt) · [Third-party notices](THIRD-PARTY-NOTICES.txt)
