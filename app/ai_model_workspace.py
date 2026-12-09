from paths import DATA
"""Conversation-first workspace sharing the validated planner and runner."""
import json,os
from paths import BASE
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QSplitter,QLabel,QComboBox
from ai_panel import AIPanel
from atom_view import View

class AIModelWorkspace(AIPanel):
    def __init__(self,owner):
        super().__init__(owner)
        self.inline_execution=True
        self.planner_script="task_dispatcher.py"
        self.task_state={}
        self.preview_paths=[]
        self.seen=set()
        from PySide6.QtWidgets import QTextBrowser,QPushButton,QHBoxLayout,QFrame
        outer=self.layout()
        # Retire the old form layout; preserve backend controls in an optional drawer.
        retired=QWidget(self);retired.hide()
        def detach(layout):
            while layout.count():
                item=layout.takeAt(0)
                if item.widget():item.widget().setParent(retired)
                elif item.layout():detach(item.layout())
        detach(outer)
        self.setStyleSheet("QLabel{color:#26364d} QPlainTextEdit,QTextBrowser{border:1px solid #dce4ee;border-radius:10px;padding:10px;background:white} QPushButton{padding:8px 12px;border-radius:7px;background:#e9eff7} QPushButton#send{background:#2463eb;color:white;font-weight:600}")
        header=QHBoxLayout();outer.addLayout(header)
        heading=QLabel('AI 协助生成模型  /  对话实验室');heading.setStyleSheet('font-size:21px;font-weight:600');header.addWidget(heading);header.addStretch()
        self.model.blockSignals(True);self.model.clear();self.model.addItems(['gpt-oss:20b','gpt-oss:20b-fast','gpt-oss:20b-short','qwen3.5:9b','qwen3.5:4b']);self.model.blockSignals(False);header.addWidget(self.model);header.addWidget(self.new_chat_button)
        self.phase=QLabel('就绪 · 说出目标，自动匹配例子并构建第一版');outer.addWidget(self.phase)
        split=QSplitter(Qt.Orientation.Horizontal);outer.addWidget(split,1)
        left=QWidget();column=QVBoxLayout(left);split.addWidget(left)
        self.chat=QTextBrowser();self.chat.setOpenExternalLinks(False);column.addWidget(self.chat,1)
        self.query.setMaximumHeight(120);self.query.setPlaceholderText('描述要构建的模型。AI 自动找例子、填参数并执行；未指定项采用例子默认值。');column.addWidget(self.query)
        actions=QHBoxLayout();column.addLayout(actions)
        self.send=QPushButton('发送');self.send.setObjectName('send');self.send.clicked.connect(self.send_message);actions.addWidget(self.send)
        actions.addWidget(self.stop_button)
        templates=QPushButton('多工具建模示例');templates.clicked.connect(self.show_joint_templates);actions.addWidget(templates);actions.addStretch()
        detail=QPushButton('方案与执行详情');detail.setCheckable(True);actions.addWidget(detail)
        right=QWidget();r=QVBoxLayout(right);split.addWidget(right)
        self.preview_label=QLabel('模型画布 · 等待第一次构建');self.preview_label.setWordWrap(True);r.addWidget(self.preview_label)
        self.versions=QComboBox();self.versions.setPlaceholderText('结果版本 · 切换仅查看');r.addWidget(self.versions)
        self.view=View();self.view.theme.setCurrentIndex(0);r.addWidget(self.view,1)
        hint=QLabel('旋转：拖动  ·  缩放：滚轮  ·  平移：Shift + 拖动\n完整原子结构保存在项目中；画布可能采用抽样显示。');hint.setWordWrap(True);r.addWidget(hint)
        self.drawer=QWidget();dl=QVBoxLayout(self.drawer);dl.addWidget(self.plan_tabs);dl.addWidget(self.details);dl.addWidget(self.execute_button);dl.addWidget(self.retry_box);dl.addWidget(self.allow_assumptions);outer.addWidget(self.drawer);self.drawer.hide();detail.toggled.connect(self.drawer.setVisible)
        outer.addWidget(self.status);split.setSizes([520,850])
        self.versions.currentIndexChanged.connect(self.show_version)
        for widget in [self.model,self.new_chat_button,self.query,self.stop_button,self.plan_tabs,self.details,self.execute_button,self.retry_box,self.allow_assumptions,self.status]:widget.show()
        self.render_history()
        from PySide6.QtNetwork import QNetworkAccessManager
        from PySide6.QtCore import QTimer
        self.network=QNetworkAccessManager(self);self.health_pending=False
        self.health_label=QLabel('本地服务检查中');header.addWidget(self.health_label)
        self.health_timer=QTimer(self);self.health_timer.timeout.connect(self.check_health);self.health_timer.start(60000)
        QTimer.singleShot(0,self.check_health)

    def show_joint_templates(self):
        from PySide6.QtWidgets import QDialog,QVBoxLayout,QComboBox,QTextBrowser,QPushButton
        from lammps_methods import TEMPLATES
        examples=list(TEMPLATES)+[
            {'title':'pymatgen + atomman + Atomsk + ASE + LAMMPS 混合构建','method':'匹配Cu/Ni界面 → Ni单空位 → 新建Al组件并定位 → 平移 → 正弦位移 → 逐步校验','requires':['有限非周期几何模型；不执行混合元素势函数弛豫'],'status':'五工具事务已实际执行验证','sources':['https://pymatgen.org/pymatgen.analysis.interfaces.html','https://www.ctcms.nist.gov/potentials/atomman/']},
            {'title':'atomman 铝刃型位错（NIST教学例）','method':'FCC晶胞 → 弹性位错解 → 单位错构型 → 显示，可继续DXA分析','requires':['默认Al教学弹性常数105/70/45 GPa；位错线方向周期，未弛豫'],'status':'4320原子样例通过DXA位错识别','sources':['https://www.ctcms.nist.gov/potentials/atomman/tutorial/4.9._Dislocation_configurations_generator.html']},
            {'title':'pymatgen SrTiO3 指定晶面表面','method':'理想钙钛矿晶胞 → 选择晶面 → 薄板/真空层 → 面内扩胞','requires':['默认晶格3.905 Å及首个终止方案仅作初始几何；非表面能最优结论'],'status':'SrTiO3 (001)薄板已实际执行验证','sources':['https://pymatgen.org/pymatgen.core.html']},
        ]
        dialog=QDialog(self);dialog.setWindowTitle('多工具建模示例与适用条件');dialog.resize(760,580)
        layout=QVBoxLayout(dialog);choice=QComboBox();choice.addItems([t['title'] for t in examples]);layout.addWidget(choice)
        info=QTextBrowser();layout.addWidget(info)
        def show(index):
            t=examples[index];info.setPlainText(t['title']+'\n\n步骤：'+t['method']+'\n\n前提：'+'；'.join(t['requires'])+'\n\n执行状态：'+t['status']+'\n\n官方来源：\n'+'\n'.join(n if n.startswith('https://') else 'https://docs.lammps.org/'+n+'.html' for n in t['sources']))
        choice.currentIndexChanged.connect(show);show(0)
        button=QPushButton('将示例要求放入输入框');layout.addWidget(button)
        samples=['用LAMMPS将铜单晶裁成半径10Å的球体','在当前模型上方10Å添加一个半径5Å的铜球','构建正弦波状石墨烯，振幅2Å，波长20Å','创建铜纳米球并使用纯Cu示例EAM做能量最小化']
        samples+=['用pymatgen构建非周期Cu(001)/Ni(001)共格界面，各厚8Å，间距2Å，应变不超过5%；用atomman在Ni组件中心附近生成单空位；用Atomsk在界面上方5Å添加2x2x2晶胞Al块，用ASE把Al沿X平移2Å，最后用LAMMPS对全部原子施加沿x变化的z向正弦位移，振幅0.2Å，波长20Å，不弛豫。','用atomman构建铝刃型位错，采用NIST教学例的弹性常数，尺寸至少20x50x50Å，保留位错线方向周期，不弛豫。','用pymatgen构建SrTiO3 (001)表面，薄板厚度10Å、真空12Å、面内重复2x2，采用默认终止面。']
        def use():self.query.setPlainText(samples[choice.currentIndex()]);dialog.accept()
        button.clicked.connect(use);dialog.exec()

    def check_health(self):
        if self.health_pending or self.busy():return
        from PySide6.QtNetwork import QNetworkRequest
        from PySide6.QtCore import QUrl
        request=QNetworkRequest(QUrl('http://localhost:11434/api/tags'));request.setTransferTimeout(3000)
        reply=self.network.get(request);self.health_pending=True
        def done():
            try:
                data=json.loads(bytes(reply.readAll()).decode('utf-8'))
                ready=self.model.currentText() in [m['name'] for m in data.get('models',[])]
                self.health_label.setText('● 本地模型可用' if ready else '所选模型未安装')
            except (ValueError,KeyError):self.health_label.setText('服务离线 · 发送时尝试启动')
            finally:self.health_pending=False;reply.deleteLater()
        reply.finished.connect(done)

    def render_history(self):
        super().render_history()
        if not hasattr(self,'chat'):return
        import html
        blocks=[]
        for m in self.history:
            label='你' if m['role']=='user' else '建模助手'
            blocks.append('<p style="color:#2463eb"><b>'+label+'</b></p><p>'+html.escape(m['content']).replace('\n','<br>')+'</p><hr>')
        self.chat.setHtml(''.join(blocks) or '<h2>从一个想法开始</h2><p>告诉我材料、形状或研究目标。我会选择最接近的实例，填写参数并执行。</p><p>例如：构建铜纳米颗粒。<br>没有指定的参数沿用实例；看到模型后，直接告诉我怎么改。</p>')
        self.chat.verticalScrollBar().setValue(self.chat.verticalScrollBar().maximum())

    def update_controls(self):
        super().update_controls()
        if hasattr(self,'send'):self.send.setEnabled(not self.busy() and not self.executing)

    def send_message(self):
        self.allow_assumptions.setChecked(True)
        self.start(True)

    def discuss_message(self):
        if self.owner.busy():return
        query=self.query.toPlainText().strip()
        if not query:return
        import sys
        from PySide6.QtCore import QProcess,QProcessEnvironment
        self.advisor_query=query
        self.advisor_dir=self.owner.directory()
        task={'query':query,'model':self.model.currentText(),'history':self.history[-8:],'current_summary':(self.last_plan or {}).get('summary',''),'status':self.status.text()}
        path=self.advisor_dir/'conversation-task.json';path.write_text(json.dumps(task,ensure_ascii=False),encoding='utf-8')
        self.process=QProcess(self);env=QProcessEnvironment.systemEnvironment();env.insert('PYTHONIOENCODING','utf-8');self.process.setProcessEnvironment(env)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.finished.connect(self.advisor_finished)
        self.process.errorOccurred.connect(self.failed_start)
        self.process.start(sys.executable,[str(BASE/'conversation_agent.py'),str(path),str(self.advisor_dir/'conversation-result.json')])
        self.status.setText('本地 AI 正在理解这条消息…');self.deadline.start(240000);self.update_controls()

    def advisor_finished(self,code,status):
        if self.process is None:return
        logs=bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace')
        self.process.deleteLater();self.process=None;self.deadline.stop()
        try:
            if code:raise ValueError(logs[-1200:])
            result=json.loads((self.advisor_dir/'conversation-result.json').read_text(encoding='utf-8'))
            if result['action']=='build':
                self.status.setText(result['reply']);super().start(True);return
            self.history.extend([{'role':'user','content':self.advisor_query},{'role':'assistant','content':result['reply']}])
            self.render_history();self.query.clear();self.save_session();self.status.setText('讨论已保存；可以继续提问，或要求开始构建。')
        except (ValueError,OSError,KeyError) as e:self.status.setText('本地对话失败，可保留输入重试：'+str(e))
        self.update_controls()

    def finished(self,code,status):
        path=self.project/'ai-plan.json' if self.project else None
        result={}
        if code==0 and path and path.is_file():
            try:result=json.loads(path.read_text(encoding='utf-8'))
            except ValueError:pass
        if result.get('task_state'):self.task_state=result['task_state']
        if result.get('assistant_action'):
            self.read_output()
            if self.process:self.process.deleteLater();self.process=None
            self.deadline.stop()
            reply=result['reply']
            if result['assistant_action']=='undo':
                baseline=self.previous_project
                index=next((i for i,p in enumerate(self.preview_paths) if p.parent==baseline),len(self.preview_paths)-1)
                if index<1:reply='没有更早的已完成版本可撤销；当前模型保留。'
                else:
                    target=self.preview_paths[index-1].parent
                    history=list(self.history)
                    self.restore_plan(target/'ai-plan.json')
                    self.builder=None;self.history=history
                    self.versions.setCurrentIndex(index-1)
                    reply='已恢复上一个完成版本作为后续修改基线；已有文件保留。'
            self.history.append({'role':'assistant','content':reply});self.render_history();self.status.setText(reply);self.save_session();self.update_controls();return
        super().finished(code,status)

    def capture_preview(self,project):
        if not project or str(project) in self.seen:return
        report=project/'ai-execution.json'
        if not report.is_file():return
        data=json.loads(report.read_text(encoding='utf-8'))
        if not data.get('success'):return
        paths=sorted(project.glob('check-*.json'),key=lambda p:int(p.stem.split('-')[-1]))
        if not paths:
            saved=project/'model-project.json'
            if saved.is_file():
                steps=json.loads(saved.read_text(encoding='utf-8')).get('steps',[])
                paths=[project/s['preview'] for s in steps if s.get('preview') and (project/s['preview']).is_file()]
        paths=[p for p in paths if 'points' in json.loads(p.read_text(encoding='utf-8'))]
        if not paths:return
        self.seen.add(str(project));self.preview_paths.append(paths[-1])
        self.versions.addItem(f'已完成版本 {len(self.preview_paths)} · {project.name}')
        self.versions.setCurrentIndex(len(self.preview_paths)-1)
        self.save_session()

    def save_session(self):
        super().save_session()
        if self.restoring or not hasattr(self,'preview_paths'):return
        name=os.environ.get('ATOMSK_SESSION_FILE','ai-session.json')
        from pathlib import Path
        if Path(name).name!=name:return
        path=DATA/name
        data=json.loads(path.read_text(encoding='utf-8'))
        data['preview_projects']=[str(p.parent) for p in self.preview_paths]
        data['task_state']=getattr(self,'task_state',{})
        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)

    def show_version(self,index):
        if index<0:return
        try:
            path=self.preview_paths[index];data=json.loads(path.read_text(encoding='utf-8'))
            self.view.load(data)
            self.preview_label.setText(f'版本 {index+1} · {data["count"]:,} 原子\n{path.parent}')
            state_file=path.parent/'structure-state.json'
            if state_file.is_file():
                meta=json.loads(state_file.read_text(encoding='utf-8'))
                self.preview_label.setText(self.preview_label.text()+'\n'+'；'.join(c['id']+' '+','.join(c['elements'])+f" ({c['count']} 原子)" for c in meta['components']))
        except (OSError,ValueError,KeyError) as e:self.preview_label.setText('预览读取失败：'+str(e))

    def start_lammps(self):
        import sys
        from PySide6.QtCore import QProcess,QProcessEnvironment
        self.assembling=True;self.process=QProcess(self)
        env=QProcessEnvironment.systemEnvironment();env.insert('PYTHONIOENCODING','utf-8');env.insert('OMP_NUM_THREADS','2');self.process.setProcessEnvironment(env)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.finished.connect(self.lammps_finished)
        self.process.errorOccurred.connect(lambda error:self.lammps_finished(1,None) if error==QProcess.ProcessError.FailedToStart else None)
        self.process.start(sys.executable,[str(BASE/'lammps_worker.py'),str(self.project),self.builder.steps[-1]['output']])
        self.deadline.start(180000);self.status.setText('Atomsk基础结构已完成，LAMMPS正在处理并校验…');self.update_controls()

    def lammps_finished(self,code,status):
        if not self.assembling:return
        logs=bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace') if self.process else ''
        if self.process:self.process.deleteLater();self.process=None
        self.assembling=False;self.deadline.stop()
        if code:
            self.builder.steps[-1]['status']='failed';self.builder.status.setText('LAMMPS执行失败，基础模型已保留：'+logs[-1000:]);self.auto=False
        else:
            data=json.loads((self.project/'check-998.json').read_text(encoding='utf-8'))
            self.builder.steps[-1].update(output='lammps-result.lmp',preview='check-998.json',summary={k:v for k,v in data.items() if k not in ['points','species','grains']})
            self.owner.current=self.project/'lammps-result.lmp'
            check=json.loads((self.project/'lammps-check.json').read_text(encoding='utf-8'))
            note='注意：最小化已运行，但尚未达到设定力阈值；详见lammps-check.json。' if check.get('force_tolerance_met') is False else ''
            self.builder.status.setText('Atomsk → LAMMPS联合构建完成，结果已检查。'+note)
        self.builder.persist();self.monitor()

    def start_assembly(self):
        import sys
        from PySide6.QtCore import QProcess,QProcessEnvironment
        self.assembling=True;self.process=QProcess(self)
        env=QProcessEnvironment.systemEnvironment();env.insert('PYTHONIOENCODING','utf-8');self.process.setProcessEnvironment(env)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.finished.connect(self.assembly_finished)
        self.process.errorOccurred.connect(lambda error:self.assembly_finished(1,None) if error==QProcess.ProcessError.FailedToStart else None)
        self.process.start(sys.executable,[str(BASE/'incremental_assembly.py'),str(self.project),self.builder.steps[-1]['output']])
        self.status.setText('新增部分已生成：匹配公共盒、定位、合并并检查原结构保留…');self.update_controls()

    def assembly_finished(self,code,status):
        if not self.assembling:return
        logs=bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace') if self.process else ''
        if self.process:self.process.deleteLater();self.process=None
        self.assembling=False
        if code:
            self.builder.steps[-1]['status']='failed';self.builder.status.setText('增量合并失败，旧模型未改动：'+logs[-600:]);self.auto=False
        else:
            data=json.loads((self.project/'check-999.json').read_text(encoding='utf-8'))
            self.builder.steps[-1].update(output='combined.lmp',preview='check-999.json',summary={k:v for k,v in data.items() if k not in ['points','species','grains']})
            self.owner.current=self.project/'combined.lmp'
            self.builder.status.setText('增量合并完成，原有原子坐标与元素已核对。')
        self.builder.persist();self.monitor()

    def stop(self):
        self.assembling=False
        super().stop()

    def start_snapshot(self):
        import sys
        from PySide6.QtCore import QProcess,QProcessEnvironment
        self.assembling=True;self.process=QProcess(self);env=QProcessEnvironment.systemEnvironment();env.insert('PYTHONIOENCODING','utf-8');self.process.setProcessEnvironment(env);self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.finished.connect(self.snapshot_finished)
        self.process.errorOccurred.connect(lambda error:self.snapshot_finished(1,None) if error==QProcess.ProcessError.FailedToStart else None)
        self.process.start(sys.executable,[str(BASE/'structure_state.py'),str(self.project),self.builder.steps[-1]['output']]);self.deadline.start(180000);self.status.setText('保存统一结构状态、原子身份与组件信息…')

    def snapshot_finished(self,code,status):
        if not self.assembling:return
        logs=bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace') if self.process else ''
        if self.process:self.process.deleteLater();self.process=None
        self.assembling=False;self.deadline.stop()
        if code:self.builder.steps[-1]['status']='failed';self.builder.status.setText('结构状态检查失败：'+logs[-1000:]);self.auto=False
        self.builder.persist();self.monitor()

    def monitor(self):
        if getattr(self,'assembling',False):return
        if self.executing and self.builder and not self.builder.busy() and all(s['status']=='done' for s in self.builder.steps) and (self.project/'lammps-job.json').is_file() and not (self.project/'lammps-check.json').is_file():
            self.start_lammps();return
        if self.executing and self.builder and not self.builder.busy() and all(s['status']=='done' for s in self.builder.steps) and (self.project/'incremental.json').is_file() and not (self.project/'assembly-check.json').is_file():
            self.start_assembly();return
        if self.executing and self.builder and not self.builder.busy() and all(s['status']=='done' for s in self.builder.steps) and not (self.project/'structure-state.json').is_file():
            self.start_snapshot();return
        super().monitor()
        if getattr(self,'task_state',{}).get('status')=='interpreted_not_executed' and self.builder and self.builder.project==self.project and not self.executing and not self.builder.busy():
            states=[s['status'] for s in self.builder.steps]
            if states and all(s=='done' for s in states):
                self.task_state['status']='executed';self.task_state['executed_project']=str(self.project);self.save_session()
            elif 'failed' in states:
                self.task_state['status']='execution_failed';self.save_session()
        if hasattr(self,"phase"):self.phase.setText(self.status.text())
        if self.plan and self.plan.get("questions") and hasattr(self,"drawer"):self.drawer.show()
        if hasattr(self,'seen') and self.builder and not self.executing:
            try:self.capture_preview(self.builder.project)
            except (OSError,ValueError,KeyError):pass

    def restore_session(self):
        from pathlib import Path
        try:projects=json.loads((DATA/os.environ.get('ATOMSK_SESSION_FILE','ai-session.json')).read_text(encoding='utf-8')).get('preview_projects',[])
        except (OSError,ValueError):projects=[]
        try:self.task_state=json.loads((DATA/os.environ.get('ATOMSK_SESSION_FILE','ai-session.json')).read_text(encoding='utf-8')).get('task_state',{})
        except (OSError,ValueError):self.task_state={}
        super().restore_session()
        for project in [*[Path(p) for p in projects],self.previous_project,self.project]:
            try:self.capture_preview(project)
            except (OSError,ValueError,KeyError):pass

    def new_chat(self):
        if self.owner.busy():return
        if hasattr(self.view,'dxa'):self.view.dxa.load({})
        self.task_state={};self.submitted_query='';self.owner.current=None
        super().new_chat();self.versions.clear();self.preview_paths=[];self.seen.clear();self.view.points=None;self.view.count=0;self.view.grains=[];self.view.cache.clear();self.view.reset();self.preview_label.setText('新任务，等待生成模型。');self.save_session()
