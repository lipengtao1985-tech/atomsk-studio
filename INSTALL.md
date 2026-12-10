# Installation guide

## 1. Supported installation target

This preview targets **64-bit Windows with Python 3.11 x64**. Its lock files select Windows/Python 3.11 artifacts. They are not general Linux, macOS, ARM, or arbitrary Python-version requirements.

You receive source code and installation scripts, not a self-contained EXE. Internet access is needed to install dependencies. The application and optional environments can occupy several gigabytes; allow additional space for generated structures and checkpoints. No fixed memory or GPU minimum has been validated. Start with small structures and choose an Ollama model appropriate for your hardware.

The UI has English and Chinese startup entries. English instructions and a UI-label glossary are provided in the [operation manual](OPERATION_MANUAL.md).

## 2. Obtain and unpack the source

Download the repository ZIP from GitHub's **Code → Download ZIP**, or clone the repository using its displayed HTTPS clone URL. Extract the ZIP before running any script. Use a writable folder, for example:

```text
C:\AtomskStudio
```

Avoid running directly from a ZIP, a synchronized temporary folder, or a protected `Program Files` location during installation. Paths containing spaces were tested, but a short path is convenient for external scientific tools.

Keep `app`, `docs`, `licenses`, and the launcher scripts together. Do not download individual Python files as an installation method.

## 3. Install the core environment

