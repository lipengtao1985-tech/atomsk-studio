from paths import DATA
import json,sys,time,os
from pathlib import Path
from PySide6.QtCore import QProcess,QTimer,QProcessEnvironment
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QPushButton,QPlainTextEdit,QTreeWidget,QTreeWidgetItem,QSplitter,QMessageBox,QCheckBox,QTabWidget
from paths import BASE
from ai_planner import validate_plan,normalize_inactive
from project_lifecycle import stop_process,validate

class AIPanel(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.process=None;self.project=None;self.plan=None;self.builder=None;self.auto=False;self.executing=False;self.logs='';self.history=[];self.last_plan=None;self.previous_project=None;self.restoring=False;self.requirements_state=None;self.repair_attempt=0;self.retry_epoch=0
        layout=QVBoxLayout(self);title=QLabel('AI 建模助手');title.setStyleSheet('font-size:20px;font-weight:bold;color:#185abd');layout.addWidget(title)
        note=QLabel('使用本机 Ollama 进行规划；需要先安装并选择可用模型。软件校验方案后执行建模。源码预览版不包含 ZCode。');note.setWordWrap(True);layout.addWidget(note)
        self.conversation=QPlainTextEdit();self.conversation.setReadOnly(True);self.conversation.setMaximumHeight(85);self.conversation.setPlaceholderText('连续对话记录：可以补充尺寸、修改元素，或根据运行结果修订方案。');layout.addWidget(self.conversation)
        self.query=QPlainTextEdit();self.query.setPlaceholderText('例如：构建 Cu FCC 单晶，a=3.615 Å，重复 8×8×8，保留完整块体，不删除原子，输出 LAMMPS 和 CFG。');self.query.setMaximumHeight(90);layout.addWidget(self.query)
        row=QHBoxLayout();layout.addLayout(row);self.model=QComboBox();self.model.addItems(['gpt-oss:20b','gpt-oss:20b-fast','gpt-oss:20b-short','qwen3.5:9b','qwen3.5:4b','qwen3:8b']);row.addWidget(self.model)
        self.new_chat_button=QPushButton('新对话');self.new_chat_button.clicked.connect(self.new_chat);row.addWidget(self.new_chat_button)
        self.plan_button=QPushButton('发送 / 修订方案');self.plan_button.clicked.connect(lambda:self.start(False));row.addWidget(self.plan_button)
        self.auto_button=QPushButton('修订并运行');self.auto_button.clicked.connect(lambda:self.start(True));row.addWidget(self.auto_button)
        self.execute_button=QPushButton('执行当前方案');self.execute_button.clicked.connect(self.execute);row.addWidget(self.execute_button)
        self.stop_button=QPushButton('停止');self.stop_button.clicked.connect(self.stop);row.addWidget(self.stop_button)
        self.retry_box=QCheckBox('自动查手册纠错（当前模型，最多4轮；旧流程最多3次）');self.retry_box.setChecked(True);layout.addWidget(self.retry_box)
        self.allow_assumptions=QCheckBox('自动构建时采用已列明的默认值 / 示例参数（待补充问题仍会暂停）');self.allow_assumptions.setChecked(True);layout.addWidget(self.allow_assumptions)
        from requirement_ui import RequirementDiscussion
        self.plan_tabs=QTabWidget();layout.addWidget(self.plan_tabs,1);self.discussion=RequirementDiscussion(self);self.plan_tabs.addTab(self.discussion,'需求与界面讨论');body=QSplitter();self.plan_tabs.addTab(body,'命令方案');self.tree=QTreeWidget();self.tree.setHeaderLabels(['构建步骤 / 参数','方案值']);body.addWidget(self.tree)
        self.details=QPlainTextEdit();self.details.setReadOnly(True);body.addWidget(self.details);body.setSizes([700,550])
        self.status=QLabel('就绪 · Ollama 使用 localhost:11434');self.status.setWordWrap(True);layout.addWidget(self.status)
        row=QHBoxLayout();layout.addLayout(row);b=QPushButton('在建模工作台查看 / 调整');b.clicked.connect(self.show_builder);row.addWidget(b)
        b=QPushButton('查看使用规则与来源');b.clicked.connect(self.show_knowledge);row.addWidget(b);row.addStretch()
        self.timer=QTimer(self);self.timer.timeout.connect(self.monitor);self.timer.start(300)
        self.deadline=QTimer(self);self.deadline.setSingleShot(True);self.deadline.timeout.connect(self.timed_out);self.update_controls()
        self.query.textChanged.connect(self.invalidate_plan)
        self.model.currentTextChanged.connect(self.invalidate_plan)
    def render_history(self):
        self.conversation.setPlainText('\n\n'.join(('我：' if m['role']=='user' else '助手：')+m['content'] for m in self.history))
        self.conversation.verticalScrollBar().setValue(self.conversation.verticalScrollBar().maximum())
    def save_conversation(self):
        if self.project:(self.project/'ai-conversation.json').write_text(json.dumps(self.history,ensure_ascii=False,indent=2),encoding='utf-8')
        self.save_session()
    def save_session(self):
        if self.restoring:return
        filename=os.environ.get('ATOMSK_SESSION_FILE','ai-session.json')
        if Path(filename).name!=filename:return
        path=DATA/filename;tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps({'project':str(self.project) if self.project else None,'previous_project':str(self.previous_project) if self.previous_project else None,'history':self.history,'last_plan':self.last_plan,'draft':self.query.toPlainText(),'requirements_state':self.requirements_state,'interface_choices':self.discussion.snapshot(),'backend':self.model.currentText()},ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)
    def restore_session(self):
        path=DATA/os.environ.get('ATOMSK_SESSION_FILE','ai-session.json')
        if not path.is_file():return
        self.restoring=True
        try:
            state=json.loads(path.read_text(encoding='utf-8'));self.model.setCurrentText(state.get('backend','qwen3.5:9b'));root=validate(state['project']) if state.get('project') else None
            if root and (root/'ai-plan.json').is_file():self.restore_plan(root/'ai-plan.json')
            else:
                self.project=root;self.last_plan=state.get('last_plan');self.plan=None
                if self.last_plan:validate_plan(self.last_plan)
            if state.get('last_plan'):validate_plan(state['last_plan']);self.last_plan=state['last_plan']
            self.previous_project=Path(state['previous_project']) if state.get('previous_project') else root
            if root and (root/'ai-execution.json').is_file() and json.loads((root/'ai-execution.json').read_text(encoding='utf-8')).get('success'):
                self.previous_project=root
            self.requirements_state=state.get('requirements_state');self.discussion.render(self.requirements_state,state.get('interface_choices',[]))
            self.history=state.get('history',[]);self.render_history();self.query.blockSignals(True);self.query.setPlainText(state.get('draft',''));self.query.blockSignals(False)
            if (self.plan is None or not self.plan.get('commands')) and self.last_plan and self.last_plan.get('route') in ['commands','tools'] and self.previous_project and (self.previous_project/'ai-plan.json').is_file():
                self.owner.commands.load_plan(self.last_plan,self.previous_project);self.builder=self.owner.commands.runner
            self.model.setCurrentText(state.get('backend',self.model.currentText()))
            self.status.setText('已恢复上次对话和工程；可以直接继续修改。');self.update_controls()
        except (ValueError,TypeError,KeyError,OSError):self.status.setText('上次会话未能完整恢复，可通过打开项目继续。')
        finally:self.restoring=False
    def new_chat(self):
        if self.owner.busy():return
        self.retry_epoch+=1;self.auto=False;self.repair_attempt=0
        self.history=[];self.last_plan=None;self.plan=None;self.builder=None;self.project=None;self.query.clear();self.tree.clear();self.details.clear();self.render_history();self.previous_project=None;self.requirements_state=None;self.discussion.render(None);self.status.setText('新对话；此前工程文件保留。');self.update_controls();self.save_session()
    def invalidate_plan(self,*_):
        if self.process is None and self.plan is not None:
            self.status.setText('已保留当前方案；发送后根据新意见修订。');self.update_controls()
        self.save_session()
    def busy(self):return self.process is not None or (self.executing and self.builder is not None and self.builder.busy())
    def update_controls(self):
        busy=self.busy() or self.executing
        self.plan_button.setEnabled(not busy);self.auto_button.setEnabled(not busy);self.query.setReadOnly(busy);self.model.setEnabled(not busy);self.new_chat_button.setEnabled(not busy)
        self.execute_button.setEnabled(not busy and self.plan is not None and not self.plan['questions'] and self.discussion.choices_match(self.plan));self.stop_button.setEnabled(busy)
    def start(self,auto=False,action='discuss',interface_decisions=None,_repair=False):
        if self.owner.busy():self.status.setText('请先完成或停止当前任务。');return
        if not _repair:self.repair_attempt=0;self.retry_epoch+=1
        query=getattr(self,'submitted_query','') if _repair else self.query.toPlainText().strip()
        if not query or len(query)>6000:self.status.setText('请输入 1—6000 字符的建模需求。');return
        previous=(self.plan if self.plan and self.plan.get('commands') else self.last_plan or self.plan);self.last_plan=previous
        candidate=self.builder.project if self.builder else self.project
        if candidate and (candidate/'ai-execution.json').is_file():
            if json.loads((candidate/'ai-execution.json').read_text(encoding='utf-8')).get('success'):self.previous_project=candidate
        runner=self.builder or (self.owner.commands.runner if self.owner.commands.project==self.project else None)
        feedback=[{'title':s['title'],'status':s['status'],'summary':s.get('summary')} for s in runner.steps] if runner else []
        if runner:
            for i,item in enumerate(feedback):
                if item['status'] in ['failed','cancelled']:
                    log=runner.project/f'command-{i}-engine.log'
                    item['error']=log.read_text(encoding='utf-8',errors='replace')[-2000:] if log.is_file() else runner.status.text()
        if not _repair:
            self.submitted_query=query
            self.history.append({'role':'user','content':query})
            self.query.blockSignals(True);self.query.clear();self.query.blockSignals(False)
        self.render_history()
        self.project=self.owner.directory();self.plan=None;self.executing=False;self.auto=auto;self.logs='';self.tree.clear();self.details.clear()
        self.save_conversation()
        path=self.project/'ai-task.json';path.write_text(json.dumps({'query':query,'task_state':getattr(self,'task_state',{}),'model':self.model.currentText(),'conversation':self.history[-12:],'previous_plan':previous,'execution_feedback':feedback,'previous_project':str(self.previous_project) if self.previous_project else None,'previous_requirements':self.requirements_state['analysis'] if self.requirements_state else None,'confirmed_constraints':(self.requirements_state or {}).get('confirmed_constraints',{}),'action':action,'interface_decisions':interface_decisions or []},ensure_ascii=False,indent=2),encoding='utf-8')
        task_payload=json.loads(path.read_text(encoding='utf-8'));task_payload['auto_repair']=self.retry_box.isChecked();path.write_text(json.dumps(task_payload,ensure_ascii=False,indent=2),encoding='utf-8')
        self.process=QProcess(self);proc=self.process;proc.setWorkingDirectory(str(self.project));env=QProcessEnvironment.systemEnvironment();env.insert('PYTHONIOENCODING','utf-8');proc.setProcessEnvironment(env);proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.readyReadStandardOutput.connect(self.read_output);proc.finished.connect(self.finished);proc.errorOccurred.connect(self.failed_start)
        proc.start(sys.executable,[str(BASE/getattr(self,'planner_script','command_plan.py')),str(path)]);self.deadline.start(1500000 if self.model.currentText()=='ZCode' else 2400000 if self.model.currentText().startswith('gpt-oss:') else 720000);self.status.setText('正在通过 '+self.model.currentText()+' 规划…');self.update_controls()
    def read_output(self):
        if self.process:
            text=bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace');self.logs+=text;self.details.insertPlainText(text)
    def failed_start(self,error):
        if error==QProcess.ProcessError.FailedToStart:
            self.status.setText('规划进程无法启动：'+self.process.errorString());self.process.deleteLater();self.process=None;self.deadline.stop();self.update_controls()
    def finished(self,code,status):
        if self.process is None:return
        self.read_output();self.process.deleteLater();self.process=None;self.deadline.stop()
        (self.project/'ai-planner.log').write_text(self.logs,encoding='utf-8')
        if code:
            self.history.append({'role':'assistant','content':'本次修订未通过校验，上一版工作已保留。'+self.logs[-1500:]});self.render_history();self.save_conversation();self.status.setText('本次修订未通过，之前的方案和模型保留；可以继续说明修改意见。');self.update_controls();return
        try:
            result=json.loads((self.project/'ai-plan.json').read_text(encoding='utf-8'));self.plan=result['plan'];steps=validate_plan(self.plan)
            self.requirements_state=result.get('requirements');self.discussion.render(self.requirements_state,self.plan.get('interface_decisions',[]));self.plan_tabs.setCurrentIndex(0 if self.requirements_state else 1)
            if self.plan.get('route')!='commands' or self.plan.get('commands'):self.builder=None;self.last_plan=self.plan
            self.history.append({'role':'assistant','content':self.plan['summary']+'\n待补充：'+'；'.join(self.plan['questions'])});self.render_history();self.save_conversation()
            visible={'route':self.plan['route'],'steps':{s['key']:dict(s['params']) for s in steps}};normalize_inactive(visible)
            for i,s in enumerate(steps):
                top=QTreeWidgetItem(self.tree,[f'{i+1}. {s["title"]}',''])
                for f in s['fields']:
                    if f['key'] in visible['steps'][s['key']]:QTreeWidgetItem(top,[f['label'],str(s['params'][f['key']])])
            self.tree.expandToDepth(0);self.tree.resizeColumnToContents(0)
            text=self.plan['summary']+'\n\n实际执行步骤（按左侧命令顺序）：\n'+'\n'.join(s['title']+'：'+s['description'] for s in steps)
            if self.plan['assumptions']:text+='\n\nAI 提出的待核实项（可能包含不适用参数，不代表软件保证）：\n'+'\n'.join(self.plan['assumptions'])
            defaults=(result.get('requirements') or {}).get('assumptions',[])
            if defaults:text+='\n\n本软件采用的明确默认项：\n'+'\n'.join(defaults)
            if self.plan['questions']:text+='\n\n需要补充：\n'+'\n'.join(self.plan['questions'])
            if self.plan.get('contract'):text+='\n\n需求验收清单：\n'+'\n'.join(('自动验收：' if q['kind']=='operation' else '需核对：')+q['quote'] for q in self.plan['contract'])
            text+='\n\n已通过字段和参数检查；这不代替物理正确性验证。';self.details.setPlainText(text)
            self.status.setText(('已复用 '+str(result.get('reuse',{}).get('steps',0))+' 个完成步骤。')+'方案已生成。'+('请补充需求后重新规划。' if self.plan['questions'] else '可检查左侧参数并执行。'))
            self.update_controls()
            if self.auto and not self.plan['questions'] and (not self.plan['assumptions'] or self.allow_assumptions.isChecked()):self.execute()
            elif self.auto:self.status.setText('方案包含假设或待补充信息，已保留方案；请检查后执行或补充需求。')
        except (ValueError,KeyError,TypeError,OSError) as e:self.plan=None;self.status.setText('方案校验失败：'+str(e));self.update_controls()
    def execute(self):
        if self.owner.busy() or self.executing or not self.plan:return
        try:
            steps=validate_plan(self.plan)
            if not self.discussion.choices_match(self.plan):raise ValueError('界面选择已改变，请先重新规划')
            if self.plan['route'] in ['commands','tools']:
                if self.plan['questions']:raise ValueError('请先补充需求')
                from command_runner import CommandRunner
                if self.plan['route']=='tools':
                    from tool_runner import ToolRunner as CommandRunner
                self.builder=CommandRunner(self.owner,self.plan,self.project);self.owner.commands.load_plan(self.plan,self.project,self.builder);self.builder.run_remaining();self.executing=True;self.owner.workspaces.setCurrentWidget(self if getattr(self,"inline_execution",False) else self.owner.commands);self.update_controls();return
            if self.plan['questions']:raise ValueError('请先补充方案中的问题并重新规划。')
            route=self.plan['route'];builder=self.owner.quick if route=='five_step' else self.owner.wizard
            if not builder.apply_parameters():raise ValueError('当前工作台参数尚有错误，请先修正。')
            builder.begin_model(route,project=self.project);builder.steps=steps;builder.ai_atom_limit=5000000;builder.refresh_steps(0);builder.persist();self.builder=builder
            self.owner.build_stack.setCurrentWidget(builder);builder.run_remaining();self.executing=True;self.status.setText('开始按方案构建；可在建模工作台查看每一步。');self.monitor();self.update_controls()
        except (ValueError,KeyError,TypeError,OSError) as e:self.status.setText('不能执行：'+str(e));self.update_controls()
    def monitor(self):
        if not self.executing or self.builder is None:return
        b=self.builder
        if b.busy():
            done=sum(s['status']=='done' for s in b.steps);self.status.setText(f'已完成 {done}/{len(b.steps)} 步 · '+b.status.text());return
        self.executing=False
        success=bool(b.steps) and all(s['status']=='done' for s in b.steps)
        if success and (b.project/'execution-repair.json').exists() and (b.project/'tool-job.json').exists():
            self.plan=json.loads((b.project/'tool-job.json').read_text(encoding='utf-8'))['plan'];self.last_plan=self.plan
        report={'success':success,'project':str(b.project),'status':b.status.text(),'steps':[{'key':s['key'],'status':s['status'],'output':s.get('output'),'summary':s.get('summary')} for s in b.steps]}
        if b.project:(b.project/'ai-execution.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        self.status.setText(('构建完成。' if success else '构建停止或失败。')+b.status.text());self.update_controls()
        self.history.append({'role':'assistant','content':('结构构建与执行器检查完成，仍需核对科学要求。' if success else '执行反馈：'+b.status.text())})
        self.render_history();self.save_conversation()
        failed=any(s['status']=='failed' for s in b.steps)
        if failed and (b.project/'execution-repair.json').exists():
            # The tool worker has already attempted a bounded local repair.
            # Do not discard its checkpoint and regenerate the entire task.
            return
        if failed and self.auto and self.repair_attempt>=3:
            self.status.setText('已尝试 3 次自动修正仍未通过；模型和错误记录已保留，请补充意见后继续。')
        if failed and self.auto and self.retry_box.isChecked() and self.repair_attempt<3:
            self.repair_attempt+=1;epoch=self.retry_epoch
            self.status.setText(f'{self.model.currentText()} 正在依据执行与需求验收证据修正，第 {self.repair_attempt}/3 次；已完成模型保留。')
            def retry():
                if epoch!=self.retry_epoch or not self.auto:return
                decisions=self.plan.get('interface_decisions',[]) if self.plan else []
                self.start(True,action='resolve_interfaces' if decisions else 'discuss',interface_decisions=decisions,_repair=True)
            QTimer.singleShot(0,retry)

    def stop(self):
        self.retry_epoch+=1;self.auto=False
        if self.process:stop_process(self.process);self.process=None;self.deadline.stop();self.status.setText('已停止规划请求。')
        if self.executing and self.builder:self.builder.stop()
        self.update_controls()
    def timed_out(self):self.stop();self.status.setText('规划达到时间上限，已停止；原始需求与已保存草稿保留，已有模型未改动。')
    def reset_project(self,root):
        if self.project and self.project.resolve()==root:
            self.stop();self.executing=False;self.project=None;self.plan=None;self.last_plan=None;self.history=[];self.render_history();self.builder=None;self.tree.clear();self.details.clear();self.previous_project=None;self.requirements_state=None;self.discussion.render(None);self.status.setText('项目已结束。');self.update_controls();self.save_session()
    def show_builder(self):
        if self.owner.busy():
            if self.builder and getattr(self.builder,'plan',{}).get('route') in ['commands','tools']:self.owner.workspaces.setCurrentWidget(self.owner.commands);return
            if self.builder:self.owner.workspaces.setCurrentWidget(self.builder)
            return
        if self.plan is not None and self.plan.get('route')=='commands' and not self.plan.get('commands'):
            if self.builder:self.owner.workspaces.setCurrentWidget(self.owner.commands)
            else:self.status.setText('当前正在补充参数；尚无可执行方案。')
            return
        if self.plan is not None and self.plan.get('route') in ['commands','tools']:
            if self.owner.commands.runner is not self.builder or self.owner.commands.project!=self.project:self.owner.commands.load_plan(self.plan,self.project,self.builder)
            self.builder=self.owner.commands.runner;self.owner.workspaces.setCurrentWidget(self.owner.commands);return
        if self.builder is None and self.plan is not None:
            try:
                steps=validate_plan(self.plan);route=self.plan['route'];b=self.owner.quick if route=='five_step' else self.owner.wizard
                if not b.apply_parameters():return
                b.begin_model(route,project=self.project);b.steps=steps;b.refresh_steps(0);b.persist();self.builder=b;self.plan=None
                self.status.setText('方案已载入手动工作台，请调整参数并执行；AI 原始方案仍保存在项目中。');self.update_controls()
            except (ValueError,KeyError,TypeError,OSError) as e:self.status.setText('不能载入：'+str(e));return
        if self.builder:
            if getattr(self.builder,'plan',{}).get('route') in ['commands','tools']:self.owner.workspaces.setCurrentWidget(self.owner.commands)
            else:self.owner.workspaces.setCurrentWidget(self.builder)
    def show_knowledge(self):
        from command_plan import RULES
        text=RULES
        audit=BASE/'command-audit.json'
        if audit.is_file():text+='\n\n本机逐项测试报告（代表性样例，不等于所有组合）：\n'+json.dumps(json.loads(audit.read_text(encoding='utf-8'))['counts'],ensure_ascii=False)+'\n'+str(audit)
        if self.project and (self.project/'ai-knowledge.json').exists():
            d=json.loads((self.project/'ai-knowledge.json').read_text(encoding='utf-8'));text+='\n本次引用资料：\n'+'\n'.join(x['url'] for x in d['sources'])
        self.details.setPlainText(text)
    def restore_plan(self,path):
        result=json.loads(Path(path).read_text(encoding='utf-8'));plan=result['plan'];steps=validate_plan(plan)
        self.requirements_state=result.get('requirements');self.discussion.render(self.requirements_state,plan.get('interface_decisions',[]))
        try:project=validate(Path(path).parent)
        except (ValueError,OSError,KeyError):
            project=self.owner.directory();(project/'ai-plan.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        self.plan=None;self.query.clear();self.project=project;self.builder=None;self.executing=False;self.auto=False;self.plan=plan;self.last_plan=plan;self.tree.clear()
        chatfile=project/'ai-conversation.json'
        self.history=json.loads(chatfile.read_text(encoding='utf-8')) if chatfile.is_file() else [];self.render_history()
        taskfile=project/'ai-task.json'
        if taskfile.is_file():
            try:
                query=json.loads(taskfile.read_text(encoding='utf-8')).get('query','')
                if isinstance(query,str) and len(query)<=6000:self.submitted_query=query
            except (ValueError,OSError):pass
        if result.get('model') in ['gpt-oss:20b','gpt-oss:20b-fast','gpt-oss:20b-short','qwen3:8b','qwen3.5:4b','qwen3.5:9b','ZCode']:
            self.model.blockSignals(True);self.model.setCurrentText(result['model']);self.model.blockSignals(False)
        visible={'route':plan['route'],'steps':{s['key']:dict(s['params']) for s in steps}};normalize_inactive(visible)
        for i,s in enumerate(steps):
            top=QTreeWidgetItem(self.tree,[f'{i+1}. {s["title"]}',''])
            for f in s['fields']:
                if f['key'] in visible['steps'][s['key']]:QTreeWidgetItem(top,[f['label'],str(s['params'][f['key']])])
        self.tree.expandToDepth(0);self.tree.resizeColumnToContents(0);self.details.setPlainText(plan['summary']+'\n\n待核实项：\n'+'\n'.join(plan['assumptions'])+'\n\n待补充问题：\n'+'\n'.join(plan['questions']));self.previous_project=project;self.status.setText('已恢复保存的方案，请检查参数后执行，或载入工作台手动调整。');self.update_controls();self.save_session()
