"""Model-oriented, staged recipes backed by the bundled Atomsk manual.

Each stage writes an immutable checkpoint. No recipe asserts energetic stability.
"""
import copy,math,re
from pathlib import Path
import numpy as np

def field(key,label,default,kind='float',minimum=0.001,maximum=10000,choices=None):
    return dict(key=key,label=label,default=default,kind=kind,min=minimum,max=maximum,choices=choices)
def stage(key,title,description,fields=(),source='mode_create.html',**kw):
    return dict(key=key,title=title,description=description,fields=list(fields),source=source,**kw)

LATTICES={'sc':(1,[1]),'bcc':(1,[1,2]),'fcc':(1,[1,2]),'L12':(1,[2]),'fluorite':(1,[2]),'diamond':(1,[1,2]),'zincblende':(1,[1,2]),'rocksalt':(1,[2]),'perovskite':(1,[3]),'A15':(1,[2]),'C15':(1,[2]),'st':(2,[1]),'bct':(2,[1,2]),'fct':(2,[1,2]),'hcp':(2,[1,2]),'wurtzite':(2,[2]),'graphite':(2,[1,2]),'BN':(2,[2]),'C14':(2,[2]),'C36':(2,[2])}
ELEMENTS=set('H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og'.split())
CELL=[field('lattice','晶格类型','fcc','choice',choices=list(LATTICES)),field('species','元素（按晶格要求填写，如 Cu 或 Mg O）','Cu','text'),field('a','晶格常数 a / Å',3.615),field('c','晶格常数 c / Å（仅四方、六方使用）',5.21)]
EXPAND=[field(k,f'{axis} 方向复制数',8,'int',1,300) for k,axis in [('nx','X'),('ny','Y'),('nz','Z')]]
ORIENT=[field('axes','三条立方晶向（X Y Z）','[100] [010] [001]','text')]
BOX=[field(k,f'盒子 {axis} 长度 / Å',60) for k,axis in [('lx','X'),('ly','Y'),('lz','Z')]]
VAC=[field('vacuum','新增真空总厚度 / Å',20)]

def seed(lattice='fcc',species='Cu',a=3.615,c=5.21,fixed=False):
    fields=copy.deepcopy(CELL)
    for f in fields:f['default']={'lattice':lattice,'species':species,'a':a,'c':c}[f['key']]
    if fixed:fields[0]['choices']=[lattice]
    return stage('cell','建立基础晶胞','先生成最小的周期性晶体单元。示例参数需与实际材料、温度和势函数匹配。',fields)
def orientation(axes='[100] [010] [001]',fixed=False):
    return stage('orient','建立目标晶向晶胞','指定立方晶向时，从基础材料参数重建周期晶胞；选择保持默认时保留原晶胞。',
                 ([] if fixed else [field('method','定向方式（非立方晶格请保留默认）','指定立方晶向','choice',choices=['指定立方晶向','保持默认晶胞'])])+[field('axes','X / Y / Z 晶向',axes,'choice' if fixed else 'text',choices=[axes] if fixed else None)],source='mode_create.html')
def expand(**defaults):
    fields=copy.deepcopy(EXPAND)
    for f in fields:f['default']=defaults.get(f['key'],f['default'])
    return stage('expand','扩展到目标尺寸','沿三个晶胞向量重复。以实际输出原子数为准。',fields,source='option_duplicate.html')
def cleanup():return stage('clean','清理晶界重叠','删除距离小于阈值的重叠原子；阈值过大会破坏晶格，需依据最近邻距离选择。',[field('distance','重叠阈值 / Å',1.8)],source='option_rmd.html')
def wrap():return stage('wrap','包裹周期坐标','将原子映射回周期晶胞；不改变模拟程序中的边界类型。',source='option_wrap.html')
CHECK=stage('check','检查模型','核对原子数、元素组成、晶胞、有限坐标，并保留本步报告。此检查不代替能量最小化、最近邻分析或 DXA。',source='overview.html')
EXPORT=stage('export','导出最终模型','转换为选定格式并保留全部检查点。LAMMPS 导出会先约化盒子倾斜；XYZ 不保留原晶胞信息。',[field('format','输出格式','lmp','choice',choices=['lmp','cfg','xsf','xyz','pos','cif','pdb']),field('extra','附加格式（空格分隔，或 none）','none','text')],source='formats.html')

