from paths import DATA
"""Guided staged construction with immutable artifacts and dependency invalidation."""
import json,sys,time,re,hashlib,subprocess
from pathlib import Path
from PySide6.QtCore import Qt,QProcess,QTimer,QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QPushButton,QTreeWidget,QTreeWidgetItem,QListWidget,QSplitter,QComboBox,QLineEdit,QDoubleSpinBox,QSpinBox,QScrollArea,QPlainTextEdit,QMessageBox,QFileDialog,QTabWidget,QProgressBar)
from model_recipes import MODELS,BY_ID,new_steps,validate_stage,build_command
from catalog import BASE,DOC

def btn(title,fn,layout):
    b=QPushButton(title);b.clicked.connect(fn);layout.addWidget(b);return b

class ModelWizard(QWidget):
    def __init__(self,owner,view_factory):
        super().__init__();self.owner=owner;self.model_id=None;self.steps=[];self.project=None;self.running=False;self.process=None;self.run_all=False;self.inputs={};self.form_index=None;self.running_index=None;self.phase=None;self.record=None;self.logs='';self.cancelled=False
        layout=QVBoxLayout(self);head=QLabel('选择模型 → 从晶胞开始逐步构建 → 检查与导出');head.setStyleSheet('font-size:20px;font-weight:bold;color:#185abd;padding:8px');layout.addWidget(head)
        body=QSplitter();layout.addWidget(body,1)
        left=QWidget();ll=QVBoxLayout(left);left.setMinimumWidth(235);body.addWidget(left)
        self.search=QLineEdit();self.search.setPlaceholderText('搜索目标模型…');ll.addWidget(self.search)
        self.models=QTreeWidget();self.models.setHeaderLabel('模型库');ll.addWidget(self.models,1);groups={}
        for m in MODELS:
            if m['category'] not in groups:groups[m['category']]=QTreeWidgetItem(self.models,[m['category']])
            item=QTreeWidgetItem(groups[m['category']],[m['title']]);item.setData(0,Qt.ItemDataRole.UserRole,m['id'])
        self.models.expandAll();self.models.currentItemChanged.connect(self.describe_model);self.search.textChanged.connect(self.filter_models)
        self.model_description=QLabel();self.model_description.setWordWrap(True);ll.addWidget(self.model_description)
        self.choose_button=btn('选用此模型 · 导入构建步骤',self.choose_model,ll)
        mid=QWidget();ml=QVBoxLayout(mid);body.addWidget(mid);mid.setMinimumWidth(365)
        self.project_title=QLabel('尚未选择模型');self.project_title.setStyleSheet('font-weight:bold;font-size:16px');ml.addWidget(self.project_title)
        self.step_list=QListWidget();self.step_list.setMaximumHeight(235);self.step_list.currentRowChanged.connect(self.show_step);ml.addWidget(self.step_list)
        self.step_title=QLabel('构建步骤');self.step_title.setStyleSheet('font-weight:bold;font-size:16px;color:#185abd');ml.addWidget(self.step_title)
        self.explanation=QLabel('选择左侧模型，自动加载从晶胞到导出的路线。');self.explanation.setWordWrap(True);ml.addWidget(self.explanation)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.form_holder=QWidget();self.form=QFormLayout(self.form_holder);self.scroll.setWidget(self.form_holder);ml.addWidget(self.scroll,1)
        self.validation=QLabel();self.validation.setWordWrap(True);self.validation.setStyleSheet('color:#a4262c');ml.addWidget(self.validation)
        row=QHBoxLayout();ml.addLayout(row);self.apply_button=btn('应用参数',self.apply_parameters,row);btn('本步官方说明',self.open_doc,row)
        row=QHBoxLayout();ml.addLayout(row);self.next_button=btn('执行下一步',self.run_next,row);self.all_button=btn('连续完成剩余步骤',self.run_remaining,row);self.stop_button=btn('停止',self.stop,row)
        self.progress=QProgressBar();ml.addWidget(self.progress)
        row=QHBoxLayout();ml.addLayout(row);btn('保存工程',self.save_as,row);btn('打开工程',self.load_project,row)
        right=QWidget();rl=QVBoxLayout(right);body.addWidget(right);body.setSizes([255,460,650]);body.setStretchFactor(2,1)
        self.summary=QLabel('每完成一步，将显示实际原子数、组成和模型预览。');self.summary.setWordWrap(True);rl.addWidget(self.summary)
        self.view=view_factory();self.view.setMinimumSize(300,230);rl.addWidget(self.view,1)
        self.tabs=QTabWidget();self.tabs.setMaximumHeight(200);rl.addWidget(self.tabs)
        self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.document().setMaximumBlockCount(2000);self.tabs.addTab(self.log,'本步日志')
        self.command=QPlainTextEdit();self.command.setReadOnly(True);self.tabs.addTab(self.command,'本步执行命令')
        self.caution=QLabel();self.caution.setWordWrap(True);rl.addWidget(self.caution)
        row=QHBoxLayout();rl.addLayout(row);btn('打开工程目录',self.open_folder,row);btn('交给完整功能工作区继续处理',self.send_to_full,row)
        self.status=QLabel('就绪');self.status.setWordWrap(True);layout.addWidget(self.status)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.timeout)
        self.models.setCurrentItem(groups[MODELS[0]['category']].child(0));self.update_controls()
    def busy(self):return self.running or self.process is not None
    def selected_model(self):
        item=self.models.currentItem();return BY_ID.get(item.data(0,Qt.ItemDataRole.UserRole)) if item else None
    def describe_model(self,*_):
        m=self.selected_model();self.model_description.setText((m['summary']+'\n\n路线：'+' → '.join(s['title'] for s in m['steps'])+'\n\n'+m['caution']) if m else '选择具体模型查看构建路线。')
        self.choose_button.setEnabled(m is not None and not self.busy())
    def filter_models(self,text):
        for i in range(self.models.topLevelItemCount()):
            group=self.models.topLevelItem(i)
            for j in range(group.childCount()):
                item=group.child(j);m=BY_ID[item.data(0,Qt.ItemDataRole.UserRole)];item.setHidden(text.casefold() not in (m['title']+m['summary']+m['category']).casefold())
            group.setHidden(all(group.child(j).isHidden() for j in range(group.childCount())))
    def choose_model(self):
        if self.owner.busy():return
        m=self.selected_model()
        if not m:return
        if not self.apply_parameters():return
        if self.steps and QMessageBox.question(self,'新建模型工程','当前工程会自动保存；是否为选定模型新建工程？')!=QMessageBox.StandardButton.Yes:return
        self.begin_model(m['id'])
    def begin_model(self,model_id,project=None):
        if self.busy():raise ValueError('任务运行中')
        self.ai_atom_limit=None
        if self.project:self.persist()
        self.form_index=None;self.inputs={};self.model_id=model_id;self.steps=new_steps(model_id);self.project=project if project is not None else self.owner.directory();self.record=None;self.log.clear();self.command.clear();self.view.points=None;self.view.update()
        self.project_title.setText(BY_ID[model_id]['title']);self.caution.setText(BY_ID[model_id]['caution']);self.summary.setText('工程已建立；请确认第一步材料参数。');self.refresh_steps(0);self.persist();self.status.setText('已导入 '+str(len(self.steps))+' 个步骤；从基础单元开始构建。')
        self.sync_model_tree()
    def sync_model_tree(self):
        self.search.clear()
        for i in range(self.models.topLevelItemCount()):
            group=self.models.topLevelItem(i)
            for j in range(group.childCount()):
                item=group.child(j)
                if item.data(0,Qt.ItemDataRole.UserRole)==self.model_id:self.models.setCurrentItem(item);return
    def refresh_steps(self,selected=None):
        current=self.step_list.currentRow() if selected is None else selected
        self.step_list.blockSignals(True);self.step_list.clear()
        labels={'pending':'待执行','done':'已完成','running':'执行中','failed':'失败','stale':'需重算','cancelled':'已停止'}
        for i,s in enumerate(self.steps):self.step_list.addItem(f"{i+1:02d}  {s['title']}   · {labels.get(s['status'],s['status'])}")
        self.step_list.blockSignals(False)
        if self.steps:self.step_list.setCurrentRow(max(0,min(current,len(self.steps)-1)));self.show_step(self.step_list.currentRow())
        self.progress.setRange(0,max(1,len(self.steps)));self.progress.setValue(sum(s['status']=='done' for s in self.steps));self.update_controls()
    def show_step(self,index):
        if self.form_index is not None and index!=self.form_index and not self.busy():
            if not self.commit_form(self.form_index):
                self.step_list.blockSignals(True);self.step_list.setCurrentRow(self.form_index);self.step_list.blockSignals(False);return
        while self.form.rowCount():self.form.removeRow(0)
        self.inputs={};self.validation.clear()
        if not 0<=index<len(self.steps):return
        self.form_index=index
        s=self.steps[index];self.step_title.setText(f"第 {index+1} 步 · {s['title']}");self.explanation.setText(s['description'])
        for f in s['fields']:
            v=s['params'][f['key']]
            if f['kind']=='choice':w=QComboBox();w.addItems(f['choices']);w.setCurrentText(v)
            elif f['kind']=='text':w=QLineEdit(v)
            else:
                w=QSpinBox() if f['kind']=='int' else QDoubleSpinBox();w.setRange(f['min'],f['max'])
                if f['kind']=='float':w.setDecimals(5)
                w.setValue(v)
            self.inputs[f['key']]=w;self.form.addRow(f['label'],w)
        self.form_holder.setEnabled(not self.busy())
        if s.get('summary'):
            self.show_summary(s)
            preview=s.get('preview')
            if preview and (self.project/preview).exists():
                try:self.view.load(json.loads((self.project/preview).read_text(encoding='utf-8')))
                except (ValueError,OSError):pass
        else:
            self.summary.setText('当前步骤尚无有效结果。执行完成后显示本步模型。');self.view.points=None;self.view.update()
        if s.get('argv'):self.command.setPlainText(subprocess.list2cmdline(['atomsk']+s['argv']))
        else:self.command.setPlainText('执行时依据已完成的前置模型和当前参数生成命令。')
        if not self.busy():
            logpath=self.project/s['log'] if s.get('log') else None
            try:self.log.setPlainText(logpath.read_text(encoding='utf-8')[-150000:] if logpath and logpath.exists() else '当前步骤尚无运行日志。')
            except OSError:self.log.setPlainText('本步日志无法读取。')
    def apply_parameters(self):
        if self.busy():return False
        i=self.form_index
        if i is None:return True
        if not self.commit_form(i):return False
        self.refresh_steps(i);return True
    def commit_form(self,i):
        params={}
        for k,w in self.inputs.items():params[k]=w.currentText() if isinstance(w,QComboBox) else w.text().strip() if isinstance(w,QLineEdit) else w.value()
        s=self.steps[i];old=s['params'];s['params']=params
        try:validate_stage(s)
        except ValueError as ex:s['params']=old;self.validation.setText(str(ex));return False
        if old!=params:
            self.invalidate_from(i);self.persist();self.status.setText('参数已更新；本步及后续结果需重新生成，原文件已保留。')
            for j in range(i,len(self.steps)):
                item=self.step_list.item(j)
                if item:item.setText(f"{j+1:02d}  {self.steps[j]['title']}   · 需重算")
            self.progress.setValue(sum(s['status']=='done' for s in self.steps))
        return True
    def invalidate_from(self,i):
        for s in self.steps[i:]:
            s['status']='stale' if s.get('output') else 'pending';s['output']=None;s['summary']=None;s.pop('preview',None);s.pop('argv',None);s.pop('log',None);s.pop('plan',None)
    def update_controls(self):
        active=self.busy();has=bool(self.steps)
        self.choose_button.setEnabled(not active and self.selected_model() is not None);self.apply_button.setEnabled(not active and has);self.next_button.setEnabled(not active and has);self.all_button.setEnabled(not active and has);self.stop_button.setEnabled(active);self.form_holder.setEnabled(not active)
        self.step_list.setEnabled(not active)
    def run_next(self):self.start_route(False)
    def run_remaining(self):self.start_route(True)
    def start_route(self,continuous):
        if self.owner.busy() or not self.steps:return
        if not self.apply_parameters():return
        self.run_all=continuous;self.cancelled=False;self.running=True;self.update_controls();self.execute_next()
    def execute_next(self):
        if not self.running:return
        i=next((i for i,s in enumerate(self.steps) if s['status']!='done'),None)
        if i is None:
            self.running=False;self.status.setText('全部构建步骤已完成。最终文件：'+str(self.project/self.steps[-1]['output']));self.update_controls();self.persist();return
        self.running_index=i;s=self.steps[i]
        self.record=f'run_{i+1:02d}_{time.time_ns()}';self.logs='';self.log.clear();s['log']=self.record+'.log'
        try:
            (self.project/(self.record+'.json')).write_text(json.dumps(dict(model=self.model_id,step=s['key'],params=s['params']),ensure_ascii=False,indent=2),encoding='utf-8')
            # Check prerequisites are still present; external edits invalidate their descendants.
            for j,prev in enumerate(self.steps[:i]):
                path=self.project/prev['output']
                if not path.is_file() or path.stat().st_size!=prev.get('size') or path.stat().st_mtime_ns!=prev.get('mtime_ns'):
                    self.invalidate_from(j);raise ValueError(f'第 {j+1} 步文件已丢失或被修改，请重新执行。')
            suffix=s['params']['format'] if s['key']=='export' else 'cfg'
            if getattr(self,'ai_atom_limit',None):
                from ai_planner import check_budget
                check_budget(self.steps,i,self.ai_atom_limit)
            output=f"step_{i+1:02d}_{s['key']}_{time.time_ns()}.{suffix}"
            if self.model_id=='five_step' or s['key']=='export':
                from five_recipe import build_plan
                from model_recipes import LATTICES,species,axes_valid
                self.pending_commands,files=build_plan(self.steps,i,output,(LATTICES,species,axes_valid))
                args=self.pending_commands[0]['args']
                s['plan']=self.pending_commands.copy()
            else:
                args,files=build_command(self.model_id,self.steps,i,output)
                self.pending_commands=[dict(tool='atomsk',args=args)] if args else []
            for name,text in files.items():(self.project/name).write_text(text,encoding='utf-8')
            if s['key']=='check':output=self.steps[i-1]['output']
            s.update(status='running',argv=args);self.expected=output
            (self.project/(self.record+'.json')).write_text(json.dumps(dict(model=self.model_id,step=s['key'],params=s['params'],argv=args,plan=s.get('plan')),ensure_ascii=False,indent=2),encoding='utf-8')
            self.refresh_steps(i);self.command.setPlainText(subprocess.list2cmdline(['atomsk']+args) if args else '读取前一步结构，核对原子数、组成和晶胞。');self.status.setText(f'正在执行第 {i+1} 步：{s["title"]}')
            if args:self.launch_pending()
            else:self.inspect()
        except (ValueError,OSError,KeyError) as ex:self.fail(str(ex))
    def launch_pending(self):
        item=self.pending_commands.pop(0)
        if item['tool']=='python':self.launch(sys.executable,[str(BASE/'stage_tools.py'),*item['args']],'engine')
        else:self.launch(str(self.owner.engine_path),item['args'],'engine')
    def launch(self,exe,args,phase):
        self.phase=phase;self.process=QProcess(self);self.process.setWorkingDirectory(str(self.project));self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read_output);self.process.finished.connect(self.finished);self.process.errorOccurred.connect(self.process_error)
        if self.model_id=='five_step':
            from PySide6.QtCore import QProcessEnvironment
            env=QProcessEnvironment.systemEnvironment();env.insert('OMP_NUM_THREADS',str(self.steps[1]['params']['threads']));self.process.setProcessEnvironment(env)
        self.process.start(exe,args);self.timer.start(30*60*1000)
    def read_output(self):
        if self.process:
            text=bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace');self.logs+=text;self.log.insertPlainText(text);self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())
    def process_error(self,error):
        if error==QProcess.ProcessError.FailedToStart:
            reason=self.process.errorString();self.process.deleteLater();self.process=None;self.timer.stop();self.fail('无法启动进程：'+reason)
    def finished(self,code,status):
        if self.process is None:return
        self.read_output();self.process.deleteLater();self.process=None;self.timer.stop()
        (self.project/(self.record+'.log')).write_text(self.logs,encoding='utf-8')
        if self.cancelled:self.fail('任务已停止；保留已有检查点。',cancelled=True);return
        if code!=0 or re.search(r'\bERROR\b|X!X|FATAL',self.logs,re.I):self.fail('本步骤执行失败，请查看日志。');return
        if self.phase=='engine':
            if self.pending_commands:self.launch_pending();return
            if not (self.project/self.expected).is_file():self.fail('Atomsk 没有生成预期文件。');return
            self.inspect();return
        try:
            d=json.loads((self.project/self.preview_name).read_text(encoding='utf-8'));s=self.steps[self.running_index]
            if not d['finite'] or d['count']<1:raise ValueError('模型检查未通过')
            # Export formats can omit cell information (plain XYZ); geometry inspection still uses the authoritative CFG.
            path=self.project/self.expected;stat=path.stat()
            s.update(status='done',output=self.expected,summary={k:v for k,v in d.items() if k not in ['points','grains','species']},preview=self.preview_name,size=stat.st_size,mtime_ns=stat.st_mtime_ns)
            if s['key']=='export' and s['params']['format']=='xyz':s['summary']['validation_source']=self.steps[self.running_index-1]['output']
            self.owner.current=path;self.owner.oriented=False;self.refresh_steps(self.running_index);self.persist()
            self.status.setText(f'第 {self.running_index+1} 步完成：{d["count"]:,} 个原子。'+(' 日志含警告，请检查。' if 'WARNING' in self.logs else ''))
            if self.run_all:QTimer.singleShot(0,self.execute_next)
            else:self.running=False;self.update_controls()
        except (ValueError,OSError,KeyError) as ex:self.fail('结果读取失败：'+str(ex))
    def inspect(self):
        self.preview_name=self.record+'_preview.json'
        s=self.steps[self.running_index]
        source=self.steps[self.running_index-1]['output'] if s['key']=='export' and s['params']['format']=='xyz' else self.expected
        self.launch(sys.executable,[str(BASE/'preview.py'),str(self.project/source),str(self.project/self.preview_name)],'inspect')
    def fail(self,message,cancelled=False):
        self.running=False;self.run_all=False;self.timer.stop()
        if self.running_index is not None:self.steps[self.running_index]['status']='cancelled' if cancelled else 'failed'
        if self.record and self.project:(self.project/(self.record+'.log')).write_text(self.logs+'\n'+message,encoding='utf-8')
        self.status.setText(message);self.validation.setText(message);self.persist();self.refresh_steps(self.running_index);self.validation.setText(message)
    def stop(self):
        self.cancelled=True;self.run_all=False
        if self.process:self.process.kill()
        elif self.running:self.fail('任务已停止。',cancelled=True)
    def timeout(self):
        self.cancelled=True;self.logs+='\n30 分钟超时，已停止本步骤。\n'
        if self.process:self.process.kill()
    def show_summary(self,s):
        d=s['summary'];cell=d['cell'];lengths=[sum(cell[i][j]**2 for i in range(3))**.5 for j in range(3)]
        self.summary.setText(f"{d['count']:,} 原子 · "+' / '.join(f'{k}: {v:,}' for k,v in d['composition'].items())+'\n晶胞边长 / Å：'+', '.join(f'{x:.3f}' for x in lengths)+'\n检查：非空、有限坐标、有效晶胞。结构尚未进行能量弛豫验证。')
        if d.get('validation_source'):self.summary.setText(self.summary.text()+'\nXYZ 不保存晶胞；上述晶胞数据来自导出前 CFG 检查点。')
    def persist(self):
        if self.project:
            (self.project/'model-project.json').write_text(json.dumps(dict(schema=1,model=self.model_id,steps=self.steps),ensure_ascii=False,indent=2),encoding='utf-8')
    def save_as(self):
        if not self.project or self.busy():return
        if self.apply_parameters():self.persist();self.status.setText('工程已保存：'+str(self.project/'model-project.json'))
    def load_project(self):
        if self.owner.busy():return
        if not self.apply_parameters():return
        self.persist()
        path,_=QFileDialog.getOpenFileName(self,'打开建模工程',str(DATA/'projects'),'建模工程 (model-project.json)')
        if path:
            try:self.restore(Path(path))
            except (ValueError,KeyError,TypeError,OSError) as ex:QMessageBox.warning(self,'工程读取失败',str(ex))
    def restore(self,path):
        data=json.loads(path.read_text(encoding='utf-8'))
        if data['schema']!=1 or data['model'] not in BY_ID:raise ValueError('工程版本或模型类型无效')
        steps=new_steps(data['model']);saved=data['steps']
        if len(steps)!=len(saved):raise ValueError('步骤数量与模板不一致')
        invalid=False
        for i,(s,old) in enumerate(zip(steps,saved)):
            if s['key']!=old['key']:raise ValueError('步骤顺序无效')
            s['params'].update(old['params']);validate_stage(s)
            for key in ['output','preview','log']:
                name=old.get(key)
                if name and (Path(name).name!=name or not name.isascii()):raise ValueError('工程文件引用必须是目录内的英文文件名')
            output=old.get('output');p=path.parent/output if output else None
            if not invalid and old['status']=='done' and p and p.is_file() and p.stat().st_size==old.get('size') and p.stat().st_mtime_ns==old.get('mtime_ns'):
                s.update({k:old[k] for k in ['status','output','summary','preview','size','mtime_ns']})
                if old.get('log'):s['log']=old['log']
                if old.get('plan'):s['plan']=old['plan']
            else:invalid=True;s['status']='pending'
        self.form_index=None;self.inputs={};self.project=path.parent;self.model_id=data['model'];self.steps=steps;self.project_title.setText(BY_ID[self.model_id]['title']);self.caution.setText(BY_ID[self.model_id]['caution']);self.refresh_steps(0);self.status.setText('工程已加载；失效或未完成的步骤需继续执行。')
        self.sync_model_tree()
    def open_doc(self):
        i=self.step_list.currentRow()
        if i>=0:QDesktopServices.openUrl(QUrl(self.steps[i]['source_url']) if self.steps[i].get('source_url') else QUrl.fromLocalFile(str(DOC/self.steps[i]['source'])))
    def open_folder(self):
        if self.project:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.project)))
    def send_to_full(self):
        if self.owner.busy():return
        if not self.apply_parameters():return
        done=[s for s in self.steps if s['status']=='done' and s.get('output')]
        if not done:return
        # Use the latest native CFG checkpoint so auxiliary metadata is retained.
        s=next((s for s in reversed(done) if s['output'].endswith('.cfg')),done[-1]);self.owner.current=self.project/s['output']
        if self.owner.full.steps:
            if QMessageBox.question(self,'替换完整工作区流程','将当前模型送入一个新的转换流程，替换完整工作区未保存的流程？')!=QMessageBox.StandardButton.Yes:return
            self.owner.full.clear_steps()
        self.owner.full.cwd.setText(str(self.project));self.owner.full.current_model();self.owner.workspaces.setCurrentWidget(self.owner.full)
