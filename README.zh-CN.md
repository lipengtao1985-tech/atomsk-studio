# Atomsk Studio 中文版

本项目提供中文版和英文版，使用同一套建模代码。

1. 解压源码包，安装 Windows x64 Python 3.11，双击 Install-Dependencies.cmd。
2. 双击 Start-ZH.cmd 启动中文版，Start-EN.cmd 启动英文版。
3. 从 Atomsk 官网单独安装引擎，首次启动选择 atomsk.exe，之后可用 Configure-Atomsk.cmd 修改。
4. 可选工具通过 Install-Materials.cmd（Miniforge Prompt）和 Install-LAMMPS.cmd 安装。AI 需要自行安装 Ollama 和对应模型。

建模工作台依次设置基础晶体、扩胞、形状和界面、清理、导出。建议先创建晶格常数为 3.615 Å 的 FCC Cu，重复 4×4×4，确认未裁剪结构为 256 个原子。导出后重新读入文件，检查原子数和边界条件。

AI 工作台可继续上一轮对话。修改时明确指定组件、单位及必须保留的内容。以实际导出及验收记录判断执行结果。结束本项目会删除本软件管理的当前工程，保留成果前请先导出。

项目默认位于 %LOCALAPPDATA% 的 AtomskStudioPreview 目录。详见 [英文安装指南](INSTALL.md) 和 [操作手册](OPERATION_MANUAL.md)。