MODELS=[]
def model(key,title,category,summary,steps,caution):
    MODELS.append(dict(id=key,title=title,category=category,summary=summary,caution=caution,steps=steps+[copy.deepcopy(CHECK),copy.deepcopy(EXPORT)]))

model('unitcell','基础晶胞 / 化合物','基础晶体','立方、四方、六方晶格及有序化合物；可选 FCC、BCC、HCP、金刚石、岩盐、钙钛矿等。',[seed()], '只构造晶体几何；Atomsk 不提供材料晶格常数数据库。')
model('single','定向单晶 / 超胞','基础晶体','从任意基础晶胞扩展为块体；立方晶格可指定三条正交晶向。',[seed(),orientation(),expand()], '非立方晶格在定向步骤选择“保持默认晶胞”；六方特殊定向可交由完整功能工作区处理。')
for key,title,desc in [('poly','三维等轴多晶','随机位置和晶向的三维 Voronoi 晶粒。'),('columnar','柱状多晶','先建立二维 Voronoi 晶粒，再沿 Z 延伸为柱状结构。'),('bicrystal','双晶粒 / 倾转晶界','两个晶粒围绕 Z 轴反向旋转，形成法向 X 的双晶粒界面。')]:
    box=copy.deepcopy(BOX if key!='columnar' else BOX[:2])
    if key=='bicrystal':box+=[field('angle','两晶粒总转角 / 度',20,minimum=.01,maximum=180)]
    else:box+=[field('grains','晶粒数',8,'int',2,500)]
    steps=[seed(fixed=True),stage('grains','构建晶粒组织',desc,box,source='mode_polycrystal.html')]
    if key=='columnar':steps.append(stage('column','延伸柱状晶粒','Z 方向重复二维晶粒截面。',[field('nz','Z 方向重复数',12,'int',1,300)],source='option_duplicate.html'))
    steps+=[wrap(),cleanup()]
    model(key,title,'晶粒组织',desc,steps,'周期 Voronoi 初始结构；不保证共格、特殊 Σ 晶界或晶界平衡。随机节点参数与中间模型随工程保存。')

model('slab','薄膜 / 自由表面','表面与纳米结构','定向晶胞扩胞后在 Z 方向增加真空，形成上下表面。',[seed(fixed=True),orientation(),expand(nz=4),stage('vacuum_z','添加表面真空','新增真空并将薄膜平移到盒子中部。',VAC,source='option_cell.html')],'真空宽度需要大于所用相互作用的有效范围；实际边界条件在模拟软件中设置。')
for key,title,description in [('sphere','球形纳米颗粒','保留球内原子，删除球外原子。'),('wire','圆柱纳米线','保留沿 Z 的圆柱，横向加入真空。'),('void','含球形孔洞的块体','删除内部球形区域，保留周围晶体。')]:
    steps=[seed(fixed=True),expand(),stage('shape','几何裁剪',description,[field('radius','半径 / Å',10)],source='option_select.html')]
    if key!='void':steps.append(stage('vacuum_xyz' if key=='sphere' else 'vacuum_xy','增加隔离真空','扩大盒子并保持结构居中。',VAC,source='option_cell.html'))
    model(key,title,'表面与纳米结构',description,steps,'尺寸必须容纳所选几何形状；表面原子未重构，未进行能量弛豫。')
