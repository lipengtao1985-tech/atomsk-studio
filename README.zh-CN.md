# Atomsk Studio

[English](README.md) · [下载中文源码预览版](https://github.com/lipengtao1985-tech/atomsk-studio/releases/download/v0.2.0-preview/AtomskStudio-zh.zip) · [安装指南（英文）](INSTALL.md) · [操作手册（英文）](OPERATION_MANUAL.md)

**用一句话告诉本地大模型你想建什么，在旁边的三维窗口里查看原子结构。** 你可以先建一块铜晶体，看过模型后再说“把离中心最近的铜原子删掉”。Atomsk Studio 让这两轮对话围绕同一个结构展开，最后可以把坐标导出，继续用于模拟前处理。

### 试试两轮对话，构建一个单空位

安装 Ollama 和可选材料工具后，打开 **AI 协助生成模型**，先发送第一条要求。

> 用 pymatgen 建一个名为 copper_block 的 FCC 铜晶体，晶格常数 3.615 Å，常规晶胞重复 3×3×3，三个方向均为非周期边界。显示结构。

看到铜晶体后，在同一对话里继续。

> 用 atomman 删除 copper_block 中离几何中心最近的一个铜原子，其余原子的坐标全部保留。导出扩展 XYZ 和 LAMMPS atomic data。

这个例子很容易验算。常规 FCC 晶胞有 4 个原子，扩胞后应有 108 个，删除一个后应剩 107 个。发布测试已实际执行这两项工具操作，并核对了保留原子的坐标。上面两条指令可用来体验仍在试验阶段的自然语言规划功能。[查看验证记录](release-validation.json)

### 本地大模型如何参与建模

- **根据已有结构规划。** 助手可以识别独立组件、参考建模实例，并从支持的操作中选择步骤。你可以直接说明“保留基底”“只旋转颗粒”，也可以指定两个表面之间的距离。
- **让工具实际生成坐标。** 本机 Ollama 模型提出步骤，工作台校验参数和依赖，再调用已安装的工具。Atomsk 和 ASE 提供晶体构建与几何操作，可选的 pymatgen、atomman 和 LAMMPS 分别补充表面与界面、缺陷以及特定形变等能力。
- **看过结果再修改。** 三维预览、中间结构、执行日志和导出文件都可用于检查。对于支持修复的执行错误，助手可以查阅手册并从检查点重试。你可以用原子数、组件间距或导出回读结果判断这次修改是否符合要求。

AI 推理通过本机 Ollama 服务完成。安装依赖、下载模型和在线查阅手册需要联网。你也可以使用五步建模工作台手动构建结构，或使用基于 OVITO 的 DXA 工具分析位错。

### 在 Windows 上开始使用

安装 64 位 Python 3.11，解压源码包，运行 `Install-Dependencies.cmd`，再双击 `Start-ZH.cmd`。使用 AI 时，启动 Ollama 并在界面选择本机已有的模型。要运行上面的空位示例，请在 Miniforge Prompt 中运行 `Install-Materials.cmd`。Atomsk 引擎需单独安装，LAMMPS 按需安装。[详细安装步骤](INSTALL.md)

**已验证范围。** 开发机上的独立环境已通过窗口启动、铜结构导出回读和单空位操作测试。自由指令建模、全新 Windows 安装和大型结构的 GPU 性能仍待更广泛验证。[预览版说明](RELEASE-BLOCKERS.txt)

Atomsk Studio 是独立集成项目，应用源码采用 GPL-3.0-or-later 许可。[许可范围](LICENSE-SCOPE.txt) · [第三方软件声明](THIRD-PARTY-NOTICES.txt)
