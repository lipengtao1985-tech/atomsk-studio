import json,math
from pathlib import Path
from PySide6.QtCore import Qt,QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QGridLayout,QPushButton,QLabel,QDialogButtonBox,QComboBox,QFileDialog,QMessageBox
from model_wizard import ModelWizard
from model_recipes import new_steps
from five_recipe import repeats
from paths import BASE

ELEMENTS=json.loads((BASE/'elements.json').read_text(encoding='utf-8'))['elements']
ELEMENT_BY_SYMBOL={e['symbol']:e for e in ELEMENTS}

class PeriodicTable(QDialog):
    def __init__(self,selected,parent=None):
        super().__init__(parent);self.setWindowTitle('元素周期表 · 按点击顺序选择晶格占位或合金组分');self.resize(1040,650);self.selected=list(selected);self.buttons={}
        layout=QVBoxLayout(self);grid=QGridLayout();layout.addLayout(grid)
        rows=[[(1,0),(2,17)],[(3,0),(4,1),*[(z,z+7) for z in range(5,11)]],[(11,0),(12,1),*[(z,z-1) for z in range(13,19)]],[(z,z-19) for z in range(19,37)],[(z,z-37) for z in range(37,55)],[(55,0),(56,1),*[(z,z-69) for z in range(72,87)]],[(87,0),(88,1),*[(z,z-101) for z in range(104,119)]],[(z,z-54) for z in range(57,72)],[(z,z-86) for z in range(89,104)]]
        for r,row in enumerate(rows):
            for z,c in row:
                e=ELEMENTS[z-1];b=QPushButton(f'{z}\n{e["symbol"]}');b.setCheckable(True);b.setChecked(e['symbol'] in self.selected);b.setMinimumSize(42,43);b.setStyleSheet('QPushButton:checked{background:#185abd;color:white}');b.setToolTip('原子序数 '+str(z)+' · '+e['symbol']+'\nNIST 元素/势函数检索入口（不保证存在适用势函数）');b.toggled.connect(lambda on,s=e['symbol']:self.toggle(s,on));grid.addWidget(b,r,c);self.buttons[e['symbol']]=b
        self.order=QLabel();self.order.setWordWrap(True);layout.addWidget(self.order);self.update_order()
        note=QLabel('元素列表和检索入口参考 NIST Interatomic Potentials Repository。晶格、晶格常数和化学占位由操作者另行确认；选择元素不会自动指定势函数。');note.setWordWrap(True);layout.addWidget(note)
        links=QHBoxLayout();layout.addLayout(links);self.lookup=QComboBox();self.lookup.addItems([e['symbol'] for e in ELEMENTS]);self.lookup.setCurrentText(self.selected[0] if self.selected else 'H');links.addWidget(self.lookup);b=QPushButton('查看该元素的 NIST 资料');b.clicked.connect(lambda:QDesktopServices.openUrl(QUrl(ELEMENT_BY_SYMBOL[self.lookup.currentText()]['url'])));links.addWidget(b)
        clear=QPushButton('清空选择');clear.clicked.connect(self.clear_selection);links.addWidget(clear)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
    def toggle(self,s,on):
        if on and s not in self.selected:self.selected.append(s)
        elif not on and s in self.selected:self.selected.remove(s)
        self.update_order()
    def update_order(self):self.order.setText('当前顺序：'+' → '.join(self.selected))
    def clear_selection(self):
        for b in self.buttons.values():b.setChecked(False)
    def accept(self):
        if not self.selected:return
        super().accept()

PRESETS={
    'Cu FCC 单晶':dict(species='Cu',lattice='fcc',a=3.615),
    'Mg HCP 单晶':dict(species='Mg',lattice='hcp',a=3.21,c=5.21),
    'NaCl 岩盐结构':dict(species='Na Cl',lattice='rocksalt',a=5.64),
    'SrTiO3 钙钛矿':dict(species='Sr Ti O',lattice='perovskite',a=3.905),
    'Fe-Cr-Ni 随机固溶体':dict(species='Fe Cr Ni',lattice='fcc',a=3.59,material='随机多元素固溶体',fractions='70 20 10'),
    'Al (111) 孪晶':dict(species='Al',lattice='fcc',a=4.02,orientation='指定立方晶向',axes='[11-2] [111] [1-10]',kind='FCC (111) 孪晶界'),
    'Cu 三维多晶':dict(species='Cu',lattice='fcc',a=3.615,kind='三维多晶'),
    'Au 基底纳米柱阵列':dict(species='Au',lattice='fcc',a=4.08,kind='纳米柱阵列'),
}

