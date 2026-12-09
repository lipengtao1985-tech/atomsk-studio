import json
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QTreeWidget,QTreeWidgetItem,QScrollArea,QComboBox,QPlainTextEdit,QPushButton,QSplitter
from requirement_planner import STAGES,signature,decisions_for
class RequirementDiscussion(QWidget):
    def __init__(self,panel):
        super().__init__();self.panel=panel;self.state=None;self.controls={};self.loading=False
        layout=QVBoxLayout(self);self.heading=QLabel('先整理要求，再逐组件生成，最后处理组合界面。');self.heading.setWordWrap(True);layout.addWidget(self.heading)
        split=QSplitter();layout.addWidget(split,1);self.tree=QTreeWidget();self.tree.setHeaderLabels(['要求 / 组件 / 五步路线','内容']);split.addWidget(self.tree)
        scroll=QScrollArea();scroll.setWidgetResizable(True);self.container=QWidget();self.options=QVBoxLayout(self.container);scroll.setWidget(self.container);split.addWidget(scroll);split.setSizes([600,650])
        self.continue_button=QPushButton('采用界面方案并继续规划');self.continue_button.clicked.connect(self.submit);layout.addWidget(self.continue_button);self.continue_button.setEnabled(False)
    def snapshot(self):
        if not self.state:return []
        result=[]
        for i in self.state['analysis']['interfaces']:
            combo,text=self.controls[i['id']];choice=combo.currentData()
            if choice:result.append({'id':i['id'],'signature':signature(i),'choice':choice,'text':text.toPlainText()})
        return result
    def choices_match(self,plan):
        if not plan or not plan.get('requirements'):return True
        def compact(items):return [(d['id'],d.get('signature'),d.get('choice'),d.get('text','').strip() if d.get('choice')=='custom' else '') for d in items]
        return compact(self.snapshot())==compact(plan.get('interface_decisions',[]))
    def changed(self):
        if not self.loading:
            self.panel.save_session();self.panel.update_controls()
            if not self.choices_match(self.panel.plan):self.panel.status.setText('界面选择已改变，请点击“采用界面方案并继续规划”更新命令。')
    def render(self,state,choices=None):
        self.loading=True;self.state=state;self.controls={};self.tree.clear()
        while self.options.count():
            item=self.options.takeAt(0)
            if item.widget():item.widget().deleteLater()
        if not state:self.heading.setText('先整理要求，再逐组件生成，最后处理组合界面。');self.continue_button.setEnabled(False);self.loading=False;return
        a=state['analysis'];self.heading.setText(f"共 {len(a['requirements'])} 条要求、{len(a['components'])} 个组件。组合目标：{a['assembly_goal'] or '分别输出，无组合'}")
        for r in a['requirements']:QTreeWidgetItem(self.tree,[r['id'],r['text']])
        for c in a['components']:
            item=QTreeWidgetItem(self.tree,[c['id']+' '+c['title'],'对应 '+', '.join(c['requirement_ids'])])
            for k,label in STAGES.items():QTreeWidgetItem(item,[label,c['five_steps'][k]])
        self.tree.expandAll();self.tree.setColumnWidth(0,220)
        for i in a['interfaces']:
            label=QLabel(i['id']+' · '+i['title']+'\n参与组件：'+', '.join(i['participants']));label.setWordWrap(True);self.options.addWidget(label)
            for key,o in i['options'].items():
                label=QLabel(key+'：'+o['title']+'\n'+o['method']+'\n取舍：'+o['tradeoff']);label.setWordWrap(True);self.options.addWidget(label)
            combo=QComboBox();combo.addItem('请选择（不会默认采用）',None)
            for key in 'ABC':combo.addItem(key+' · '+i['options'][key]['title'],key)
            combo.addItem('自定义 · 按我的方法处理','custom');self.options.addWidget(combo)
            text=QPlainTextEdit();text.setPlaceholderText('自定义界面方向、晶向关系、间距、去重规则或其他处理。如需继续讨论，请在上方对话输入，暂不采用方案。');text.setMaximumHeight(100);text.setEnabled(False);self.options.addWidget(text)
            self.controls[i['id']]=(combo,text)
            combo.currentIndexChanged.connect(lambda _,c=combo,t=text:(t.setEnabled(c.currentData()=='custom'),self.changed()));text.textChanged.connect(self.changed)
            chosen=next((d for d in choices or [] if d.get('id')==i['id'] and d.get('signature')==signature(i)),None)
            if chosen:combo.setCurrentIndex(combo.findData(chosen['choice']));text.setPlainText(chosen.get('text',''))
        self.options.addStretch();self.continue_button.setEnabled(bool(a['interfaces']));self.loading=False
    def submit(self):
        if self.panel.owner.busy() or not self.state:return
        try:
            choices=self.snapshot();accepted=decisions_for(self.state['analysis'],choices)
            if len(accepted)!=len(self.state['analysis']['interfaces']):raise ValueError('请为每个界面选择 A/B/C 或填写自定义方案')
            self.panel.query.setPlainText('保留已整理的要求和组件，按我本次选择的界面方法继续。\n'+'\n'.join(k+'：'+v['method'] for k,v in accepted.items()))
            self.panel.start(self.panel.auto,action='resolve_interfaces',interface_decisions=choices)
        except ValueError as e:self.panel.status.setText(str(e))
