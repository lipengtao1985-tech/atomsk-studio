from paths import DATA
"""Full Atomsk command composition and execution, without a shell."""
import json, re, shutil, subprocess, time, html
from pathlib import Path
from PySide6.QtCore import Qt,QUrl,QProcess,QTimer,Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QWidget,QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QPushButton,QComboBox,QSplitter,QTreeWidget,QTreeWidgetItem,QTextBrowser,QPlainTextEdit,QTableWidget,QTableWidgetItem,QHeaderView,QDialogButtonBox,QFileDialog,QMessageBox,QSpinBox,QTabWidget,QListWidget,QCheckBox)
from catalog import BASE,DOC,load,validate_tokens,split_tokens
from project_lifecycle import mark

def button(text,fn,layout):
    b=QPushButton(text);b.clicked.connect(fn);layout.addWidget(b);return b

def template_fields(syntax):
    """Optional groups are separate, blank argument fragments, never silently sent."""
    syntax=syntax.removeprefix('atomsk').strip()
    if syntax.startswith('< script.ats'):return []
    parts=re.findall(r'\[[^\]]*\]|<[^>]*>|\S+',syntax)
    result=[]
    for p in parts:
        if p=='[options]':continue
        optional=p.startswith('[') and p.endswith(']')
        literal=not optional and not re.search(r'[<>]|\.\.\.|\(|\)',p)
        result.append((p,p if literal else '',optional))
    return result

class Arguments(QDialog):
    def __init__(self,entry,parent,existing=None):
        super().__init__(parent);self.entry=entry;self.setWindowTitle(entry['label']+' · 参数');self.resize(820,620)
        lay=QVBoxLayout(self);lay.addWidget(QLabel('选择语法后逐项填写。可选项留空；多值字段用空格分开，含空格路径使用双引号。'))
        self.variant=QComboBox();self.variant.addItems(entry['syntax'] or ['']);lay.addWidget(self.variant)
        self.table=QTableWidget(0,2);self.table.setHorizontalHeaderLabels(['参数 / 语法提示','值（可包含多个参数）']);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);lay.addWidget(self.table,1)
        bar=QHBoxLayout();lay.addLayout(bar);button('添加参数行',lambda:self.row('附加参数','',False),bar);button('删除选中行',self.remove,bar);button('填入文件路径',self.file,bar)
        hint=QLabel('参数顺序与官方语法一致。复杂重复参数可增加行；输入文件、列表及其依赖文件应位于运行目录。');hint.setWordWrap(True);lay.addWidget(hint)
        self.error=QLabel();self.error.setStyleSheet('color:#a4262c');lay.addWidget(self.error)
        actions=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);actions.accepted.connect(self.accept_checked);actions.rejected.connect(self.reject);lay.addWidget(actions)
        self.variant.currentIndexChanged.connect(self.fill)
        self.fill()
        if existing is not None:
            self.table.setRowCount(0)
            for token in existing:self.row('参数','"'+token+'"' if any(c.isspace() for c in token) else token,False)
    def row(self,label,value,optional):
        r=self.table.rowCount();self.table.insertRow(r);item=QTableWidgetItem(('可选：' if optional else '')+label);item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable);self.table.setItem(r,0,item);self.table.setItem(r,1,QTableWidgetItem(value))
        choices=[]
        simple=label.strip('[]<>')
        if '|' in simple and not re.search(r'\s|[<>\[\]]',simple):choices=simple.split('|')
        if simple in ('lattice','structure'):choices=['sc','bcc','fcc','L12','fluorite','diamond','zincblende','rocksalt','perovskite','A15','C15','st','bct','fct','hcp','wurtzite','graphite','BN','C14','C36']
        if choices:
            combo=QComboBox();combo.setEditable(True);combo.addItems(['']+choices);combo.setCurrentText(value);self.table.setCellWidget(r,1,combo)
    def fill(self):
        self.table.setRowCount(0)
        for p,v,o in template_fields(self.variant.currentText()):self.row(p,v,o)
    def remove(self):
        for r in sorted({x.row() for x in self.table.selectedIndexes()},reverse=True):self.table.removeRow(r)
    def file(self):
        path,_=QFileDialog.getOpenFileName(self,'选择文件',self.parent().cwd.text())
        if path:
            r=max(0,self.table.currentRow())
            if not self.table.rowCount():self.row('文件','',False)
            try:path=str(Path(path).relative_to(Path(self.parent().cwd.text())))
            except ValueError:pass
            self.table.removeCellWidget(r,1);self.table.setItem(r,1,QTableWidgetItem('"'+path+'"'))
    def accept_checked(self):
        try:
            tokens=[]
            for r in range(self.table.rowCount()):
                widget=self.table.cellWidget(r,1)
                value=(widget.currentText() if widget else self.table.item(r,1).text()).strip();label=self.table.item(r,0).text()
                if not value and not label.startswith('可选：'):raise ValueError('请填写必需参数：'+label)
                tokens.extend(split_tokens(value))
            self.tokens=validate_tokens(tokens);self.accept()
        except ValueError as e:self.error.setText(str(e))

