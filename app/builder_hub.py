from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QPushButton,QStackedWidget
from model_recipes import MODELS

MAPPED={'unitcell':('保持超胞',{}),'single':('保持超胞',{}),'poly':('三维多晶',{}),'columnar':('柱状多晶',{}),'bicrystal':('双晶粒界面',{}),'slab':('薄膜 / 自由表面',{}),'sphere':('球形颗粒',{}),'wire':('圆柱纳米线',{}),'void':('球形孔洞',{}),'alloy':('保持超胞',{'material':'随机多元素固溶体','species':'Cu Ni','fractions':'90 10'}),'fault':('FCC 层错',{'orientation':'指定立方晶向','axes':'[11-2] [111] [1-10]'}),'strain':('均匀应变',{}),'bilayer':('同晶格异质双层',{}),'official_twin':('FCC (111) 孪晶界',{'species':'Al','a':4.02,'orientation':'指定立方晶向','axes':'[11-2] [111] [1-10]'}),'official_cylinder_pillar':('基底纳米柱',{'species':'Au','a':4.08}),'official_cylinder_array':('纳米柱阵列',{'species':'Au','a':4.08})}

class BuilderHub(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        row=QHBoxLayout();layout.addLayout(row);row.addWidget(QLabel('新工程模板：'));self.templates=QComboBox();self.templates.addItem('自定义 · 五步建模','five_step')
        for m in MODELS:self.templates.addItem(m['title'],m['id'])
        row.addWidget(self.templates,1);self.create=QPushButton('载入模板 / 新建工程');self.create.clicked.connect(self.new_project);row.addWidget(self.create)
        self.stack=QStackedWidget();self.stack.addWidget(owner.quick);self.stack.addWidget(owner.wizard);layout.addWidget(self.stack,1)
        # Templates share one entry and the same project toolbar; specialist recipes keep their own stages.
        tools=owner.quick.layout().itemAt(1).layout()
        if tools:
            for i in range(tools.count()):
                if tools.itemAt(i).widget():tools.itemAt(i).widget().hide()
        owner.wizard.models.parentWidget().hide()
        owner.wizard.layout().itemAt(0).widget().setText('模型构建步骤与预览')
        owner.quick.layout().itemAt(0).widget().setText('基础晶体 → 大晶胞 → 结构与界面 → 清理 → 导出')
        for builder in [owner.quick,owner.wizard]:
            for button in builder.findChildren(QPushButton):
                if button.text() in ['保存工程','打开工程','停止','交给完整功能工作区继续处理']:button.hide()
        owner.quick.explanation.setText('从上方统一模板列表选择目标模型，或直接进入 AI 助手描述需求。')
    def new_project(self):
        if self.owner.busy():return
        current=self.stack.currentWidget()
        if not current.apply_parameters():return
        current.persist();route=self.templates.currentData()
        if route=='five_step' or route in MAPPED:
            b=self.owner.quick;b.begin_model('five_step')
            if route in MAPPED:
                kind,params=MAPPED[route];b.steps[0]['params'].update(params);b.steps[2]['params']['kind']=kind
                if route=='unitcell':b.steps[1]['params'].update(nx=1,ny=1,nz=1)
                if route=='slab':b.steps[1]['params']['nz']=4
            b.refresh_steps(0);b.persist()
        else:b=self.owner.wizard;b.begin_model(route)
        b.ai_atom_limit=None;self.stack.setCurrentWidget(b)
