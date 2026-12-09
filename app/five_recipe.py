"""Five-stage general construction. Plans contain argv arrays, never shell code."""
import math,copy
from pathlib import Path
import numpy as np

SHAPES=['保持超胞','三维多晶','柱状多晶','双晶粒界面','FCC (111) 孪晶界','同晶格异质双层','导入第二相拼接','薄膜 / 自由表面','球形颗粒','圆柱纳米线','球形孔洞','空心圆柱','基底纳米柱','纳米柱阵列','FCC 层错','均匀应变']
FORMATS=['cfg','lmp','xsf','xyz','cif','pos','pdb']

def definition(field,stage,lattices):
    f=field
    return dict(id='five_step',title='五步通用建模',category='通用工作流',summary='元素与晶体 → 超胞 → 结构与界面 → 几何清理 → 多格式导出',caution='结构参数由操作者确认。几何清理不等同于能量最小化；输出格式可能不保留所有辅助属性。',steps=[
        stage('foundation','基础晶体与元素','选择晶格及占位元素；随机固溶体在扩胞后按组分置换。也可导入已有晶胞。',[
            f('source','晶胞来源','内置晶格','choice',choices=['内置晶格','导入结构']),f('input','导入文件路径','-','text'),
            f('material','材料构造','单元素 / 有序占位','choice',choices=['单元素 / 有序占位','随机多元素固溶体']),
            f('lattice','基础晶格','fcc','choice',choices=list(lattices)),f('species','元素顺序 / 晶格占位','Cu','text'),f('fractions','原子百分比（与元素顺序一致）','100','text'),
            f('a','晶格常数 a / Å（示例值，需核实）',3.615),f('c','晶格常数 c / Å',5.21),
            f('orientation','定向方式','默认晶向','choice',choices=['默认晶向','指定立方晶向']),f('axes','X / Y / Z 晶向','[100] [010] [001]','text'),
            f('orthogonal','周期等价正交化','是','choice',choices=['是','否'])],source='mode_create.html'),
        stage('supercell','构建大晶胞','沿晶胞基矢重复；目标尺寸/数量换算为整数重复数，不使用拉伸凑尺寸。',[
            f('method','扩胞方式','指定重复数','choice',choices=['指定重复数','最小基矢长度','近似目标原子数']),
            *[f(k,label,8,'int',-500,500) for k,label in [('nx','第一基矢重复数（负数先镜像）'),('ny','第二基矢重复数'),('nz','第三基矢重复数')]],
            *[f(k,label,60) for k,label in [('lx','第一基矢目标长度 / Å'),('ly','第二基矢目标长度 / Å'),('lz','第三基矢目标长度 / Å')]],
            f('target','目标原子数（至少达到，等比例扩胞）',100000,'int',1,100000000),f('threads','计算线程数',4,'int',1,64)],source='option_duplicate.html'),
        stage('structure','结构、界面与形貌','基于官网典型构建方法组合操作；多晶使用基础晶胞及当前大晶胞尺寸重新填充。',[
            f('kind','模型类型','保持超胞','choice',choices=SHAPES),f('finish_shape','晶粒组织后的追加形貌','不追加','choice',choices=['不追加','薄膜 / 自由表面','球形颗粒','圆柱纳米线','球形孔洞']),f('grains','晶粒数',8,'int',2,500),f('angle','双晶粒总转角 / 度',20,minimum=.01,maximum=180),
            f('radius','外半径 / Å',10),f('inner','内半径 / Å',5),f('base','基底厚度 / Å',5),f('vacuum','新增真空总厚度 / Å',20,minimum=0),
            f('second','第二层元素','Ni','text'),f('second_file','第二相结构文件','-','text'),f('axis','拼接方向','z','choice',choices=['x','y','z']),
            f('strain_axis','应变分量','x','choice',choices=['x','y','z','xy','xz','yz']),f('epsilon','工程应变',.02,minimum=-.4,maximum=.4)],source='mode_merge.html'),
        stage('cleanup','表面与界面几何清理','按作用区域删除重叠原子；保留前一步结构，显示数量和组成变化。不自动删除低配位表面原子。',[
            f('action','清理方式','仅检查，不删除','choice',choices=['仅检查，不删除','清除过近原子','保留指定厚度区间','删除盒外原子']),
            f('cutoff','最小允许间距 / Å（需按材料确认）',.2,minimum=0,maximum=20),
            f('scope','去重作用范围','整个模型','choice',choices=['整个模型','指定界面带','两端表面带']),f('axis','区域法向','z','choice',choices=['x','y','z']),
            f('lower','下边界 / 盒长',.4,minimum=0,maximum=1),f('upper','上边界 / 盒长',.6,minimum=0,maximum=1),
            f('wrap','清理前周期包裹','是','choice',choices=['是','否'])],source='option_rmd.html'),
        stage('export','选择格式并导出','主格式及附加格式分别输出到当前工程，保留完整原子。XYZ 不保留晶胞；不同格式的属性支持不同。',[
            f('format','主要格式','lmp','choice',choices=FORMATS),f('extra','附加格式（空格分隔，或 none）','cfg xyz','text')],source='formats.html')])