model('graphene','石墨烯单层','表面与纳米结构','从石墨晶胞截取一个原子层，面内扩展后添加真空。',[seed('graphite','C',2.46,6.7,True),stage('monolayer','提取单个石墨层','保留 Z≈0 的单层，删除上层。',source='option_cut.html'),expand(nz=1),stage('vacuum_z','增加层间真空','扩大 Z 盒子，隔离周期重复的片层。',VAC,source='option_cell.html')],'扩胞步骤限定 nz=1，维持单层；这里不自动生成多层堆垛序列。')
model('nanotube','单壁纳米管','表面与纳米结构','以手性指数生成一维周期单元，再沿管轴延伸。',[stage('tube','建立纳米管周期单元','Atomsk 参数 a0 是最近邻键长，碳管示例取 1.42 Å。',[field('bond','最近邻键长 a0 / Å',1.42),field('m','手性指数 m',5,'int',0,100),field('n','手性指数 n',5,'int',0,100),field('species','元素','C','text')]),stage('length','延伸纳米管','仅沿 Z 轴复制。',[field('nz','管轴重复数',6,'int',1,300)],source='option_duplicate.html'),stage('tube_vacuum','设置横向间隔','将管子居中并扩大横向晶胞。',VAC,source='option_cell.html')],'这是单壁周期管段；端部开闭与多壁套管需要额外构造。')

model('alloy','随机置换固溶体','成分与点缺陷','在单元素晶体中随机选出指定比例原子并替换元素。',[seed(fixed=True),expand(),stage('alloy','随机置换','只对选中的基体原子进行替换。',[field('solute','溶质元素','Ni','text'),field('percent','替换比例 / %',10,minimum=.01,maximum=99.99)],source='option_substitute.html')],'随机置换不代表热力学平衡；实际元素数量在检查报告中列出，需使用适用的合金势函数。')
model('vacancy','空位 / 随机空位群','成分与点缺陷','从完整晶体中随机删除指定数量的原子。',[seed(fixed=True),expand(),stage('vacancy','引入空位','随机选择并删除原子。',[field('number','删除原子数',1,'int',1,100000)],source='option_rmatom.html')],'删除数量必须小于当前原子数；空位位置以保存的模型为准。')
model('interstitial','间隙原子','成分与点缺陷','在指定原子附近的四面体位置插入一个原子。',[seed(fixed=True),expand(),stage('interstitial','插入间隙原子','由 near 方法计算附近四面体中心。',[field('species','插入元素','Cu','text'),field('index','参考原子编号',1,'int',1,100000000)],source='option_addatom.html')],'近邻构型需在正式模拟前检查与弛豫。')

for key,title,axes in [('edge','FCC 刃型位错对','[1-10] [111] [-1-12]'),('screw','FCC 螺型位错对','[1-12] [1-1-1] [110]')]:
    model(key,title,'位错与面缺陷','定向晶胞 → 扩胞 → 异号位错对；柏氏矢量大小自动取 a/√2。',[seed(fixed=True),orientation(axes,True),expand(),stage('dislocation','植入异号位错对','位错线沿 Z，切割面法向 Y。两个位错坐标以盒子比例给出。',[field('x1','第一条位错 X / Lx',.35,minimum=.05,maximum=.95),field('x2','第二条位错 X / Lx',.65,minimum=.05,maximum=.95),field('y','位错 Y / Ly',.51,minimum=.05,maximum=.95),field('nu','泊松比',.34,minimum=.01,maximum=.49)],source='option_disloc.html'),wrap()],'各向同性弹性位移场初始模型，不保证周期应力完全相容；后续需弛豫并用 DXA 确认保留的位错。')
