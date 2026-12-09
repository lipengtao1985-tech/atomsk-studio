"""Workbench view for template-independent AI plans, sharing the native runner."""
import json
from PySide6.QtCore import QTimer,QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QListWidget,QPlainTextEdit,QSplitter
from atom_view import View
from command_runner import CommandRunner
class CommandWorkbench(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.runner=None;self.project=None;self.steps=[];self.loaded=None;self.last_completed=-1
        layout=QVBoxLayout(self);self.title=QLabel('AI 命令建模工作台');self.title.setWordWrap(True);layout.addWidget(self.title)
        row=QHBoxLayout();layout.addLayout(row)
        for label,fn in [('运行下一步',lambda:self.run(True)),('运行剩余步骤',lambda:self.run(False)),('停止',self.stop),('返回 AI 讨论',self.discuss),('打开结果目录',self.open_outputs)]:
            b=QPushButton(label);b.clicked.connect(fn);row.addWidget(b)
        split=QSplitter();layout.addWidget(split,1);self.step_list=QListWidget();split.addWidget(self.step_list)
        right=QWidget();rl=QVBoxLayout(right);self.view=View();rl.addWidget(self.view,2);self.details=QPlainTextEdit();self.details.setReadOnly(True);rl.addWidget(self.details,1);split.addWidget(right);split.setSizes([380,950])
        self.status=QLabel('等待 AI 方案');layout.addWidget(self.status);self.step_list.currentRowChanged.connect(self.select)
        self.timer=QTimer(self);self.timer.timeout.connect(self.refresh);self.timer.start(250)
    def load_plan(self,plan,project,runner=None):
        if self.busy():raise ValueError('请先停止正在运行的模型')
        if runner is None and plan.get('route')=='tools':
            from tool_runner import ToolRunner
            runner=ToolRunner(self.owner,plan,project)
        self.runner=runner or CommandRunner(self.owner,plan,project);self.project=self.runner.project;self.steps=self.runner.steps;self.loaded=None;self.last_completed=-1;self.view.points=None;self.view.update()
        record=self.project/'command-execution.json'
        if plan.get('route')=='tools' and record.is_file() and (self.project/'structure-state.json').is_file():
            from structure_state import load
            load(self.project);self.runner.steps=json.loads(record.read_text(encoding='utf-8'))['steps'];self.steps=self.runner.steps
        if runner is None and record.is_file():
            try:
                previous=json.loads(record.read_text(encoding='utf-8'))['steps']
                for i,s in enumerate(self.steps):
                    old=previous[i]
                    if old.get('command')!=s['command'] or old.get('status')!='done' or not old.get('artifacts'):break
                    if any(not (self.project/n).is_file() or [(self.project/n).stat().st_size,(self.project/n).stat().st_mtime_ns]!=stat for n,stat in old['artifacts'].items()):break
                    s.update(old);self.runner.index=i+1
                self.runner.status.setText('已恢复完成的步骤与检查结果')
            except (ValueError,KeyError,IndexError,OSError):pass
        self.title.setText('AI 命令建模 · '+plan['summary']);self.step_list.clear()
        for s in self.steps:self.step_list.addItem(s['title'])
        self.step_list.setCurrentRow(0);self.refresh()
    def busy(self):return self.runner is not None and self.runner.busy()
    def apply_parameters(self):return True
    def persist(self):
        if self.runner:self.runner.persist()
    def save_as(self):self.persist();self.status.setText('方案、执行记录与对话已保存在 '+str(self.project))
    def run(self,single=False):
        if not self.runner or self.owner.busy():return
        try:self.runner.single_step=single;self.runner.run_remaining();self.refresh()
        except (ValueError,OSError) as e:self.status.setText('不能继续：'+str(e))
    def stop(self):
        if self.runner and self.runner.busy():self.runner.stop()
    def discuss(self):self.owner.workspaces.setCurrentWidget(self.owner.ai)
    def open_outputs(self):
        if self.project:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.project)))
    def select(self,index):
        if not 0<=index<len(self.steps):return
        s=self.steps[index];self.details.setPlainText(self.stage_label(index)+'\n'+s['description']+'\n\n'+json.dumps(s.get('summary',{}),ensure_ascii=False,indent=2))
        p=self.project/f'check-{index}.json'
        if s['status']=='done' and p.is_file():
            self.view.load(json.loads(p.read_text(encoding='utf-8')));self.loaded=(index,p.stat().st_mtime_ns)
    def stage_label(self,index):
        if not self.runner:return ''
        from requirement_planner import STAGES
        labels=[]
        for m in self.runner.plan.get('five_step_map',[]):
            for k,v in m['stages'].items():
                if index in v['commands']:labels.append(m['component_id']+' / '+STAGES[k]+'：'+v['explanation'])
        for m in self.runner.plan.get('assembly_map',[]):
            if index in m['commands']:labels.append('界面 '+m['interface_id']+'：'+m['method'])
        return '\n'.join(labels)
    def refresh(self):
        if not self.runner:return
        for i,s in enumerate(self.steps):self.step_list.item(i).setText(f"{i+1}. [{s['status']}] {s['title']}");self.step_list.item(i).setToolTip(self.stage_label(i))
        self.status.setText(self.runner.status.text())
        done=[i for i,s in enumerate(self.steps) if s['status']=='done']
        if done:
            i=done[-1];p=self.project/f'check-{i}.json'
            if p.is_file() and i>self.last_completed:self.last_completed=i;self.step_list.setCurrentRow(i);self.select(i)
    def reset_project(self,root):
        if self.project and self.project.resolve()==root:
            self.stop();self.runner=None;self.project=None;self.steps=[];self.step_list.clear();self.view.points=None;self.view.update();self.details.clear();self.status.setText('项目已结束')
