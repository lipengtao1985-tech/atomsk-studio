# Operation manual

This manual describes the **source preview**, which offers English and Chinese launchers. It covers the exposed workflows, not every command supported by the underlying scientific packages. Complete the [installation guide](INSTALL.md) before attempting modeling.

## 1. Understand the three work areas

### Modeling Workbench — 建模工作台

Use this for template-guided construction and direct control over individual steps. Its general sequence is:

1. **Base crystal:** choose a crystal type, species, lattice parameters, or import an existing structure.
2. **Supercell:** choose replication and, when exposed by the selected route, orientation.
3. **Geometry and interfaces:** create the intended shape, feature, or component arrangement.
4. **Cleanup:** inspect and selectively remove undesired interface overlaps when the route supports it.
5. **Export:** write the requested structure formats and inspect the actual outputs.

Specific templates may contain more than five executable steps. The five stages are an organizational guide, not a claim that every model can be created by exactly five engine commands.

### AI-assisted Modeling — AI协助生成模型

The left pane contains the conversation and request field. The right pane shows the current model preview and available versions. The assistant translates requests into supported operations and attempts execution after validation. Its natural-language response alone is not an execution result.

AI planning remains experimental. It can reject or misinterpret requests, and its retry budget is finite. Do not assume that a successful plan means the complete requested geometry has been produced. Inspect the output and checks described below.

### Expert Tools — 专家工具

This exposes the broader command/workflow interface. Use it when you understand the relevant Atomsk command, arguments, file format, and boundary conventions. Expert access does not bypass scientific validation needs. An engine command appearing in a catalog does not mean all parameter combinations have been tested.

## 2. UI label reference

| Chinese label | English meaning / behavior |
|---|---|
| 打开结构 | Open a structure file and begin an import workflow |
| 打开项目 | Restore a saved application project/plan |
| 保存项目 | Save the active workflow; AI task records are also saved during work |
| 导出 | Navigate to the relevant export step or output area; not a universal Save As dialog |
| 结束本项目 | Stop and delete the application's owned current project after confirmation |
| 停止任务 / 停止 | Stop the active operation without requesting project deletion |
| 专家工具 | Open the expert command workspace |
| 使用说明 | Open the local documentation entry point |
| 继续上一次任务 | Resume the previous task/session |
| 开始全新任务 / 新对话 | Reset the current conversation/task view; saved project files are retained |
| 新工程模板 | Select a new project template |
| 载入模板 / 新建工程 | Load the selected template into a new project |
| 应用参数 | Apply parameter edits to the selected step |
| 执行下一步 | Execute the next step |
| 连续完成剩余步骤 | Execute the remaining workflow steps |
| 本步官方说明 | Open the official explanation for the selected step |
| 打开工程目录 | Open the project's file directory |
| 发送 | Submit a request to the conversational modeling workflow |
| 执行当前方案 | Execute the current validated plan, where this control is exposed |
| 自动查手册纠错 | Enable bounded automatic repair using manual references |
| 元素配色 | Color atoms by element |
| 晶胞 | Toggle the cell overlay |
| 复位 | Reset the camera/view |
| DXA | Open dislocation analysis controls |

Some controls are shown only for the relevant workflow or in the details drawer. Text and visibility can differ between a template route and a unified-tool route.

## 3. First manual model: an FCC copper block

This is a small introductory geometry, not an equilibrated simulation system.

1. Launch the application and switch to **建模工作台**.
2. Select **自定义 · 五步建模** (custom five-stage modeling), then **载入模板 / 新建工程**.
3. In the base-crystal step, select an FCC Cu crystal with lattice constant **3.615 Å**. Apply the parameters.
4. In the supercell step, set replication to **4 × 4 × 4** conventional FCC cells. Do not add a cut, vacancy, or overlap-cleanup operation for this example.
5. Execute step by step. Read the command and output log after each step rather than relying only on the preview.
6. Choose the desired output formats in the export stage. If available on that route, select extended XYZ and LAMMPS atomic data.
7. Open the project directory and confirm the exported files exist and are nonempty. Reopen an output to inspect it.