class FullWorkspace(QWidget):
    activity=Signal(bool)
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.entries=load()['entries'];self.byid={e['id']:e for e in self.entries};self.steps=[];self.process=None;self.job_dir=None;self.output='';self.cancelled=False;self.timed_out=False
        layout=QVBoxLayout(self)
        top=QHBoxLayout();layout.addLayout(top);self.search=QLineEdit();self.search.setPlaceholderText('搜索中文功能、命令、格式或参数…');top.addWidget(self.search,1)
        self.count=QLabel(f"{len(self.entries)} 个目录条目 · Atomsk Beta 0.13.1");top.addWidget(self.count)
        split=QSplitter();layout.addWidget(split,1);self.tree=QTreeWidget();self.tree.setHeaderLabel('完整功能目录');self.tree.setMinimumWidth(220);split.addWidget(self.tree)
        self.groups={}
        for kind in ['模式','选项','设置','格式','参考']:
            group=QTreeWidgetItem([kind]);self.tree.addTopLevelItem(group);self.groups[kind]=group
            for e in self.entries:
                if e['kind']!=kind:continue
                item=QTreeWidgetItem([e['label']]);item.setData(0,Qt.ItemDataRole.UserRole,e['id']);item.setToolTip(0,'\n'.join(e['syntax']) or e['title']);group.addChild(item)
        self.tree.expandToDepth(0)
        mid=QWidget();ml=QVBoxLayout(mid);split.addWidget(mid)
        self.heading=QLabel('从左侧选择功能');self.heading.setStyleSheet('font-size:19px;color:#185abd;font-weight:bold');ml.addWidget(self.heading)
        actions=QHBoxLayout();ml.addLayout(actions);self.add_button=button('配置并加入流程',self.add_entry,actions);button('打开完整离线手册',self.open_doc,actions)
        self.examples=QComboBox();self.examples.setMinimumContentsLength(12);self.examples.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);ml.addWidget(self.examples)
        button('用选中的官方示例配置',self.use_example,ml)
        self.doc=QTextBrowser();self.doc.setOpenLinks(False);self.doc.anchorClicked.connect(self.navigate_doc);ml.addWidget(self.doc,1)
        right=QWidget();rl=QVBoxLayout(right);split.addWidget(right);split.setSizes([220,500,570]);split.setStretchFactor(2,1)
        rl.addWidget(QLabel('操作流程 · 一个模式 + 按顺序执行的选项'))
        self.pipeline=QListWidget();self.pipeline.setMaximumHeight(150);rl.addWidget(self.pipeline)
        row=QHBoxLayout();rl.addLayout(row)
        for title,fn in [('编辑',self.edit_step),('↑',lambda:self.move(-1)),('↓',lambda:self.move(1)),('删除',self.remove_step),('清空',self.clear_steps)]:button(title,fn,row)
        row=QHBoxLayout();rl.addLayout(row);button('加入当前模型',self.current_model,row);button('保存流程',self.save_workflow,row);button('载入流程',self.load_workflow,row)
        row=QHBoxLayout();rl.addLayout(row);button('自定义参数',self.custom_arguments,row);button('刷新结果',self.refresh_files,row)
        self.presets=QComboBox();self.presets.addItems(['Cu FCC 扩胞','Mg HCP 晶胞','C 纳米管','查看全部模式','查看全部选项','查看全部格式'])
        row=QHBoxLayout();rl.addLayout(row);row.addWidget(self.presets,1);button('载入内置模板',self.load_preset,row)
        self.command=QPlainTextEdit();self.command.setReadOnly(True);self.command.setMaximumHeight(65);self.command.setPlaceholderText('命令预览（参数以数组直接传给 Atomsk，不经过系统 Shell）');rl.addWidget(self.command)
        row=QHBoxLayout();rl.addLayout(row);self.cwd=QLineEdit(str(DATA/'projects'/'full-workspace'));self.cwd.textChanged.connect(self.refresh_files);row.addWidget(self.cwd,1);button('运行目录',self.choose_directory,row)
        row=QHBoxLayout();rl.addLayout(row);button('导入文件…',self.import_assets,row);button('参数文件编辑器',self.text_editor,row);button('打开目录',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(self.cwd.text())),row)
        self.bottom=QTabWidget();rl.addWidget(self.bottom,1)
        self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.document().setMaximumBlockCount(5000);self.bottom.addTab(self.log,'运行日志')
        self.files=QListWidget();self.files.itemDoubleClicked.connect(self.open_result);self.bottom.addTab(self.files,'结果 / 文件')
        self.script=QPlainTextEdit();self.script.setPlaceholderText('先创建或导入 copper.cfg，再输入：\nread copper.cfg\nduplicate 2 2 2\nwrite expanded.cfg\nquit\n\n本机引擎的交互 create 存在晶向解析错误；创建请用 --create 模式。\n脚本只发送给 Atomsk，不调用系统 Shell。');self.bottom.addTab(self.script,'交互脚本')
        row=QHBoxLayout();rl.addLayout(row);self.reply=QLineEdit();self.reply.setPlaceholderText('运行中的 Atomsk 若提示输入，在此回复');row.addWidget(self.reply,1);button('发送',self.send_reply,row);self.reply.returnPressed.connect(self.send_reply)
        row=QHBoxLayout();rl.addLayout(row);self.timeout=QSpinBox();self.timeout.setRange(0,86400);self.timeout.setValue(1800);self.timeout.setSuffix(' 秒超时');self.timeout.setSpecialValueText('不限时');row.addWidget(self.timeout)
        self.run_button=button('运行流程',self.run_workflow,row);self.script_button=button('运行脚本',lambda:self.start([],self.script.toPlainText()),row);button('停止',self.stop,row)
        self.status=QLabel('未运行 · 原子结构与分析文件均保存在运行目录');self.status.setWordWrap(True);rl.addWidget(self.status)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.on_timeout)
        self.search.textChanged.connect(self.filter);self.tree.currentItemChanged.connect(self.selected);self.refresh_files()
        self.tree.setCurrentItem(self.groups['模式'].child(0))
    def filter(self,text):
        text=text.casefold()
        for group in self.groups.values():
            for i in range(group.childCount()):
                item=group.child(i);e=self.byid[item.data(0,Qt.ItemDataRole.UserRole)];item.setHidden(text not in json.dumps(e,ensure_ascii=False).casefold())
            group.setHidden(all(group.child(i).isHidden() for i in range(group.childCount())))
            if text:group.setExpanded(True)
    def entry(self):
        item=self.tree.currentItem();return self.byid.get(item.data(0,Qt.ItemDataRole.UserRole)) if item else None
    def selected(self,*_):
        e=self.entry()
        if not e:return
        self.heading.setText(e['label']);self.doc.setSource(QUrl.fromLocalFile(str(DOC/e['doc'])));self.add_button.setEnabled(bool(e['syntax']) or e['kind']=='格式')
        self.examples.clear()
        for example in e.get('examples',[]):
            if example.startswith('atomsk '):self.examples.addItem(example)
        if e['kind']=='格式':
            self.heading.setText(e['title']+f" · 读取 {'✓' if e['read'] else '—'} / 写出 {'✓' if e['write'] else '—'}")
            self.add_button.setEnabled(e['write']);self.add_button.setText('添加输出格式')
        else:self.add_button.setText('配置并加入流程')
        if e['id']=='mode_interactive':self.add_button.setText('加入交互模式（无命令参数）')
        if e.get('unsupported'):self.add_button.setEnabled(False);self.add_button.setText('本机引擎不支持（保留文档）')
        if e['id']=='progbe_configfile':self.add_button.setEnabled(True);self.add_button.setText('编辑用户 atomsk.ini')
    def use_example(self):
        example=self.examples.currentText()
        if not example:return
        try:
            tokens=split_tokens(example)[1:];entry=dict(id='example',label=self.entry()['label']+' · 官方示例',kind='模式',syntax=[])
            dialog=Arguments(entry,self,tokens)
            if dialog.exec():self.append_step(entry,dialog.tokens)
        except ValueError as ex:QMessageBox.warning(self,'示例参数',str(ex))
    def custom_arguments(self):
        entry=dict(id='custom',label='自定义参数',kind='选项',syntax=[])
        dialog=Arguments(entry,self)
        dialog.row('参数','',False)
        if dialog.exec():self.append_step(entry,dialog.tokens)
    def load_preset(self):
        if self.process:return
        if self.steps and QMessageBox.question(self,'替换流程','载入模板将替换当前未保存流程，继续？')!=QMessageBox.StandardButton.Yes:return
        templates=[('mode_create',['--create','fcc','3.615','Cu','-duplicate','10','10','10','copper.cfg']),('mode_create',['--create','hcp','3.21','5.21','Mg','magnesium.cfg']),('mode_create',['--create','nanotube','1.42','5','5','C','nanotube.cfg']),('mode_help',['--help','modes']),('mode_help',['--help','options']),('mode_help',['--help','formats'])]
        eid,args=templates[self.presets.currentIndex()];self.clear_steps();self.append_step(self.byid[eid],args)
        self.cwd.setText(str(self.owner.directory()))
    def navigate_doc(self,url):
        if url.isRelative():url=self.doc.source().resolved(url)
        if url.isLocalFile():self.doc.setSource(url)
        else:QDesktopServices.openUrl(url)
    def open_doc(self):
        if self.entry():QDesktopServices.openUrl(QUrl.fromLocalFile(str(DOC/self.entry()['doc'])))
    def append_step(self,e,tokens):
        if e['kind']=='模式' and any(s['kind']=='模式' for s in self.steps):raise ValueError('一次执行只能有一个模式。请先删除原模式，或新建流程。')
        step=dict(id=e['id'],label=e['label'],kind=e['kind'],args=tokens)
        if e['kind']=='模式':self.steps.insert(0,step)
        else:self.steps.append(step)
        self.refresh_steps()
    def add_entry(self):
        e=self.entry()
        if not e:return
        try:
            if e['id']=='progbe_configfile':self.text_editor(config=True);return
            if e['id']=='mode_interactive':self.append_step(e,[]);self.bottom.setCurrentWidget(self.script);return
            if e['kind']=='格式':
                # Display names that differ from output keywords require an explicit choice.
                mapping={'format_pos':'pos','format_dlp':'dlp','format_abinit':'abinit','format_coorat':'coorat','format_crystal':'crystal','format_xyz':'xyz'}
                token=mapping.get(e['id'],e['label'].lower())
                ee=dict(e,syntax=[token]);dialog=Arguments(ee,self)
            else:dialog=Arguments(e,self)
            if dialog.exec():self.append_step(e,dialog.tokens)
        except ValueError as ex:QMessageBox.warning(self,'流程检查',str(ex))
    def refresh_steps(self):
        self.pipeline.clear()
        for s in self.steps:self.pipeline.addItem(s['label']+'  '+subprocess.list2cmdline(s['args']))
        self.command.setPlainText(subprocess.list2cmdline(['atomsk']+[a for s in self.steps for a in s['args']]))
    def edit_step(self):
        row=self.pipeline.currentRow()
        if row<0:return
        s=self.steps[row];e=self.byid.get(s['id'],dict(label=s['label'],syntax=[]))
        dialog=Arguments(e,self,s['args'])
        if dialog.exec():s['args']=dialog.tokens;self.refresh_steps()
    def move(self,delta):
        row=self.pipeline.currentRow();other=row+delta
        if 0<=row<len(self.steps) and 0<=other<len(self.steps):
            self.steps[row],self.steps[other]=self.steps[other],self.steps[row];self.refresh_steps();self.pipeline.setCurrentRow(other)
    def remove_step(self):
        row=self.pipeline.currentRow()
        if row>=0:self.steps.pop(row);self.refresh_steps()
    def clear_steps(self):self.steps=[];self.refresh_steps()
    def current_model(self):
        if not self.owner.current:QMessageBox.information(self,'没有模型','请先在快捷工作台打开或生成一个模型。');return
        try:
            local=self.copy_asset(self.owner.current);self.append_step(self.byid['mode_normal'],[local,'result.cfg'])
        except (OSError,ValueError) as ex:QMessageBox.warning(self,'导入失败',str(ex))
    def choose_directory(self):
        if self.process:return
        path=QFileDialog.getExistingDirectory(self,'选择运行目录',self.cwd.text())
        if path:self.cwd.setText(path)
    def copy_asset(self,path):
        dest=mark(Path(self.cwd.text()));path=Path(path)
        if path.parent.resolve()==dest.resolve():return path.name
        # Copy only the explicitly selected asset; referenced files are imported separately.
        name=path.name if path.name.isascii() else 'asset'+path.suffix
        target=dest/name;n=1
        while target.exists():target=dest/(Path(name).stem+f'_{n}'+Path(name).suffix);n+=1
        shutil.copy2(path,target);self.refresh_files();return target.name
    def import_assets(self):
        paths,_=QFileDialog.getOpenFileNames(self,'导入结构、列表或参数文件',self.cwd.text(),'所有文件 (*)')
        try:
            for p in paths:self.log.appendPlainText('已导入：'+self.copy_asset(p))
        except (OSError,ValueError) as ex:QMessageBox.warning(self,'导入失败',str(ex))
    def text_editor(self,config=False):
        dialog=QDialog(self);dialog.setWindowTitle('参数 / 列表 / 配置文件编辑器');dialog.resize(800,600);lay=QVBoxLayout(dialog)
        note=QLabel('用于多晶节点、文件列表、弹性张量、选项文件等。文件内的相对路径以运行目录为准；配置文件加载位置请参阅手册。');note.setWordWrap(True);lay.addWidget(note)
        name=QLineEdit('parameters.txt');lay.addWidget(name);text=QPlainTextEdit();lay.addWidget(text)
        config_path=Path.home()/'atomsk.ini'
        if config:
            note.setText('用户配置：'+str(config_path)+'。保存现有配置时先生成备份；参数语法见左侧官方手册。');name.setText('atomsk.ini');name.setReadOnly(True)
            try:
                if config_path.exists():text.setPlainText(config_path.read_text(encoding='utf-8-sig'))
            except OSError as ex:QMessageBox.warning(dialog,'配置读取失败',str(ex));return
        row=QHBoxLayout();lay.addLayout(row)
        def read():
            path,_=QFileDialog.getOpenFileName(dialog,'读取文本',self.cwd.text())
            if path:
                try:name.setText(Path(path).name);text.setPlainText(Path(path).read_text(encoding='utf-8-sig'))
                except Exception as ex:QMessageBox.warning(dialog,'读取失败',str(ex))
        def save():
            if not name.text() or Path(name.text()).name!=name.text():QMessageBox.warning(dialog,'文件名','请使用运行目录内的单个文件名。');return
            target=config_path if config else Path(self.cwd.text())/name.text();target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists() and QMessageBox.question(dialog,'覆盖文件',f'保存将覆盖 {target.name}，继续？')!=QMessageBox.StandardButton.Yes:return
            try:
                if config and target.exists():shutil.copy2(target,target.with_name(target.name+'.bak-'+str(time.time_ns())))
                target.write_text(text.toPlainText(),encoding='utf-8');self.refresh_files();dialog.accept()
            except OSError as ex:QMessageBox.warning(dialog,'保存失败',str(ex))
        button('读取现有文件',read,row);button('保存到运行目录',save,row);dialog.exec()
    def workflow(self):return dict(schema=1,engine_version='Beta 0.13.1',steps=self.steps,cwd=self.cwd.text(),script=self.script.toPlainText(),timeout=self.timeout.value())
    def save_workflow(self):
        path,_=QFileDialog.getSaveFileName(self,'保存流程',self.cwd.text(),'流程 (*.json)')
        if path:
            try:Path(path).write_text(json.dumps(self.workflow(),ensure_ascii=False,indent=2),encoding='utf-8')
            except OSError as ex:QMessageBox.warning(self,'保存失败',str(ex))
    def load_workflow(self):
        if self.process:return
        path,_=QFileDialog.getOpenFileName(self,'载入流程',self.cwd.text(),'流程 (*.json)')
        if not path:return
        try:
            d=json.loads(Path(path).read_text(encoding='utf-8'));self.restore(d)
        except (ValueError,KeyError,TypeError,OSError) as ex:QMessageBox.warning(self,'流程读取失败',str(ex))
    def restore(self,d):
        if d['schema']!=1:raise ValueError('不支持的流程版本')
        for s in d['steps']:
            validate_tokens(s['args'])
            if not all(isinstance(s[k],str) for k in ['id','kind','label']):raise ValueError('流程字段无效')
        if sum(s['kind']=='模式' for s in d['steps'])>1:raise ValueError('流程中存在多个模式')
        self.steps=d['steps'];self.cwd.setText(d['cwd']);self.script.setPlainText(d.get('script',''));self.timeout.setValue(d.get('timeout',1800));self.refresh_steps()
    def run_workflow(self):
        if not self.steps:QMessageBox.information(self,'空流程','请先从功能目录添加一个模式。');return
        if any(s['id']=='mode_interactive' for s in self.steps) and any(s['args'] for s in self.steps):
            QMessageBox.warning(self,'交互模式','交互模式的操作请写入“交互脚本”，并点击“运行脚本”。命令行选项请使用其他模式。');return
        self.start([a for s in self.steps for a in s['args']])
    def start(self,args,script=None):
        if self.process or self.owner.busy():QMessageBox.information(self,'任务进行中','请等待当前任务完成。');return
        try:
            validate_tokens(args)
            if script is not None and not script.strip():raise ValueError('请先输入交互脚本。')
            self.job_dir=Path(self.cwd.text()).resolve();mark(self.job_dir)
            # Unicode arguments are unsupported by this legacy Windows Fortran build.
            for a in args:
                if not a.isascii():raise ValueError('Atomsk Windows 版本不可靠支持非 ASCII 参数。请用“导入文件”复制为英文文件名，再填写相对路径。')
            stamp=time.strftime('%Y%m%d_%H%M%S')+'_'+str(time.time_ns()%1000000)
            self.log_path=self.job_dir/f'studio_{stamp}.log';self.log_stream=self.log_path.open('w',encoding='utf-8')
            (self.job_dir/f'studio_{stamp}.json').write_text(json.dumps(dict(workflow=self.workflow(),argv=args,stdin=script),ensure_ascii=False,indent=2),encoding='utf-8')
        except (ValueError,OSError) as ex:QMessageBox.warning(self,'运行检查',str(ex));return
        self.log.clear();self.output='';self.cancelled=False;self.timed_out=False;self.bottom.setCurrentWidget(self.log)
        self.process=QProcess(self);proc=self.process;proc.setWorkingDirectory(str(self.job_dir));proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.readyReadStandardOutput.connect(self.read_output);proc.finished.connect(self.finished);proc.errorOccurred.connect(self.failed_start)
        if script is not None:
            def send_script():proc.write(script.encode('utf-8')+b'\n');proc.closeWriteChannel()
            proc.started.connect(send_script)
        self.status.setText('运行中… 如 Atomsk 请求输入，可在下方发送回复。');self.activity.emit(True);self.run_button.setEnabled(False);self.script_button.setEnabled(False);self.cwd.setEnabled(False)
        proc.start(str(self.owner.engine_path),args)
        if self.timeout.value():self.timer.start(self.timeout.value()*1000)
    def read_output(self):
        if not self.process:return
        chunk=bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace');self.output+=chunk;self.log.insertPlainText(chunk);self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum());self.log_stream.write(chunk);self.log_stream.flush()
    def failed_start(self,error):
        if error==QProcess.ProcessError.FailedToStart:
            self.output+='\nERROR: '+self.process.errorString();self.finished(-1,QProcess.ExitStatus.CrashExit)
    def finished(self,code,status):
        if not self.process:return
        self.read_output();self.timer.stop();self.log_stream.close();self.process.deleteLater();self.process=None
        if self.timed_out:message='已超时停止；可能有部分输出'
        elif self.cancelled:message='已取消；可能有部分输出'
        elif code!=0 or re.search(r'\bERROR\b|X!X|FATAL',self.output,re.I):message=f'运行失败或 Atomsk 报错（退出码 {code}），请查看日志'
        elif re.search(r'WARNINGS?\b|/!\\',self.output,re.I):message='进程已结束，包含警告；请核对日志与输出'
        else:message='进程已结束；输出文件可在“结果 / 文件”中打开'
        self.status.setText(message);self.activity.emit(False);self.run_button.setEnabled(True);self.script_button.setEnabled(True);self.cwd.setEnabled(True);self.refresh_files()
    def on_timeout(self):self.timed_out=True;self.stop(cancelled=False)
    def stop(self,cancelled=True):
        if self.process:self.cancelled=cancelled;self.process.kill()
    def send_reply(self):
        if self.process:self.process.write((self.reply.text()+'\n').encode('utf-8'));self.reply.clear()
    def refresh_files(self):
        if not hasattr(self,'files'):return
        self.files.clear();p=Path(self.cwd.text())
        if p.is_dir():
            for f in sorted(p.iterdir(),key=lambda f:f.stat().st_mtime,reverse=True):
                if f.is_file():self.files.addItem(f.name)
    def open_result(self,item):
        p=Path(self.cwd.text())/item.text()
        if self.process or self.owner.busy():return
        if p.suffix.lower() in ['.cfg','.xsf','.xyz','.lmp','.data','.dump','.cif','.vasp','.pos']:
            self.owner.open_structure_path(p)
        else:
            dialog=QDialog(self);dialog.setWindowTitle(p.name);dialog.resize(900,650);lay=QVBoxLayout(dialog);text=QPlainTextEdit();text.setReadOnly(True);lay.addWidget(text)
            try:
                with p.open('r',encoding='utf-8',errors='replace') as f:content=f.read(500000)
                text.setPlainText(content+('\n[预览限制为 500,000 字符]' if p.stat().st_size>500000 else ''))
            except OSError as ex:text.setPlainText(str(ex))
            dialog.exec()
