"""Nonblocking DXA controls shared by GPU view instances."""
import json,sys,tempfile,uuid
from pathlib import Path
from PySide6.QtCore import QProcess,QTimer
from PySide6.QtWidgets import QApplication,QDialog,QVBoxLayout,QHBoxLayout,QComboBox,QPushButton,QCheckBox,QPlainTextEdit,QLabel,QFileDialog
from dxa_worker import LATTICES,digest

class DXAPanel(QDialog):
    def __init__(self,view):
        super().__init__(view);self.view=view;self.process=None;self.result=None;self.source={};self.setWindowTitle('DXA 位错提取');self.resize(530,430)
        layout=QVBoxLayout(self);layout.addWidget(QLabel('分析完整结构；请选择基体晶格。DXA 不直接支持钙钛矿、石墨烯等结构。\n原文件的周期边界条件将保留，分析不会修改原子坐标。'))
        row=QHBoxLayout();self.lattice=QComboBox();self.lattice.addItems(LATTICES);row.addWidget(self.lattice)
        self.run=QPushButton('开始分析');self.run.clicked.connect(self.start);row.addWidget(self.run)
        cancel=QPushButton('取消分析');cancel.clicked.connect(self.cancel);row.addWidget(cancel);layout.addLayout(row)
        self.visible=QCheckBox('显示位错线（颜色区分线段）');self.visible.setChecked(True)
        self.only=QCheckBox('仅显示位错线');self.xray=QCheckBox('透视位错线（不被原子遮挡）');self.xray.setChecked(True)
        for control in (self.visible,self.only,self.xray):layout.addWidget(control);control.toggled.connect(view.update)
        self.text=QPlainTextEdit();self.text.setReadOnly(True);layout.addWidget(self.text)
        export=QPushButton('导出 DXA 结果 JSON');export.clicked.connect(self.export);layout.addWidget(export)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.timeout)
        self.temp=tempfile.TemporaryDirectory(prefix='atomsk-dxa-');self.output=Path(self.temp.name)/'result.json'
        QApplication.instance().aboutToQuit.connect(self.cancel)
    def load(self,data):
        self.cancel();self.source=dict(data);self.result=None;self.only.setChecked(False);self.view.dxa_dirty=True;self.text.setPlainText('尚未分析当前结构。');self.view.update()
    def cancel(self):
        self.timer.stop()
        if self.process is not None:
            process=self.process;self.process=None;process.kill();process.finished.connect(process.deleteLater)
        self.run.setEnabled(True)
    def timeout(self):self.cancel();self.text.setPlainText('DXA 超过 10 分钟，已停止；当前原子结构保留。')
    def start(self):
        if self.view.points is None:self.text.setPlainText('请先加载结构。');return
        source=self.source.get('source_file')
        if not source or not Path(source).is_file():
            source,_=QFileDialog.getOpenFileName(self,'旧预览缺少源路径：选择与当前预览一致的完整结构')
            if not source:return
        if not self.source.get('sha256') or digest(source)!=self.source['sha256']:
            self.text.setPlainText('源结构与当前预览不一致，请重新打开结构后再分析。');return
        self.cancel();self.result=None;self.view.dxa_dirty=True;self.view.update();self.run.setEnabled(False)
        self.output=Path(self.temp.name)/(uuid.uuid4().hex+'.json')
        process=QProcess(self);self.process=process;process.setProgram(sys.executable);process.setArguments([str(Path(__file__).with_name('dxa_worker.py')),source,self.lattice.currentText(),str(self.output)])
        process.finished.connect(lambda code,status:self.finished(process,code));process.errorOccurred.connect(lambda error:self.failed(process))
        self.text.setPlainText(f'正在分析全部 {self.source["count"]:,} 个原子…\n后台 CPU 计算，GPU 负责显示。');self.timer.start(600000);process.start()
    def failed(self,process):
        if process is self.process:self.text.setPlainText('DXA 进程错误：'+process.errorString());self.cancel()
    def finished(self,process,code):
        if process is not self.process:return
        self.timer.stop();self.process=None;self.run.setEnabled(True)
        try:
            if code:raise RuntimeError(bytes(process.readAllStandardError()).decode('utf-8',errors='replace')[-2500:])
            result=json.loads(self.output.read_text(encoding='utf-8'))
            if result['sha256']!=self.source.get('sha256') or self.view.points is None:return
            self.result=result;self.view.dxa_dirty=True;self.view.update()
            lines=[f"{result['lattice']} · {result['count']:,} 原子",f"位错线：{len(result['segments'])} 条；总长度：{result['total_length_A']:.4f} Å"]
            lines += [f'{k.split("DislocationAnalysis.length.")[-1]}: {v:.4f} Å' for k,v in result['attributes'].items() if k.startswith('DislocationAnalysis.length.') and v>0]
            lines += [f'{k.split("counts.")[-1]}: {int(v)} 原子' for k,v in result['attributes'].items() if 'counts.' in k and v>0]
            lines += ['\nBurgers 矢量（参考晶格笛卡尔坐标，非四指数记法）：']
            lines += [f"线 {s['id']}: b={s['burgers_reference']} · {s['length_A']:.4f} Å" for s in result['segments'][:30]]
            if len(result['segments'])>30:lines.append('其余线段请导出 JSON 查看。')
            if not result['segments']:lines.append('未提取到位错线；这不等同于结构没有缺陷，请结合晶格选择、尺寸和局部结构判断。')
            self.text.setPlainText('\n'.join(lines))
        except Exception as error:self.text.setPlainText('DXA 分析失败：'+str(error))
        finally:process.deleteLater()
    def export(self):
        if self.result is None:return
        path,_=QFileDialog.getSaveFileName(self,'导出分析结果','dxa-result.json','JSON (*.json)')
        if path:Path(path).write_text(json.dumps(self.result,ensure_ascii=False,indent=2),encoding='utf-8')