The expected count for an uncut conventional FCC `4 × 4 × 4` supercell is **256 atoms**. Boundary conditions, cell padding, and coordinate origin depend on the route and export settings; verify them explicitly. An atomic data file is a geometry/type representation and does not supply a force field or molecular bond topology.

The independent command-line smoke test exercises the same basic structure/export idea:

```bat
.venv\Scripts\python.exe smoke_release.py
```

It checks the core environment and roundtrip data I/O, not every workbench button or the AI planner.

## 4. Editing a template workflow

Select a step to see its parameters. Change the values and click **应用参数** before execution. Review the current command where shown. **执行下一步** is useful for checking intermediate geometry; **连续完成剩余步骤** is useful after the inputs have been reviewed.

When changing an earlier step, downstream outputs may no longer describe the new structure. Re-execute the dependent stages and check the final files. Do not combine an old preview with newly edited parameters and treat it as the new result.

Use explicit units. Lengths in most exposed construction examples are in Å. Do not enter `3.615e-10` where the field asks for an Å-valued lattice constant. Hexagonal or tetragonal parameters should be used only for the appropriate lattice, rather than filling hidden/unrelated fields to satisfy a guessed requirement.

An orientation or crystal type is a physical input. Replacing the element label in an arbitrary lattice is not a valid substitute for creating the intended phase.

## 5. Starting an AI task

1. Make sure Ollama is running and `ollama list` includes the exact model selected in the UI.
2. Open **AI协助生成模型** and choose that model.
3. State the structure, component names, essential dimensions, boundary conditions, intended edits, and output formats.
4. Click **发送**. The conversational workflow can plan and run automatically; it is not necessarily a draft-only action.
5. Watch the status and project logs. Wait for actual execution and export results before inspecting the final model.

A conservative first request:

```text
Create a new component named copper_block using ASE.
Use conventional FCC Cu cells with a = 3.615 Angstrom,
repeat 4 x 4 x 4, and use nonperiodic boundaries in all directions.
Keep all atoms. Do not crop, delete atoms, or relax the structure.
Export extended XYZ and LAMMPS atomic data.
Check that the structure contains 256 Cu atoms and read back both exports.
```

This is an example request, **not a guarantee of a successful AI run**. The source preview's published tests do not establish English-language AI planning accuracy. If the selected local model struggles with English instructions, a Chinese restatement may help, but results must still be checked.

## 6. Revising an existing model through conversation

Make follow-up instructions refer to stable component names and the current successful version. For example:

```text
Keep copper_block and all its atoms.
Translate only copper_block by +5 Angstrom along x.
Do not change its orientation, species, atom count, or internal geometry.
Export updated extended XYZ and LAMMPS atomic data.
```

For a second component, be precise about preservation and relative placement:

```text
Keep the entire existing copper_block.
Create a separate FCC Al component named aluminum_block using 3 x 3 x 3
conventional cells and a = 4.05 Angstrom.
Place aluminum_block above copper_block along +z with a surface gap of 5 Angstrom.
Align their bounding-box centers in x and y.
Preserve all copper_block atom coordinates. Do not relax either component.
Export the complete combined model.
```

Describe whether a distance is **surface-to-surface** or **center-to-center**. Name which component rotates or moves. For shell construction, distinguish the outer radius, inner radius, and fixed center used for both cuts. For a cavity, specify which species/component may be deleted.

The intended architecture preserves prior successful structure states and applies scoped edits. This is a design constraint with program checks, not proof that every novel instruction will be interpreted correctly. Check component counts, coordinates, and exports after each revision.

## 7. Inspecting structure and analysis results

The view supports rotation by dragging, zoom with the mouse wheel, and translation using Shift-drag. Use **复位** to restore a usable view. Element coloring, background settings, display size, and cell overlays help inspect the model.

Large structures may be sampled for display. **Visible dots are not an authoritative atom count.** Read the full-structure counts and exported files. A visually plausible model may still have incorrect periodic boundaries, overlapping interfaces, wrong lattice orientation, or missing components.

DXA uses OVITO analysis on the supplied structure. Choose a compatible reference lattice and inspect the analysis status. A colored dislocation line is not a substitute for checking local structure, boundary conditions, and the interpretation of defects. This source preview does not claim broad DXA correctness across arbitrary phases or disordered interfaces.

