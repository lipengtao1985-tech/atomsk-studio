import json,sys
from PySide6.QtCore import QProcess,QTimer,QProcessEnvironment
from PySide6.QtWidgets import QLabel
from paths import BASE
from tool_planner import validate
from project_lifecycle import validate as owned,stop_process

class ToolRunner:
    def __init__(self,owner,plan,project):
        self.owner=owner;self.plan=plan;self.project=owned(project);self.steps=validate(plan);self.status=QLabel();self.process=None;self.single_step=False;self.logs=''
        self.timer=QTimer(owner);self.timer.setSingleShot(True);self.timer.timeout.connect(self.stop)
    def busy(self):return self.process is not None
    def persist(self):
        (self.project/'command-execution.json').write_text(json.dumps({'steps':self.steps},ensure_ascii=False,indent=2),encoding='utf-8')
    def run_remaining(self):
        if self.single_step:raise ValueError('统一结构编辑作为完整事务执行，请选择“运行剩余步骤”')
        if (self.project/'structure-state.json').exists():raise ValueError('此版本已完成，不能原地重写；请发送新的修改要求')
        self.process=QProcess(self.owner);env=QProcessEnvironment.systemEnvironment();env.insert('PYTHONIOENCODING','utf-8');self.process.setProcessEnvironment(env);self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.finished.connect(self.finished);self.process.errorOccurred.connect(self.failed_start)
        self.process.readyReadStandardOutput.connect(self.read_output)
        self.steps[0]['status']='running';self.status.setText('按统一结构执行工具流程并逐步校验…');self.persist();self.timer.start(600000)
        self.process.start(sys.executable,[str(BASE/'tool_worker.py'),str(self.project)])
    def failed_start(self,error):
        if error==QProcess.ProcessError.FailedToStart:self.finished(1,None)
    def read_output(self):
        if self.process:
            chunk=bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace');self.logs+=chunk
            lines=chunk.strip().splitlines()
            if lines:self.status.setText(lines[-1][:500])
    def finished(self,code,status):
        if self.process is None:return
        self.read_output();self.process.deleteLater();self.process=None;self.timer.stop()
        (self.project/'tool-engine.log').write_text(self.logs,encoding='utf-8')
        try:
            if code:raise ValueError(self.logs[-1500:])
            self.steps=json.loads((self.project/'tool-result.json').read_text(encoding='utf-8'))['steps'];self.owner.commands.steps=self.steps
            self.owner.current=self.project/self.steps[-1]['output'];acceptance=json.loads((self.project/'acceptance.json').read_text(encoding='utf-8'))
            if not acceptance['passed']:raise ValueError('需求验收未通过')
            pending=len(acceptance.get('manual_review',[]))
            self.status.setText(f'执行与可验证需求检查通过；另有 {pending} 项科学/语义要求需核对。')
        except Exception as error:
            checkpoint=self.project/'execution-checkpoint.json'
            completed=-1
            if checkpoint.is_file():
                try:completed=json.loads(checkpoint.read_text(encoding='utf-8'))['completed_step']
                except (ValueError,KeyError):pass
            failed_index=min(completed+1,len(self.steps)-1)
            for i,step in enumerate(self.steps):
                step['status']='done' if i<failed_index else 'failed' if i==failed_index else 'pending'
                if i<failed_index:step['output']=f'tool-{i}.lmp'
            self.status.setText(str(error)+'；已保存执行检查点，上一正式版本不变。')
        self.persist()
    def stop(self):
        self.timer.stop()
        if self.process:stop_process(self.process);self.process=None
        self.steps[-1]['status']='cancelled';self.status.setText('已取消，上一版结构保留');self.persist()