def repeats(p,summary):
    cell=np.array(summary['cell'])[:,:3];lengths=np.linalg.norm(cell,axis=0)
    if p['method']=='指定重复数':
        n=[int(p[k]) for k in ['nx','ny','nz']]
        if 0 in n:raise ValueError('重复数不能为 0；负数表示镜像后重复。')
    elif p['method']=='最小基矢长度':n=[math.ceil(p[k]/lengths[i]-1e-12) for i,k in enumerate(['lx','ly','lz'])]
    else:
        k=max(1,math.ceil((p['target']/summary['count'])**(1/3)-1e-12));n=[k]*3
    return n,int(summary['count']*math.prod(abs(k) for k in n))

def composition(p,species):
    sp=species(p['species'])
    if len(set(sp))!=len(sp):raise ValueError('固溶体元素不能重复。')
    try:fractions=[float(x) for x in p['fractions'].split()]
    except ValueError:raise ValueError('组分请输入空格分隔的原子百分比。')
    if len(fractions)!=len(sp) or any(not math.isfinite(x) or x<=0 for x in fractions) or not math.isclose(sum(fractions),100,abs_tol=1e-6):raise ValueError('元素与百分比必须一一对应，各项大于 0 且总和为 100%。')
    return sp,fractions

def alloy_options(p,species):
    if p['material']!='随机多元素固溶体' or p['source']!='内置晶格':return []
    sp,fr=composition(p,species);args=[];remaining=100.
    for element,percent in zip(sp[1:],fr[1:]):
        args+=['-select','random',f'{100*percent/remaining:.12g}%',sp[0],'-substitute',sp[0],element,'-select','all'];remaining-=percent
    return args