The CPU renderer can be selected for compatibility using `ATOMSK_RENDERER=cpu`; it does not promise the same speed or analysis presentation as the GPU renderer. The initial visible-window test did not benchmark large-model GPU performance.

## 8. Tool selection and physical limits

| Tool | Intended exposed role | Important limit |
|---|---|---|
| Atomsk | Crystal generation, replication, transformations, supported template/command workflows | Requires a separate engine installation; catalog coverage is not full scientific validation |
| ASE | Geometry operations, atomistic data handling, several base structures | Adapter coverage is narrower than ASE's Python API |
| pymatgen | Crystal, slab, and selected interface construction | Surface termination and strain choices require physical review |
| atomman | Selected defect operations, including tested single-vacancy editing | Defect construction does not imply relaxed stability |
| LAMMPS | Exposed geometric transformations and limited simulation workflows | Potentials, topology, and simulation settings are not inferred from a geometry file alone |
| OVITO | Readback, structure inspection, and DXA integration | Analysis assumptions must match the structure |

Use the tools needed for the model. Calling every tool is not an acceptance criterion. A mixed-tool model should preserve component identities and check each interface, regardless of how many engines were used.

## 9. Save, export, stop, and delete

**Save project** stores workflow/task information. It is different from exporting a standalone atomic structure. AI requests and plans also have project records saved during work.

**Export** behaves differently by route: it can select the final workflow stage, open the output area, or switch to the relevant builder. Always confirm the output file actually exists, then reopen/read it. A sentence saying “exported” is insufficient.

**Stop task** requests termination of the active process. Check the log and the last successful checkpoint before resuming. An interrupted output can be incomplete; do not overwrite a known-good deliverable with it.

**End this project — 结束本项目 is destructive.** After confirmation, the application stops the owned task and deletes its owned project directory. Export/copy anything you need to retain first. Do not use this as a synonym for closing a window. External input files are not intended to be part of this cleanup, but you should still keep backups of source structures.

**New conversation/new task** resets the current conversation, task state, and preview while retaining saved project files. The startup dialog offers resume versus a fresh task. This is distinct from deleting a project.

## 10. Result checks and troubleshooting a failed task

Check at least:

1. Total and per-element atom counts.
2. Component identities and whether old components still exist.
3. Cell vectors, units, and periodic flags.
4. Distances, radii, gaps, orientations, and relevant local geometry.
5. Severe overlap statistics, with any cleanup threshold and deleted species recorded.
6. Actual export readback and which properties each format preserved.

Geometric overlap cleanup is not energy minimization. Avoid a global deletion rule that might destroy a nanotube, shell, or small intended feature. No force field or thermal equilibration is implied by successful geometry construction.

If the AI fails:

- Keep the last successful version. A “previous version preserved” message means the revision failed, not that it was applied.
- Read the concrete validation/execution error and inspect the project directory.
- Automatic repair can consult official manuals, but it has bounded retries and may stop.
- Change a physical assumption only deliberately. Do not accept a simplified replacement model as satisfying the original request.
- If further work is needed, include the request, engine/model versions, relevant error, and a small reproducible example in an issue. Review logs before sharing; project records can contain your research requests and local paths.

Depending on the route, records may include `ai-task.json`, `ai-plan.json`, `tool-job.json`, `acceptance.json`, `execution-checkpoint.json`, `structure-state.json`, and engine logs. These files are diagnostic artifacts, not an API guaranteed to remain identical across releases.

## 11. Privacy, external access, and updates

Ollama requests are sent to the local service at `localhost:11434`. Dependency installation and official-manual retrieval use the network. Some materials workflows or upstream packages can have their own network capabilities; “local AI” does not mean the entire application is guaranteed offline.

The public source excludes private conversation histories, saved experiences, credentials, and model weights. Your own projects are stored under the configured user data directory. Do not commit that directory or your environments to a public repository.

Before updating, back up project data. Install a new source version in a separate folder and recreate the environments from its lock files. Test a small model before opening an important workflow. Project-format migration and arbitrary backward compatibility have not been comprehensively validated.