model('loop','FCC 滑移位错环','位错与面缺陷','在定向 FCC 晶体的 Y 法向平面中植入滑移环。',[seed(fixed=True),orientation('[1-10] [111] [-1-12]',True),expand(),stage('loop','植入滑移环','环平面法向 Y，柏氏矢量沿 X，模长 a/√2。',[field('radius','位错环半径 / Å',8),field('nu','泊松比',.34,minimum=.01,maximum=.49)],source='option_disloc.html'),wrap()],'滑移环沿线通常包含刃型和螺型成分，不是纯刃型环；位错芯需弛豫与识别。')
model('fault','FCC 层错初始构型','位错与面缺陷','沿 {111} 面对上半晶体施加 a/6<112> 相对位移。',[seed(fixed=True),orientation('[11-2] [111] [1-10]',True),expand(),stage('fault','施加层间相对位移','X=[11-2]、Y=[111]；位移大小为 a/√6，切割位置避开原子层。',[field('plane','切割 Y / Ly',.51,minimum=.05,maximum=.95)],source='option_shift.html'),wrap()],'周期边界可能引入第二个错配面；该几何构型需用局部结构分析核对层错类型。')
model('crack','I / II / III 型裂纹','位错与面缺陷','在块体中叠加直裂纹的线弹性位移场。',[seed(fixed=True),expand(),stage('crack','构造裂纹位移场','裂纹尖端线沿 Z，裂面法向 Y，裂尖位于盒子中部。',[field('mode','裂纹模式','I','choice',choices=['I','II','III']),field('condition','二维弹性假设','strain','choice',choices=['strain','stress']),field('K','应力强度因子 / GPa·Å^½',10),field('mu','剪切模量 / GPa',48),field('nu','泊松比',.34,minimum=.01,maximum=.49)],source='option_crack.html')],'该步骤构造裂纹初始位移场；边界加载、键断裂、裂纹传播与能量弛豫由后续模拟处理。')
model('strain','拉伸 / 压缩 / 剪切晶体','变形与复合结构','晶胞扩展后施加指定均匀应变。',[seed(fixed=True),expand(),stage('strain','施加应变','正值拉伸、负值压缩；双字母方向为剪切分量。',[field('direction','应变分量','x','choice',choices=['x','y','z','xy','xz','yz']),field('epsilon','工程应变',.02,minimum=-.5,maximum=.5),field('nu','单轴泊松比',0,minimum=0,maximum=.49)],source='option_deform.html')],'这里只改变几何，不能替代带势函数的加载模拟。')
model('bilayer','共格双层异质结构','变形与复合结构','两种元素各自建立 FCC 晶胞，用共同晶格常数扩展后沿 Z 拼接。',[seed(fixed=True),stage('cell_b','建立第二相晶胞','第二相使用第一相的 FCC 晶格常数，强制共格。',[field('species','第二相元素','Ni','text')]),expand(nz=4),stage('expand_b','扩展第二相','与第一相相同的面内重复数与层厚。',source='option_duplicate.html'),stage('merge','沿 Z 拼接双层','合并两个具有一致面内晶胞的结构。',source='mode_merge.html')],'共用晶格常数会给至少一相施加失配应变；并未自动寻找最优超胞或真实平衡界面。')

from official_examples import register, command as official_command
register(MODELS,seed,orientation,expand,stage,field,model)
BY_ID={m['id']:m for m in MODELS}
from five_recipe import definition
BY_ID['five_step']=definition(field,stage,LATTICES)

def new_steps(model_id):
    result=copy.deepcopy(BY_ID[model_id]['steps'])
    for s in result:s.update(params={f['key']:f['default'] for f in s['fields']},status='pending',output=None,summary=None)
    return result

def param(steps,key):return next(s['params'] for s in steps if s['key']==key)
def validate_stage(s):
    for f in s['fields']:
        v=s['params'].get(f['key'])
        if f['kind'] in ['float','int']:
            if not isinstance(v,(float,int)) or not math.isfinite(v) or not f['min']<=v<=f['max']:raise ValueError(f"{s['key']}.{f['key']}（{f['label']}）超出范围：实际={v!r}，允许=[{f['min']}, {f['max']}]；请核对适用性、单位及用户约束，禁止随意截断到边界值")
            if f['kind']=='int' and int(v)!=v:raise ValueError(f['label']+' 必须是整数')
        elif not isinstance(v,str) or not v.strip() or '\n' in v:raise ValueError('请填写 '+f['label'])
        elif f['choices'] and v not in f['choices']:raise ValueError('不支持的 '+f['label'])
def species(text,allowed=None):
    items=text.split()
    if not items or any(s not in ELEMENTS for s in items):raise ValueError('元素必须是有效化学符号，如 Cu、Mg O。')
    if allowed is not None and len(items) not in allowed:raise ValueError('该晶格/模型所需的元素数为 '+str(allowed))
    return items