def build_plan(steps,index,output,helpers):
    lattices,species,axes_valid=helpers;s=steps[index];p=s['params'];key=s['key'];plan=[];files={}
    foundation=steps[0]['params'];prev=steps[index-1]['output'] if index else None;data=steps[index-1].get('summary') if index else None
    def native(args):plan.append(dict(tool='atomsk',args=list(map(str,args))))
    def helper(args):plan.append(dict(tool='python',args=list(map(str,args))))
    def temp(label):return Path(output).stem+'_'+label+'.cfg'
    def dims():
        cell=np.array(data['cell'])[:,:3]
        if not np.allclose(cell,np.diag(np.diag(cell)),atol=1e-7) or np.any(np.diag(cell)<=0):raise ValueError('此操作要求正向正交盒子；请在第一步启用周期等价正交化，并采用正重复数。')
        return np.diag(cell)
    if key=='foundation':
        tail=['-orthogonal-cell'] if p['orthogonal']=='是' else []
        if p['source']=='导入结构':
            path=Path(p['input'])
            if not path.is_file():raise ValueError('请先选择可读取的结构文件。')
            suffix=path.suffix if path.suffix.isascii() else '.cfg';local=Path(output).stem+'_input'+suffix
            helper(['copy',str(path.resolve()),local]);native([local,*tail,output])
        else:
            count,allowed=lattices[p['lattice']]
            if p['material']=='随机多元素固溶体':
                sp,_=composition(p,species)
                if 1 not in allowed:raise ValueError('随机置换需要可由单一元素建立的母晶格。')
                sp=sp[:1]
            else:sp=species(p['species'],allowed)
            args=['--create',p['lattice'],p['a']]+([p['c']] if count==2 else [])+sp
            if p['orientation']=='指定立方晶向':
                if count!=1:raise ValueError('此定向入口适用于立方晶格；六方晶向请使用完整功能区或导入定向晶胞。')
                args+=['orient',*axes_valid(p['axes'])]
            native([*args,*tail,output])
    elif key=='supercell':
        n,total=repeats(p,data)
        if total>100000000:raise ValueError('预计原子数超过本入口的 1 亿上限，请减小重复数。')
        native([prev,'-duplicate',*n,*alloy_options(foundation,species),output])
    elif key=='structure':
        kind=p['kind']
        if kind=='保持超胞':native([prev,output])
        elif kind in ['三维多晶','柱状多晶','双晶粒界面']:
            length=dims();nodes=f'box {length[0]} {length[1]} {length[2] if kind!="柱状多晶" else 0}\n'
            if kind=='双晶粒界面':
                for x,angle in [(.25,-p['angle']/2),(.75,p['angle']/2)]:nodes+=f'node {length[0]*x} {length[1]*.5} {length[2]*.5} 0 0 {angle}\n'
            else:nodes+=f"random {p['grains']}\n"
            name=Path(output).stem+'_nodes.txt';files[name]=nodes
            target=temp('column') if kind=='柱状多晶' else output
            native(['--polycrystal',steps[0]['output'],name,target,'-wrap',*alloy_options(foundation,species)])
            if kind=='柱状多晶':
                # The 2D tessellation has the seed's Z period; duplicate by the requested supercell ratio.
                z0=np.array(steps[0]['summary']['cell'])[2,2];nz=max(1,round(length[2]/z0));native([target,'-duplicate',1,1,nz,output])
        elif kind in ['FCC (111) 孪晶界','FCC 层错']:
            if foundation['source']!='内置晶格' or foundation['lattice']!='fcc' or foundation['orientation']!='指定立方晶向' or foundation['axes'].split()!=['[11-2]','[111]','[1-10]']:raise ValueError('此模板要求 FCC、指定晶向 X=[11-2] Y=[111] Z=[1-10]。可点击“应用所选模型的晶向要求”，再从第一步重建。')
            if kind=='FCC 层错':native([prev,'-shift','above','0.51*box','y',foundation['a']/math.sqrt(6),0,0,'-wrap',output])
            else:
                native([prev,'-mirror',0,'y','-wrap',temp('mirror')]);native(['--merge','y',2,prev,temp('mirror'),output])
        elif kind=='同晶格异质双层':
            host=list(data['composition'])
            if len(host)!=1:raise ValueError('同晶格双层模板要求单元素第一层；复杂第二相请使用“导入第二相拼接”。')
            second=species(p['second'],[1])[0]
            if second==host[0]:raise ValueError('第二层元素应与第一层不同。')
            native([prev,'-substitute',host[0],second,temp('second')]);native(['--merge',p['axis'],2,prev,temp('second'),output])
        elif kind=='导入第二相拼接':
            path=Path(p['second_file'])
            if not path.is_file():raise ValueError('请先选择第二相结构文件。')
            local=Path(output).stem+'_second_input'+(path.suffix if path.suffix.isascii() else '.cfg')
            helper(['copy',str(path.resolve()),local]);native([local,temp('second')]);helper(['interface',prev,temp('second'),p['axis']]);native(['--merge',p['axis'],2,prev,temp('second'),output])
        elif kind=='均匀应变':native([prev,'-deform',p['strain_axis'],p['epsilon'],*([0] if len(p['strain_axis'])==1 else []),output])
        else:
            length=dims();r=p['radius'];args=[prev];vacuum_axes='';v=p['vacuum']
            if kind=='薄膜 / 自由表面':vacuum_axes='z'
            elif kind in ['球形颗粒','球形孔洞']:
                if r>=min(length)/2:raise ValueError('球半径须小于盒子最短边长的一半。')
                args+=['-select','out' if kind=='球形颗粒' else 'in','sphere','0.5*box','0.5*box','0.5*box',r,'-rmatom','select','-select','all'];vacuum_axes='xyz' if kind=='球形颗粒' else ''
            elif kind in ['圆柱纳米线','空心圆柱']:
                if r>=min(length[:2])/2:raise ValueError('圆柱外半径过大。')
                args+=['-select','out','cylinder','z','0.5*box','0.5*box',r,'-rmatom','select','-select','all'];vacuum_axes='xy'
                if kind=='空心圆柱':
                    if p['inner']>=r:raise ValueError('内半径必须小于外半径。')
                    args+=['-select','in','cylinder','z','0.5*box','0.5*box',p['inner'],'-rmatom','select','-select','all']
            elif kind in ['基底纳米柱','纳米柱阵列']:
                if r>=min(length[0],length[2])/2 or p['base']>=length[1]:raise ValueError('柱半径或基底厚度超出盒子。')
                args+=['-select','out','cylinder','y','0.5*box','0.5*box',r,'-cut','above',p['base'],'y','-select','all']
                if kind=='纳米柱阵列':args+=['-duplicate',2,1,2]
                vacuum_axes='y'
            else:raise ValueError('未知结构类型')
            for axis in vacuum_axes:args+=['-cell','add',v,axis]
            if vacuum_axes:args+=['-shift',*[v/2 if a in vacuum_axes else 0 for a in 'xyz']]
            native([*args,output])
    elif key=='cleanup':
        args=[prev];action=p['action'];lo=p['lower'];hi=p['upper'];axis=p['axis']
        if action!='仅检查，不删除' and p['wrap']=='是':args+=['-wrap']
        if action=='清除过近原子':
            if p['scope']!='整个模型':
                dims()
                if lo>=hi:raise ValueError('区域下边界必须小于上边界。')
                if p['scope']=='指定界面带':args+=['-select','above',f'{lo}*box',axis,'-select','intersect','below',f'{hi}*box',axis]
                else:args+=['-select','below',f'{lo}*box',axis,'-select','add','above',f'{hi}*box',axis]
            args+=['-remove-doubles',p['cutoff'],'-select','all']
        elif action=='保留指定厚度区间':
            dims()
            if lo>=hi:raise ValueError('保留区间下边界必须小于上边界。')
            args+=['-cut','below',f'{lo}*box',axis,'-cut','above',f'{hi}*box',axis]
        elif action=='删除盒外原子':
            if p['wrap']=='是':raise ValueError('删除盒外原子时请关闭周期包裹，否则盒外原子会先移回盒内。')
            args+=['-select','out','cell','-rmatom','select','-select','all']
        native([*args,output])
    elif key=='export':
        formats=list(dict.fromkeys([p['format']]+([] if p['extra']=='none' else p['extra'].split())))
        if any(f not in FORMATS for f in formats):raise ValueError('附加格式仅支持：'+' '.join(FORMATS))
        cell=np.array(data['cell'])[:,:3];tilted=not np.allclose(cell,np.diag(np.diag(cell)))
        for fmt in formats:
            target=str(Path(output).with_suffix('.'+fmt))
            if fmt=='pos':helper(['check_poscar'])
            native([prev,*(['-unskew'] if fmt=='lmp' and tilted else []),*(['-sort','species','pack'] if fmt=='pos' else []),target])
            if fmt=='pos':helper(['collect_poscar',target])
    else:raise ValueError('未知五步阶段')
    if key=='structure' and p['kind'] in ['保持超胞','三维多晶','柱状多晶','双晶粒界面'] and p.get('finish_shape','不追加')!='不追加':
        intermediate=temp('organization')
        for item in plan:item['args']=[intermediate if x==output else x for x in item['args']]
        follow=copy.deepcopy(steps);follow[index-1]['output']=intermediate;follow[index]['params'].update(kind=p['finish_shape'],finish_shape='不追加')
        tail,more=build_plan(follow,index,output,helpers);plan.extend(tail);files.update(more)
    return plan,files
