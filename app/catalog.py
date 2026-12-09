"""Inventory generated from the exact bundled Atomsk manual, not a hand-picked subset."""
from pathlib import Path
import json,re,hashlib

from paths import BASE,DOC
LABELS={
'average':'平均构型','cpprop':'复制属性','create':'创建晶体 / 纳米管','ddplot':'差分位移图','allinone':'合并轨迹帧','filelist':'批量文件列表','help':'帮助与版本','interactive':'交互命令 / 脚本','interpolate':'构型插值','matchid':'匹配原子编号','merge':'合并结构','normal':'格式转换','polycrystal':'Voronoi 多晶','oneinall':'拆分轨迹','unwrap':'展开轨迹','density':'密度分布','difference':'原子位移差','edm':'电偶极矩','epola':'电子极化','localsym':'局部对称性','nyetensor':'Nye 张量','rdf':'径向分布函数',
'addatom':'添加原子','addshells':'添加壳层','alignx':'晶胞对齐 X','bindshells':'核壳关联','cell':'修改晶胞','center':'居中','crack':'裂纹','cut':'切割','deform':'应变 / 剪切','disloc':'位错 / 位错环','disturb':'随机扰动','duplicate':'扩胞','fix':'固定原子','fractional':'分数坐标','mirror':'镜像','options':'读取选项文件','orient':'晶向旋转','orthocell':'正交晶胞','properties':'设置属性 / 弹性张量','rebox':'推断晶胞','reducecell':'约化晶胞','rmatom':'删除原子','rmd':'清理重叠','rmprop':'删除属性','rmshells':'删除壳层','roll':'卷曲','rotate':'旋转','roundoff':'数值舍入','select':'选择原子','separate':'分离过近原子','shift':'平移','sort':'排序','spacegroup':'空间群','stress':'施加应力','substitute':'替换元素','swap':'交换','torsion':'扭转','unit':'单位换算','unskew':'消除盒子倾斜','velocity':'速度分布','wrap':'周期包裹',
'ig':'忽略已有文件','lang':'界面语言','log':'日志文件','Nthreads':'计算线程','ow':'覆盖策略','verb':'日志详细度','configfile':'配置文件'}

