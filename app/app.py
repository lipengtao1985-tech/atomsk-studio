from paths import DATA
import sys,json,datetime
from pathlib import Path
from ui_i18n import install
install()
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices,QFontDatabase,QFont
from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QTabWidget,QFileDialog,QMessageBox
from paths import BASE,ENGINE
from atom_view import View
from project_lifecycle import mark,validate,erase,stop_process

class WorkspaceTabs(QTabWidget):
    def __init__(self,owner):super().__init__();self.owner=owner
    def setCurrentWidget(self,widget):
        if widget in [getattr(self.owner,'quick',None),getattr(self.owner,'wizard',None),getattr(self.owner,'commands',None)]:
            self.owner.build_stack.setCurrentWidget(widget);widget=self.owner.hub
        index=self.indexOf(widget)
        if index>=0:self.setTabVisible(index,True)
        super().setCurrentWidget(widget)

class Window(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('Atomsk Studio · 建模与本地 AI');self.resize(1440,940);self.current=None;self.oriented=False;self.engine_path=ENGINE
        root=QWidget();self.setCentralWidget(root);layout=QVBoxLayout(root)
        title=QLabel('Atomsk Studio    |    建模与本地 AI');title.setStyleSheet('background:#185abd;color:white;padding:12px;font-size:21px;font-weight:600');layout.addWidget(title)
        bar=QHBoxLayout();layout.addLayout(bar)
        for label,fn in [('打开结构',self.open_model),('打开项目',self.open_project),('保存项目',self.save_project),('导出',self.export),('结束本项目',self.end_project),('停止任务',self.stop),('专家工具',self.open_expert),('使用说明',self.help)]:
            button=QPushButton(label);button.clicked.connect(fn);bar.addWidget(button)
        bar.addStretch();self.workspaces=WorkspaceTabs(self);layout.addWidget(self.workspaces,1)
        from full_workspace import FullWorkspace
        from model_wizard import ModelWizard
        from five_builder import FiveStepBuilder
        from builder_hub import BuilderHub
        from ai_model_workspace import AIModelWorkspace as AIPanel
        self.full=FullWorkspace(self);self.wizard=ModelWizard(self,View);self.quick=FiveStepBuilder(self,View)
        self.hub=BuilderHub(self);self.build_stack=self.hub.stack
        from command_workbench import CommandWorkbench
        self.commands=CommandWorkbench(self);self.build_stack.addWidget(self.commands);self.ai=AIPanel(self)
        self.workspaces.addTab(self.hub,'建模工作台');self.workspaces.addTab(self.ai,'AI协助生成模型');self.workspaces.addTab(self.full,'专家工具');self.workspaces.setTabVisible(2,False)
        self.workspaces.setTabsClosable(True);self.workspaces.tabCloseRequested.connect(self.close_tab)
        for i in [0,1]:
            from PySide6.QtWidgets import QTabBar
            self.workspaces.tabBar().setTabButton(i,QTabBar.ButtonPosition.RightSide,None)
        self.statusBar().showMessage('先整理要求 · 五步构建组件 · 界面讨论后组合')
        self.ai.restore_session()
    def choose_startup_task(self):
        dialog=QMessageBox(self);dialog.setWindowTitle('开始建模任务');dialog.setText('继续上一次任务，还是开始全新任务？')
        dialog.setInformativeText('全新任务清空当前对话、任务记忆和三维显示；已保存的工程文件保留。')
        resume=dialog.addButton('继续上一次任务',QMessageBox.ButtonRole.AcceptRole)
        fresh=dialog.addButton('开始全新任务',QMessageBox.ButtonRole.DestructiveRole)
        dialog.setDefaultButton(resume);dialog.exec()
        if dialog.clickedButton()==fresh:self.ai.new_chat()
        self.workspaces.setCurrentWidget(self.ai)

    def close_tab(self,index):
        if index==2 and self.full.process is None:self.workspaces.setTabVisible(index,False);self.workspaces.setCurrentWidget(self.hub)
    def active_builder(self):
        if self.workspaces.currentWidget()==self.ai and self.ai.builder:return self.ai.builder
        return self.build_stack.currentWidget()
    def busy(self):return self.full.process is not None or self.wizard.busy() or self.quick.busy() or (hasattr(self,'commands') and self.commands.busy()) or (hasattr(self,'ai') and self.ai.busy())
    def directory(self):
        p=DATA/'projects'/datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f');p.mkdir(parents=True);return mark(p)
    def stop(self):
        self.full.stop();self.wizard.stop();self.quick.stop();self.ai.stop();self.commands.stop()
    def open_expert(self):self.workspaces.setCurrentWidget(self.full)
    def open_model(self):
        if self.busy():return
        path,_=QFileDialog.getOpenFileName(self,'打开结构',str(BASE.parent/'models'),'结构 (*.cfg *.cif *.xsf *.lmp *.data *.xyz *.pos *.pdb);;所有文件 (*)')
        if path:self.open_structure_path(path)
    def open_structure_path(self,path):
        if self.busy():return
        b=self.quick
        if not b.apply_parameters():return
        b.begin_model('five_step');b.steps[0]['params'].update(source='导入结构',input=str(path),orthogonal='否');b.refresh_steps(0);b.persist();self.workspaces.setCurrentWidget(b);b.run_next()
    def open_project(self):
        if self.busy():return
        path,_=QFileDialog.getOpenFileName(self,'打开项目',str(DATA/'projects'),'建模或 AI 工程 (model-project.json ai-plan.json);;JSON (*.json)')
        if not path:return
        try:
            data=json.loads(Path(path).read_text(encoding='utf-8'))
            if isinstance(data.get('plan'),dict) and 'route' in data['plan']:
                self.ai.restore_plan(Path(path));self.workspaces.setCurrentWidget(self.ai);return
            if 'model' not in data:self.full.restore(data);self.open_expert();return
            b=self.quick if data['model']=='five_step' else self.wizard
            if not b.apply_parameters():return
            b.persist();b.restore(Path(path));self.workspaces.setCurrentWidget(b)
        except (OSError,ValueError,KeyError,TypeError) as e:QMessageBox.warning(self,'打开失败',str(e))
    def save_project(self):
        if self.workspaces.currentWidget()==self.full:self.full.save_workflow()
        elif self.workspaces.currentWidget()==self.ai:
            self.ai.status.setText('AI 需求与方案已随项目自动保存。' if self.ai.project else '请先输入需求并生成方案。')
        else:self.active_builder().save_as()
    def export(self):
        if self.workspaces.currentWidget()==self.ai and not self.ai.builder:self.ai.status.setText('请先执行建模方案，再导出结构。');return
        b=self.active_builder()
        if b==self.commands:
            b.open_outputs();return
        if getattr(b,'plan',{}).get('route')=='commands':
            self.ai.show_builder();return
        if b.steps:self.workspaces.setCurrentWidget(b);b.step_list.setCurrentRow(len(b.steps)-1)
    def end_project(self,checked=False,confirm=True):
        active=self.workspaces.currentWidget();root=self.ai.project if active==self.ai else Path(self.full.cwd.text()) if active==self.full else self.active_builder().project
        if root is None:return
        try:
            root=validate(root);files=[p for p in root.rglob('*') if p.is_file()]
            if confirm and QMessageBox.question(self,'结束本项目',f'停止此工程任务并永久删除目录内 {len(files)} 个文件：\n{root}\n包括生成模型、AI 方案与日志。外部原件和其他工程保留。请先另存需要的结果。是否继续？')!=QMessageBox.StandardButton.Yes:return
            self.ai.reset_project(root);self.commands.reset_project(root)
            for b in [self.quick,self.wizard]:
                if b.project and b.project.resolve()==root:
                    b.running=False;b.run_all=False;b.cancelled=True;b.timer.stop();stop_process(b.process);b.process=None;b.project=None;b.steps=[];b.model_id=None;b.form_index=None;b.inputs={};b.record=None;b.running_index=None
                    while b.form.rowCount():b.form.removeRow(0)
                    b.refresh_steps();b.view.points=None;b.view.update();b.project_title.setText('项目已结束');b.status.setText('工程任务已结束，生成文件已清理。');b.summary.clear();b.log.clear();b.command.clear()
            if Path(self.full.cwd.text()).resolve()==root:
                f=self.full;f.timer.stop();stop_process(f.process);f.process=None
                if getattr(f,'log_stream',None) and not f.log_stream.closed:f.log_stream.close()
                f.clear_steps();f.cwd.setText(str(DATA/'projects'/'full-workspace'));f.log.clear()
            if self.current and self.current.parent.resolve()==root:self.current=None
            erase(root);self.statusBar().showMessage('工程已结束并清理。')
        except (OSError,ValueError,KeyError,RuntimeError) as e:
            if not confirm:raise
            QMessageBox.warning(self,'工程未清理',str(e))
    def help(self):QDesktopServices.openUrl(QUrl.fromLocalFile(str(BASE.parent/'README.txt')))
    def closeEvent(self,event):
        if self.busy():QMessageBox.information(self,'任务进行中','请先停止或完成任务。');event.ignore();return
        for b in [self.quick,self.wizard]:
            if not b.apply_parameters():event.ignore();return
            b.persist()
        self.ai.save_session();event.accept()

if __name__=='__main__':
    app=QApplication(sys.argv)
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/msyh.ttc')
    app.setFont(QFont('Microsoft YaHei',10));app.setStyle('Fusion');app.setStyleSheet('QWidget{font-family:"Microsoft YaHei";font-size:13px} QPushButton{padding:8px 14px} QTabBar::tab{padding:8px 24px} QSpinBox,QDoubleSpinBox,QComboBox{min-height:28px}')
    win=Window();win.show()
    if not any(x in sys.argv for x in ['--screenshot','--full-screenshot']):
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0,win.choose_startup_task)
    if '--screenshot' in sys.argv:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(1500,lambda:(win.grab().save(str(DATA/'screenshot.png')),app.quit()))
    if '--full-screenshot' in sys.argv:
        from PySide6.QtCore import QTimer
        win.workspaces.setCurrentWidget(win.full)
        QTimer.singleShot(1500,lambda:(win.grab().save(str(DATA/'full-screenshot.png')),app.quit()))
    sys.exit(app.exec())