def axes_valid(text):
    tokens=text.split()
    if len(tokens)!=3:raise ValueError('需要按 X Y Z 顺序填写三条晶向。')
    vectors=[]
    for token in tokens:
        t=token.strip('[]')
        v=[int(x) for x in t.split('_')] if '_' in t else [int(x) for x in re.findall(r'-?\d',t)]
        if len(v)!=3 or not re.fullmatch(r'[\d_\-]+',t) or not any(v):raise ValueError('晶向格式无效；多位数指数请用下划线分隔。')
        vectors.append(v)
    mat=np.array(vectors,dtype=float)
    if not np.allclose((mat@mat.T)-np.diag(np.diag(mat@mat.T)),0) or np.linalg.det(mat)<=0:raise ValueError('三条晶向必须正交且组成右手系。')
    return tokens

def build_command(model_id,steps,index,output):
    """Return argv and small generated parameter files (no side effects)."""
    s=steps[index];validate_stage(s);p=s['params'];key=s['key'];files={}
    def previous():return steps[index-1]['output']
    def out(key):return next(x['output'] for x in steps if x['key']==key)
    def summary():return steps[index-1]['summary']
    def cell_args():
        c=param(steps,'cell');validate_stage(next(x for x in steps if x['key']=='cell'))
        n,allowed=LATTICES[c['lattice']];sp=species(c['species'],allowed)
        if model_id in ['edge','screw','loop','fault','alloy','vacancy','interstitial','bilayer'] and len(sp)!=1:raise ValueError('该模板要求单元素基体晶胞。')
        return ['--create',c['lattice'],c['a']]+([c['c']] if n==2 else [])+sp
    if key.startswith('official_'):
        def lookup(k):return np.diag(np.array(summary()['cell'])[:,:3]) if k=='dimensions' else out(k)
        args=official_command(key,p,previous(),output,lookup)
    elif key=='cell':args=cell_args()+[output]
    elif key=='orient':
        if p.get('method')=='保持默认晶胞':args=[previous(),output]
        else:
            if LATTICES[param(steps,'cell')['lattice']][0]!=1:raise ValueError('非立方晶格请在定向方式中选择“保持默认晶胞”。')
            args=cell_args()+['orient']+axes_valid(p['axes'])+[output]
    elif key=='expand':
        if model_id=='graphene' and p['nz']!=1:raise ValueError('石墨烯单层的 Z 重复数必须为 1。')
        source=out('cell') if model_id=='bilayer' else previous()
        args=[source,'-duplicate',p['nx'],p['ny'],p['nz'],output]
    elif key=='grains':
        lx,ly,lz=p['lx'],p['ly'],p.get('lz',0)
        content=f'box {lx} {ly} {lz}\n'
        if model_id=='bicrystal':
            a=p['angle']/2;content+=f'node {lx*.25} {ly*.5} {lz*.5} 0 0 {a}\nnode {lx*.75} {ly*.5} {lz*.5} 0 0 {-a}\n'
        else:content+=f"random {p['grains']}\n"
        name=Path(output).stem+'_nodes.txt';files[name]=content;args=['--polycrystal',previous(),name,output]
    elif key in ['column','length']:args=[previous(),'-duplicate',1,1,p['nz'],output]
    elif key=='wrap':args=[previous(),'-wrap',output]
    elif key=='clean':
        if p['distance']>=param(steps,'cell')['a']/math.sqrt(2):raise ValueError('重叠阈值不能达到 FCC 最近邻距离。')
        args=[previous(),'-remove-doubles',p['distance'],output]
    elif key=='shape':
        dims=np.diag(np.array(summary()['cell'])[:,:3]);bound=min(dims[:2] if model_id=='wire' else dims)/2
        if p['radius']>=bound:raise ValueError(f'半径必须小于当前盒子容纳半径 {bound:.3f} Å。')
        where='in' if model_id=='void' else 'out'
        shape=['cylinder','z','0.5*box','0.5*box'] if model_id=='wire' else ['sphere','0.5*box','0.5*box','0.5*box']
        args=[previous(),'-select',where]+shape+[p['radius'],'-rmatom','select',output]
    elif key.startswith('vacuum_'):
        axes=key.removeprefix('vacuum_');args=[previous()]
        for axis in axes:args+=['-cell','add',p['vacuum'],axis]
        args+=['-shift']+[p['vacuum']/2 if axis in axes else 0 for axis in 'xyz']+[output]
    elif key=='monolayer':args=[previous(),'-cut','above','0.25*box','z',output]
    elif key=='tube':
        if p['m']==p['n']==0:raise ValueError('手性指数不能同时为零。')
        args=['--create','nanotube',p['bond'],p['m'],p['n']]+species(p['species'],[1,2])+[output]
    elif key=='tube_vacuum':args=[previous(),'-cell','add',p['vacuum'],'x','-cell','add',p['vacuum'],'y','-center','com',output]
    elif key=='alloy':
        host=species(param(steps,'cell')['species'],[1])[0];solute=species(p['solute'],[1])[0]
        if host==solute:raise ValueError('溶质元素必须与基体不同。')
        args=[previous(),'-select','random',f"{p['percent']}%",host,'-substitute',host,solute,'-select','all',output]
    elif key=='vacancy':
        if p['number']>=summary()['count']:raise ValueError('删除数量必须小于当前原子总数。')
        args=[previous(),'-select','random',p['number'],'any','-rmatom','select',output]
    elif key=='interstitial':
        if p['index']>summary()['count']:raise ValueError('参考原子编号超出当前原子数。')
        args=[previous(),'-add-atom',species(p['species'],[1])[0],'near',p['index'],output]
    elif key=='dislocation':
        if abs(p['x1']-p['x2'])<.05:raise ValueError('两条位错位置过近；请增加间距。')
        b=param(steps,'cell')['a']/math.sqrt(2);args=[previous()]
        for x,sign in [(p['x1'],1),(p['x2'],-1)]:
            args+=['-dislocation',f'{x}*box',f"{p['y']}*box",'edge' if model_id=='edge' else 'screw','z','y',sign*b]
            if model_id=='edge':args+=[p['nu']]
        args+=[output]
    elif key=='loop':
        dims=np.diag(np.array(summary()['cell'])[:,:3])
        if p['radius']>=min(dims[0],dims[2])*.45:raise ValueError('位错环半径太大；请先扩展 X、Z 尺寸。')
        args=[previous(),'-dislocation','loop','0.5*box','0.51*box','0.5*box','y',p['radius'],param(steps,'cell')['a']/math.sqrt(2),0,0,p['nu'],output]
    elif key=='fault':args=[previous(),'-shift','above',f"{p['plane']}*box",'y',param(steps,'cell')['a']/math.sqrt(6),0,0,output]
    elif key=='crack':args=[previous(),'-crack',p['mode'],p['condition'],p['K'],'0.51*box','0.51*box','z','y',p['mu'],p['nu'],output]
    elif key=='strain':args=[previous(),'-deform',p['direction'],p['epsilon']]+([p['nu']] if len(p['direction'])==1 else [])+[output]
    elif key=='cell_b':args=['--create','fcc',param(steps,'cell')['a']]+species(p['species'],[1])+[output]
    elif key=='expand_b':
        e=param(steps,'expand');args=[out('cell_b'),'-duplicate',e['nx'],e['ny'],e['nz'],output]
    elif key=='merge':args=['--merge','z',2,out('expand'),out('expand_b'),output]
    elif key=='check':return [],{}
    elif key=='export':
        cell=np.array(summary()['cell'])[:,:3];tilted=not np.allclose(cell,np.diag(np.diag(cell)))
        args=[previous()]+(['-unskew'] if p['format']=='lmp' and tilted else [])+[output]
    else:raise ValueError('未知步骤 '+key)
    if any(x is None for x in args):raise ValueError('请先完成前置步骤。')
    return [str(a) for a in args],files