Install **Python 3.11 x64** from [python.org](https://www.python.org/downloads/windows/), including the Windows Python launcher (`py`). In a Command Prompt, verify:

```bat
py -3.11 --version
py -3.11 -c "import struct; print(struct.calcsize('P') * 8)"
```

The second command should print `64`.

Double-click `Install-Dependencies.cmd`. It creates a local `.venv` without inheriting system packages, installs the exact core artifacts listed in `requirements-core.lock.txt`, checks their SHA-256 hashes, and runs `pip check`.

Equivalent commands, run from the extracted folder:

```bat
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip --isolated install --require-hashes -r requirements-core.lock.txt
.venv\Scripts\python.exe -m pip check
```

Core packages include PySide6, NumPy, SciPy, ASE, OVITO's Python module, PyOpenGL, Requests, and JSON Schema support. Their dependencies are also pinned. Do not substitute a global environment or upgrade individual packages blindly: the graphics and material-tool environments deliberately use different dependency stacks.

`No broken requirements found` verifies dependency consistency; it does not verify every DLL, graphics driver, or model-building operation.

## 4. Install and configure Atomsk

Install Atomsk separately from its [official download page](https://atomsk.univ-lille.fr/dl.php). This source package includes documentation and attribution, but **no Atomsk executable**.

Double-click `Start-AtomskStudio.cmd`. If the engine is not found on the first launch, select the installed `atomsk.exe` in the configuration dialog. You may skip this to inspect the application, but Atomsk-based operations will remain unavailable.

To change the engine later, run `Configure-Atomsk.cmd`. The selected path is saved in your application data directory, not in the repository. Selection checks the file path/name; it does not authenticate the executable. Select the engine you obtained from the official source.

Alternatives:

- Put the directory containing `atomsk.exe` on your `PATH`.
- Set `ATOMSK_ENGINE` to its full path. This overrides the saved selection.

For the current Command Prompt only:

```bat
set "ATOMSK_ENGINE=C:\Tools\Atomsk\atomsk.exe"
Start-AtomskStudio.cmd
```

Do not copy credentials, personal configuration, or an entire unrelated installation into this repository.

## 5. Optional pymatgen and atomman environment

These tools use a separate environment because the tested material stack uses NumPy 2.x while the core display stack is pinned to NumPy 1.26.4.

1. Install [Miniforge](https://github.com/conda-forge/miniforge) for Windows x64.
2. Open **Miniforge Prompt**.
3. Change into the extracted source folder.
4. Run:

```bat
Install-Materials.cmd
```

The script creates `.materials-conda` from `materials-conda-win64.lock.txt`, an explicit list of conda-forge package URLs and checksums. This avoids a fresh dependency solve and avoids compiling Atomman locally. The equivalent command is:

```bat
conda create --yes --prefix "%CD%\.materials-conda" --file materials-conda-win64.lock.txt
```

The default adapter looks for `.materials-conda\python.exe`. Advanced users can set `ATOMSK_MATERIALS_PYTHON` to another compatible interpreter, but that configuration is not covered by the packaged smoke-test result.

Do not use `requirements-materials.in` from development notes as a substitute for the locked Conda installation. In testing, pip installation of Atomman required Microsoft C++ Build Tools; the Conda route was introduced to avoid that prerequisite.

## 6. Optional LAMMPS

After installing the core environment, run:

```bat
Install-LAMMPS.cmd
```

This installs the separately distributed upstream LAMMPS Python package into `.venv`, using `requirements-lammps.lock.txt`. It does not bundle LAMMPS into the repository or grant additional redistribution rights.

Only exposed, validated adapter operations are available through the application. Installing LAMMPS does not make every LAMMPS command available to the AI. Geometric coordinate operations can be potential-free; energy minimization requires an appropriate potential and compatible atom types. Do not use a single-element example potential for an arbitrary mixed-material system.

## 7. Optional local AI

Install [Ollama](https://ollama.com/) separately, start its service, and install a model appropriate for your machine. The application uses:

```text
http://localhost:11434
```

Check installed models with:

```bat
ollama list
```

The current AI selector includes `gpt-oss:20b`, `qwen3.5:9b`, and `qwen3.5:4b`, plus locally defined `gpt-oss:20b-fast` and `gpt-oss:20b-short` names. **A selector entry is not an installed model.** The `-fast` and `-short` entries are local aliases and should not be assumed to exist in the public Ollama registry. Select only a model reported by your local service.

For example, if you deliberately choose the 20B model and have sufficient hardware and storage:

```bat
ollama pull gpt-oss:20b
```

Model downloads are separate and potentially large. The application does not automatically install weights. No model benchmark or universal AI success rate is promised by this preview. ZCode integration is not distributed as a usable provider in this release.

## 8. Launch and diagnose

Double-click `Start-AtomskStudio.cmd`. It uses the adjacent `.venv`, not a developer-specific Python path.

Run these checks from the source folder:

```bat
.venv\Scripts\python.exe preflight.py
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe smoke_release.py
```

After installing material tools:

```bat
.venv\Scripts\python.exe smoke_materials.py
```

`preflight.py` reports module discovery and engine/manual availability; it does not prove DLL loading or scientific correctness. The smoke tests actually construct a GUI and small structures, perform export readback, or verify a material-tool vacancy operation. Tests use temporary project data and write a result report in the source directory.

## 9. Data locations and configuration

| Setting | Purpose |
|---|---|
| `ATOMSK_STUDIO_DATA` | Project, session, and cache root; defaults to `%LOCALAPPDATA%\AtomskStudioPreview` |
| `ATOMSK_ENGINE` | Full path to an independently installed Atomsk executable |
| `ATOMSK_DOCS` | Optional replacement Atomsk HTML manual directory |
| `ATOMSK_MATERIALS_PYTHON` | Optional material-tool interpreter override |
| `ATOMSK_RENDERER=cpu` | Request the CPU compatibility renderer |

The data directory contains `projects`, session state, and `settings.json`. Back it up separately from the source. Changing the data directory does not migrate earlier projects automatically.

Source can be relocated, but Python virtual environments and Conda prefixes are **not portable installers**. After moving the source to another machine or directory, recreate its environments using the installation scripts. Keep the old folder until the new setup is tested; do not remove project data during an environment reinstall.

## 10. Troubleshooting

| Symptom | Action |
|---|---|
| `py` not found / Python 3.11 unavailable | Install the Windows Python launcher and Python 3.11 x64; reopen Command Prompt. |
| Dependency download fails | Verify access to PyPI and conda-forge. Retry the installation script; do not disable TLS or checksum checks. Corporate networks may require administrator-provided proxy/certificate configuration. |
| Hash mismatch | Stop and check the package source/lock file. Do not remove `--require-hashes` merely to proceed. |
| `conda` not found | Run the material installer from Miniforge Prompt. |
| Atomman requests a C++ compiler | Use `Install-Materials.cmd`, not an unpinned pip install. |
| Atomsk cannot be found | Run `Configure-Atomsk.cmd`, or check `ATOMSK_ENGINE` and `PATH`. |
| Cannot connect to port 11434 | Start Ollama, check `ollama list`, and verify the selected model exists. The app may attempt a bounded local service start. |
| Empty/failed OpenGL view | Update the graphics driver or try `set ATOMSK_RENDERER=cpu` before launching. Broad GPU compatibility remains unvalidated. |
| Access denied while saving | Choose a writable `ATOMSK_STUDIO_DATA` directory; retain its existing contents before changing it. |
| AI validation or execution error | Preserve the last successful version and inspect the project log. See the operation manual before retrying or changing the request. |

## 11. Scope of clean-environment testing

The release was tested in a newly installed Python virtual environment with `include-system-site-packages=false` and a newly installed Conda material environment on the development Windows machine. The extracted source archive was also tested in another directory. These tests still use that machine's Windows DLLs, graphics drivers, and Python base interpreter. **They are not a fresh Windows VM acceptance test.** The repository includes a Windows CI smoke workflow template at `ci/windows-smoke.yml.example`. It is not active. A maintainer with workflow permission can copy it to `.github/workflows/windows.yml`; its presence is not evidence of a successful GitHub CI run.
