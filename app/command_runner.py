"""Serial native QProcess executor with per-stage output inspection."""
import json,sys,re
from pathlib import Path
from PySide6.QtCore import QProcess,QTimer,QProcessEnvironment
from PySide6.QtWidgets import QLabel
from command_plan import validate
from paths import BASE
from project_lifecycle import stop_process,validate as owned

class CommandRunner:
    def __init__(self,owner,plan,project):
        self.owner=owner;self.project=owned(project);self.plan=plan;self.steps=validate(plan);self.status=QLabel();self.process=None;self.index=0;self.cancelled=False;self.phase='';self.output='';self.checks=[];self.single_step=False
        self.timer=QTimer(owner);self.timer.setSingleShot(True);self.timer.timeout.connect(self.timeout)
        self.restore_completed()
    def restore_completed(self):
        path=self.project/'command-execution.json'
        if not path.is_file():return
        try:
            previous=json.loads(path.read_text(encoding='utf-8'))['steps']
            for i,s in enumerate(self.steps):
                old=previous[i]
                if old.get('command')!=s['command'] or old.get('status')!='done' or not old.get('artifacts'):break
                if set(old['artifacts'])!={f['name'] for f in s['command']['outputs']}:break
                if any(not (self.project/n).is_file() or [(self.project/n).stat().st_size,(self.project/n).stat().st_mtime_ns]!=stat for n,stat in old['artifacts'].items()):break
                s.update(old);self.index=i+1
            if self.index:self.status.setText(f'已恢复 / 复用 {self.index} 个完成步骤')
        except (ValueError,KeyError,IndexError,OSError):pass
    def busy(self):return self.process is not None
    def persist(self):
        (self.project/'command-execution.json').write_text(json.dumps({'steps':self.steps,'status':self.status.text()},ensure_ascii=False,indent=2),encoding='utf-8')
    def save_as(self):self.persist();self.status.setText('命令工程已保存：'+str(self.project))
    def run_remaining(self):
        # Never reuse stale files as evidence of a successful command.
        for f in self.plan['files']:
            p=self.project/f['name']
            if p.exists() and p.read_text(encoding='ascii')!=f['text']:raise ValueError('辅助文件已经存在且内容不同')
        for c in self.plan['commands'][self.index:]:
            for f in c['outputs']:
                if (self.project/f['name']).exists():raise ValueError('输出已存在，请在新工程运行：'+f['name'])
        for f in self.plan['files']:(self.project/f['name']).write_text(f['text'],encoding='ascii')
        for c in self.plan['commands']:self.expand_options(c['argv'])
        self.cancelled=False;self.next()
    def next(self):
        if self.cancelled:return
        if self.index>=len(self.steps):self.status.setText('全部命令完成并检查输出。');self.persist();return
        s=self.steps[self.index]
        for n in s['command']['inputs']:
            if not (self.project/n).is_file():self.fail('缺少输入 '+n);return
        # Bound repeated expansions before launching the engine.
        import math
        args=self.expand_options(s['command']['argv']);count=4 if '--create' in args else max([x.get('summary',{}).get('count',1) for x in self.steps[:self.index]] or [1])
        for j,a in enumerate(args):
            if a in ['-duplicate','-dup']:
                count*=math.prod(max(1,abs(int(v))) for v in args[j+1:j+4])
        if count>5000000:self.fail('扩胞估算超过自动运行的 500 万原子限制');return
        s['status']='running';self.status.setText(s['title']);self.launch(str(self.owner.engine_path),self.expand_options(s['command']['argv']),'engine')
    def expand_options(self,args):
        from catalog import split_tokens,validate_tokens
        result=[];i=0
        while i<len(args):
            if args[i]=='-options':
                p=self.project/args[i+1];parts=[]
                for line in p.read_text(encoding='ascii').splitlines():parts.extend(split_tokens(line.split('#',1)[0]))
                if '-options' in parts:raise ValueError('辅助选项文件不能递归引用')
                validate_tokens(parts)
                from command_plan import switches
                from command_semantics import check
                known=switches()
                if any(t.startswith('-') and t[1:2].isalpha() and t not in known for t in parts):raise ValueError('选项文件含未知命令')
                if any(t in known and known[t]['id']=='option_velocity' for t in parts):raise ValueError('本机 velocity 未通过测试')
                check(parts,known,{f['name'] for f in self.plan['files']});result.extend(parts);i+=2
            else:result.append(args[i]);i+=1
        return result
    def launch(self,program,args,phase):
        self.phase=phase;self.output='';p=QProcess(self.owner);self.process=p;p.setWorkingDirectory(str(self.project));p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        env=QProcessEnvironment.systemEnvironment();env.insert('PYTHONIOENCODING','utf-8');p.setProcessEnvironment(env)
        p.readyReadStandardOutput.connect(self.read);p.finished.connect(self.finished);p.errorOccurred.connect(self.error)
        p.started.connect(p.closeWriteChannel);p.start(program,args);self.timer.start(180000)
    def read(self):
        if self.process:self.output+=bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace')
    def error(self,e):
        if e==QProcess.ProcessError.FailedToStart:self.finished(-1,QProcess.ExitStatus.CrashExit)
    def fail(self,message):
        self.steps[self.index]['status']='failed';self.status.setText(message);self.persist()
    def finished(self,code,exitstatus):
        if not self.process:return
        self.read();self.timer.stop();self.process.deleteLater();self.process=None
        (self.project/f'command-{self.index}-{self.phase}.log').write_text(self.output,encoding='utf-8')
        if self.cancelled:return
        if code or exitstatus==QProcess.ExitStatus.CrashExit or re.search(r'\bERROR\b|X!X|FATAL',self.output,re.I):self.fail('引擎或结果检查失败，见日志');return
        s=self.steps[self.index]
        try:
            if self.phase=='engine':
                self.checks=[]
                for f in s['command']['outputs']:
                    p=self.project/f['name']
                    if not p.is_file() or not p.stat().st_size:raise ValueError('缺少/空输出 '+f['name'])
                    if f['kind']=='structure':self.checks.append(f)
                s['warnings']=bool(re.search(r'WARNINGS?\b|/!\\',self.output,re.I))
            else:
                f=self.checks.pop(0);summary=json.loads((self.project/f'check-{self.index}.json').read_text())
                if f['atoms'] and summary['count']!=f['atoms']:raise ValueError('原子数与方案不一致')
                if summary['count']>5000000:raise ValueError('超过当前自动预览原子上限')
                s['summary']={k:v for k,v in summary.items() if k not in ['points','species','grains']};self.owner.current=self.project/f['name']
            if self.checks:
                self.launch(sys.executable,[str(BASE/'preview.py'),str(self.project/self.checks[0]['name']),str(self.project/f'check-{self.index}.json')],'check');return
            s['artifacts']={f['name']:[(self.project/f['name']).stat().st_size,(self.project/f['name']).stat().st_mtime_ns] for f in s['command']['outputs']}
            s['status']='done';self.index+=1;self.persist()
            if self.single_step:self.status.setText('本步骤完成，可继续下一步');return
            self.next()
        except (ValueError,KeyError,OSError) as e:self.fail(str(e))
    def timeout(self):self.stop();self.status.setText('命令超时，已停止');self.persist()
    def stop(self):
        self.cancelled=True;self.timer.stop();stop_process(self.process);self.process=None
        if self.index<len(self.steps):self.steps[self.index]['status']='cancelled'
        self.status.setText('已停止命令流程');self.persist()