class FiveStepBuilder(ModelWizard):
    def __init__(self,owner,view_factory):
        super().__init__(owner,view_factory)
        self.models.parentWidget().hide()
        self.step_list.setMaximumHeight(135);self.tabs.setMaximumHeight(145)
        self.layout().itemAt(0).widget().setText('五步建模：基础晶体 → 大晶胞 → 结构与界面 → 几何清理 → 导出')
        tools=QHBoxLayout();self.layout().insertLayout(1,tools)
        tools.addWidget(QLabel('新工程起始示例：'))
        self.preset=QComboBox();self.preset.addItems(PRESETS);tools.addWidget(self.preset)
        self.new_button=QPushButton('按示例新建工程');self.new_button.clicked.connect(self.create_project);tools.addWidget(self.new_button)
        label=QLabel('示例晶格常数仅用于演示，请按材料、温度和势函数核实。');label.setWordWrap(True);tools.addWidget(label,1)
        self.explanation.setText('选择一个起始示例并新建工程；各步骤均可修改，已完成结果可预览和保存。')
    def create_project(self):
        if self.owner.busy():return
        if not self.apply_parameters():return
        self.begin_model('five_step');p=PRESETS[self.preset.currentText()]
        self.steps[0]['params'].update({k:v for k,v in p.items() if k!='kind'})
        self.steps[2]['params']['kind']=p.get('kind','保持超胞');self.refresh_steps(0);self.persist()
    def begin_model(self,model_id='five_step',project=None):
        if model_id!='five_step':raise ValueError('五步工作区仅加载五步工程；典型模型请使用模型库。')
        super().begin_model(model_id,project)
    def restore(self,path):
        data=json.loads(Path(path).read_text(encoding='utf-8'))
        if data.get('model')!='five_step':raise ValueError('请在“按模型逐步构建”中打开此工程。')
        super().restore(path)
    def show_step(self,index):
        super().show_step(index)
        if not 0<=index<len(self.steps):return
        if index==0:
            b=QPushButton('打开元素周期表 · 多选元素');b.clicked.connect(self.choose_elements);self.form.addRow(b)
            b=QPushButton('浏览已有晶胞 / CIF / 结构文件');b.clicked.connect(lambda:self.choose_file('input'));self.form.addRow(b)
            b=QPushButton('查看所选元素的 NIST 入口');b.clicked.connect(self.open_nist);self.form.addRow(b)
        if index==2:
            b=QPushButton('选择第二相文件');b.clicked.connect(lambda:self.choose_file('second_file'));self.form.addRow(b)
            b=QPushButton('应用 FCC 孪晶 / 层错所需晶向');b.clicked.connect(self.set_orientation);self.form.addRow(b)
        if index==4:
            note=QLabel('格式：cfg 保留丰富属性；lmp 用于 LAMMPS；xsf 用于结构交换；xyz 为坐标；cif 为晶体；pos 为 VASP；pdb 为 PDB。附加格式可填写多个，如 cfg xyz cif。VASP 结果以独立 .pos 检查点保存，使用时复制为 POSCAR。');note.setWordWrap(True);self.form.addRow(note)
        self.dynamic_note=QLabel();self.dynamic_note.setWordWrap(True);self.dynamic_note.setMinimumHeight(95);self.form.addRow(self.dynamic_note)
        for w in self.inputs.values():
            if isinstance(w,QComboBox):w.currentTextChanged.connect(self.update_fields)
            elif hasattr(w,'valueChanged'):w.valueChanged.connect(self.update_fields)
        self.update_fields()
        if self.steps[index].get('plan'):self.command.setPlainText('\n'.join(' '.join([c['tool'],*c['args']]) for c in self.steps[index]['plan']))
    def update_fields(self,*_):
        if self.form_index is None:return
        i=self.form_index
        def text(k):return self.inputs[k].currentText()
        show=set(self.inputs)
        if i==0:
            if text('source')=='导入结构':show={'source','input','orthogonal'}
            else:
                show.discard('input')
                if text('material')!='随机多元素固溶体':show.discard('fractions')
                from model_recipes import LATTICES
                if LATTICES[text('lattice')][0]==1:show.discard('c')
                if text('orientation')=='默认晶向':show.discard('axes')
        elif i==1:
            show={'method','threads'}|({'nx','ny','nz'} if text('method')=='指定重复数' else {'lx','ly','lz'} if text('method')=='最小基矢长度' else {'target'})
        elif i==2:
            kind=text('kind');show={'kind'}
            if kind in ['保持超胞','三维多晶','柱状多晶','双晶粒界面']:
                show.add('finish_shape');finish=text('finish_shape')
                if finish in ['球形颗粒','圆柱纳米线','球形孔洞']:show.add('radius')
                if finish in ['球形颗粒','圆柱纳米线','薄膜 / 自由表面']:show.add('vacuum')
            if kind in ['三维多晶','柱状多晶']:show|={'grains'}
            if kind=='双晶粒界面':show|={'angle'}
            if kind in ['球形颗粒','圆柱纳米线','球形孔洞','空心圆柱','基底纳米柱','纳米柱阵列']:show|={'radius'}
            if kind in ['球形颗粒','圆柱纳米线','空心圆柱','基底纳米柱','纳米柱阵列','薄膜 / 自由表面']:show|={'vacuum'}
            if kind=='空心圆柱':show|={'inner'}
            if kind in ['基底纳米柱','纳米柱阵列']:show|={'base'}
            if kind=='同晶格异质双层':show|={'second','axis'}
            if kind=='导入第二相拼接':show|={'second_file','axis'}
            if kind=='均匀应变':show|={'strain_axis','epsilon'}
        elif i==3:
            action=text('action');show={'action'}
            if action!='仅检查，不删除':show.add('wrap')
            if action=='清除过近原子':show|={'cutoff','scope'}
            if action=='保留指定厚度区间' or action=='清除过近原子' and text('scope')!='整个模型':show|={'axis','lower','upper'}
        for k,w in self.inputs.items():self.form.setRowVisible(w,k in show)
        note=''
        if i==0:note='按元素点击顺序填写晶格占位。多元素固溶体在第二步的大晶胞中随机置换；实际比例存在整数舍入。NIST 是势函数及评估资料库，不提供适用于所有条件的唯一晶格常数。'
        if i==1:
            if self.steps[0].get('summary'):
                try:
                    p={k:w.currentText() if isinstance(w,QComboBox) else w.value() for k,w in self.inputs.items()};n,total=repeats(p,self.steps[0]['summary']);note=f'重复数 {n}；预计 {total:,} 原子。仅双精度坐标约 {total*24/1048576:.1f} MiB；实际峰值还包含属性、邻域和中间数组。'
                except ValueError as ex:note=str(ex)
            else:note='完成第一步后，根据实际晶胞显示重复数、原子数和坐标内存估算。'
        if i==2:
            kind=text('kind')
            note={'同晶格异质双层':'第二层沿用第一层晶格与尺寸，仅替换元素，属于强制共格初始结构；没有搜索平衡界面。','导入第二相拼接':'后台检查两相面内盒长是否一致；不匹配时拒绝拼接，不自动施加失配应变。','柱状多晶':'先生成二维 Voronoi 截面，再沿基础晶胞 Z 周期延伸。','三维多晶':'使用第一步晶胞重新填充第二步盒子；节点、取向和原子构型随工程保存。','FCC (111) 孪晶界':'需要 FCC 与指定 {111} 晶向；镜像后沿 Y 拼接，周期边界处还存在一个界面。'}.get(kind,'几何初始模型；可在第四步检查和清理重叠。特殊边界条件与后续弛豫在模拟软件中设置。')
        if i==3:note='清理会改变原子数量和可能的化学计量比。请依据原子间距选择阈值；不会把删除低配位原子当作表面弛豫。每次执行保留独立检查点，可返回第三步比较。'
        self.dynamic_note.setText(note)
    def choose_elements(self):
        d=PeriodicTable(self.inputs['species'].text().split(),self)
        if d.exec()==QDialog.DialogCode.Accepted:
            self.inputs['species'].setText(' '.join(d.selected))
            if self.inputs['material'].currentText()=='随机多元素固溶体':self.inputs['fractions'].setText(' '.join(f'{100/len(d.selected):.10f}' for _ in d.selected))
    def choose_file(self,key):
        name,_=QFileDialog.getOpenFileName(self,'选择结构文件','','结构 (*.cfg *.cif *.xsf *.lmp *.data *.xyz *.pos *.pdb);;所有文件 (*)')
        if name:
            self.inputs[key].setText(name)
            if key=='input':self.inputs['source'].setCurrentText('导入结构')
    def open_nist(self):
        symbol=self.inputs['species'].text().split()[0] if self.inputs['species'].text().split() else ''
        QDesktopServices.openUrl(QUrl(ELEMENT_BY_SYMBOL.get(symbol,{}).get('url','https://www.ctcms.nist.gov/potentials/')))
    def open_doc(self):
        if self.form_index==2:
            kind=self.inputs['kind'].currentText()
            pages={'三维多晶':'tutorial_polycrystal.php','柱状多晶':'doc/en/mode_polycrystal.html','双晶粒界面':'tutorial_bicrystal.php','FCC (111) 孪晶界':'tutorial_twin.php','基底纳米柱':'tutorial_nanopillars.php','纳米柱阵列':'tutorial_nanopillars.php','球形颗粒':'doc/en/option_select.html','圆柱纳米线':'doc/en/option_select.html','球形孔洞':'doc/en/option_select.html','空心圆柱':'doc/en/option_select.html','FCC 层错':'doc/en/option_shift.html','均匀应变':'doc/en/option_deform.html','薄膜 / 自由表面':'doc/en/option_cell.html'}
            QDesktopServices.openUrl(QUrl('https://atomsk.univ-lille.fr/'+pages.get(kind,'doc/en/mode_merge.html')))
        else:super().open_doc()
    def set_orientation(self):
        if self.busy() or not self.apply_parameters():return
        self.steps[0]['params'].update(source='内置晶格',lattice='fcc',orientation='指定立方晶向',axes='[11-2] [111] [1-10]');self.invalidate_from(0);self.persist();self.refresh_steps(0);self.status.setText('已设置晶向，请确认元素及晶格常数后从第一步重建。')
    def show_summary(self,s):
        super().show_summary(s)
        if s['key']=='cleanup' and self.steps[2].get('summary'):
            before=self.steps[2]['summary']['count'];after=s['summary']['count'];self.summary.setText(self.summary.text()+f'\n清理前 {before:,} → 清理后 {after:,}；减少 {before-after:,} 个原子。')
        if s['key']=='export' and s.get('plan'):self.summary.setText(self.summary.text()+'\n导出文件：'+'、'.join(c['args'][-1] for c in s['plan'] if c['tool']=='atomsk'))
    def execute_next(self):
        if self.running and next((i for i,s in enumerate(self.steps) if s['status']!='done'),None)==1:
            try:
                _,total=repeats(self.steps[1]['params'],self.steps[0]['summary'])
                if total>5000000 and QMessageBox.question(self,'大模型计算',f'预计构建 {total:,} 个原子，仅坐标需要 {total*24/1048576:.0f} MiB，实际内存更高。计算将在后台执行，可停止。是否继续？')!=QMessageBox.StandardButton.Yes:
                    self.running=False;self.run_all=False;self.update_controls();return
            except (ValueError,KeyError):pass
        super().execute_next()