def build():
    from bs4 import BeautifulSoup
    entries=[]
    for prefix,kind in [('mode_','模式'),('option_','选项'),('progbe_','设置')]:
        for path in sorted(DOC.glob(prefix+'*.html')):
            soup=BeautifulSoup(path.read_text(encoding='utf-8'),'html.parser')
            key=path.stem[len(prefix):];title=soup.h2.get_text(' ',strip=True)
            syntax=[];active=False
            for el in soup.find_all(['h4','code']):
                if el.name=='h4':active=el.get_text(strip=True).lower()=='syntax'
                elif active:
                    text=el.get_text('',strip=False).strip()
                    if text not in syntax:syntax.append(text)
            examples=[re.sub(r'\s+',' ',el.get_text(' ',strip=True)) for el in soup.select('code.command')]
            entries.append(dict(id=path.stem,kind=kind,label=LABELS.get(key,title),title=title,syntax=syntax,examples=examples,doc=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    soup=BeautifulSoup((DOC/'formats.html').read_text(encoding='utf-8'),'html.parser')
    for tr in soup.select('tr'):
        link=tr.select_one('a[href*="format_"]');td=tr.select('td')
        if link is None or len(td)!=2:continue
        page=Path(link['href']).name
        entries.append(dict(id=Path(page).stem,kind='格式',label=link.get_text(' ',strip=True),title=tr.th.get_text(' ',strip=True),doc=page,syntax=[],examples=[],read=bool(td[0].select_one('img[alt="YES"]')),write=bool(td[1].select_one('img[alt="YES"]')),restrictions=[x.get_text(' ',strip=True) for x in td]))
    for page,label in [('overview.html','快速入门'),('box.html','BOX 表达式'),('tools.html','附带 Bash 工具说明'),('license.html','许可'),('examples.html','官方示例'),('faq.html','常见问题')]:
        entries.append(dict(id=Path(page).stem,kind='参考',label=label,title=label,doc=page,syntax=[],examples=[]))
    # The shipped help can expose aliases and variants absent from HTML.
    for file,kind in [('engine-options.txt','选项'),('engine-modes.txt','模式'),('engine-help.txt','设置')]:
        path=BASE/file
        if not path.exists():continue
        aliases={'--difference':'mode_difference','-def':'option_deform','-disloc':'option_disloc','-frac':'option_fractional','-prop':'option_properties','-shear':'option_deform','-unitcell':'option_unitcell','-rmatom':'option_rmatom','-rmd':'option_rmd','-rmprop':'option_rmprop','-rmshells':'option_rmshells','-sub':'option_substitute','-u':'option_unit','-roundoff':'option_roundoff'}
        for line in path.read_text(encoding='utf-8-sig',errors='replace').splitlines():
            line=line.strip()
            if kind=='模式':line=line.removeprefix('atomsk ').strip()
            if not re.match(r'^--?[A-Za-z][\w-]*(?:\s|$)',line):continue
            command=line.split()[0]
            found=next((e for e in entries if any(command==(s.removeprefix('atomsk ').split() or [''])[0] for s in e['syntax'])),None)
            if found is None:found=next((e for e in entries if e['id']==aliases.get(command)),None)
            syntax=('atomsk ' if kind=='模式' else '')+line
            if found:
                if syntax not in found['syntax']:found['syntax'].append(syntax)
            else:entries.append(dict(id='engine_'+command.lstrip('-'),kind=kind,label=command+'（程序帮助）',title=command,doc='overview.html',syntax=[syntax],examples=[],source=file))
    # Include the extended/special XYZ dialects as explicit output choices.
    for label in ['exyz','sxyz']:
        entries.append(dict(id='format_'+label,kind='格式',label=label,title=label,doc='format_xyz.html',syntax=[],examples=[],read=True,write=True,restrictions=['See XYZ manual','See XYZ manual']))
    for e in entries:
        if e['id']=='option_unitcell':
            e['label']='unitcell（旧文档；本机程序不支持）';e['unsupported']=True
    # Unique IDs also for the two documented applications of CFG.
    seen=set()
    for e in entries:
        if e['id'] in seen:e['id']+='_'+str(len(seen))
        seen.add(e['id'])
    result=dict(version='Beta 0.13.1',entries=entries)
    (BASE/'catalog.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    report={k:sum(e['kind']==k for e in entries) for k in ['模式','选项','设置','格式','参考']}
    report['syntax_variants']=sum(len(e['syntax']) for e in entries)
    report['missing_documentation']= [e['doc'] for e in entries if not (DOC/e['doc']).exists()]
    (BASE/'catalog-coverage.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True))

def load():return json.loads((BASE/'catalog.json').read_text(encoding='utf-8'))

def split_tokens(text):
    """Quotes group arguments; backslashes in Windows paths stay literal."""
    import shlex
    lex=shlex.shlex(text,posix=True);lex.whitespace_split=True;lex.commenters='';lex.escape=''
    return list(lex)

def validate_tokens(tokens):
    for token in tokens:
        if not isinstance(token,str) or '\x00' in token or '\n' in token or '\r' in token:raise ValueError('每个参数必须是单行文本。')
        if re.search(r'<[^>]+>|\.\.\.|…',token):raise ValueError('还有未填写的语法占位符：'+token)
        if token in ['[options]','[<formats>]']:raise ValueError('请删除可选占位符或替换为实际参数。')
    # Deterministic checks shared by expert composition and execution.
    import math
    numeric={'-duplicate':(3,True,False),'-dup':(3,True,False),'-rmd':(1,False,True),
             '-remove-doubles':(1,False,True),'-Nthreads':(1,True,True)}
    for i,token in enumerate(tokens):
        if token=='-unitcell':raise ValueError('本机 Atomsk 不支持旧版 -unitcell。')
        if token in numeric:
            count,integer,positive=numeric[token]
            values=tokens[i+1:i+1+count]
            if len(values)!=count:raise ValueError(token+' 缺少参数')
            for value in values:
                try:number=float(value)
                except ValueError:raise ValueError(token+' 参数必须为数值')
                if not math.isfinite(number) or integer and not number.is_integer() or positive and number<=0:
                    raise ValueError(token+' 参数必须为有限'+('正' if positive else '')+('整数' if integer else '数'))
    return tokens

if __name__=='__main__':build()
