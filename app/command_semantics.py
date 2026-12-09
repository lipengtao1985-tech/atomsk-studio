"""Deterministic minimum arity and common semantic rules, keyed by manual ID.
These rules do not claim to validate every syntax variant or physical premise.
"""
import math,re
MINIMUM={'addatom':3,'addshells':1,'alignx':0,'bindshells':0,'cell':3,'center':1,'crack':9,'cut':3,'deform':2,'disloc':6,'disturb':1,'duplicate':3,'fix':1,'fractional':0,'mirror':2,'options':1,'orient':6,'orthocell':0,'properties':1,'rebox':0,'reducecell':0,'rmatom':1,'rmd':1,'rmprop':1,'rmshells':1,'roll':3,'rotate':2,'roundoff':2,'select':1,'separate':2,'shift':3,'sort':1,'spacegroup':1,'stress':1,'substitute':2,'swap':2,'torsion':2,'unit':2,'unskew':0,'velocity':1,'wrap':0}
def number(x):
    try:v=float(x)
    except (TypeError,ValueError):raise ValueError('需要数值：'+str(x))
    if not math.isfinite(v):raise ValueError('禁止非有限数值')
    return v

def check(argv,known,files):
    warnings=[]
    analysis=['--density','--edm','--electronic-polarization','--local-symmetry','--nye','--rdf']
    if any(a in argv for a in analysis) and '-wrap' not in argv:
        raise ValueError('分析模式在本机需要显式 -wrap，避免进入交互询问；请核对周期边界后加入')
    for i,a in enumerate(argv):
        if a not in known:continue
        entry=known[a];key=entry['id'].removeprefix('option_')
        if not entry['id'].startswith('option_'):continue
        rest=[]
        for t in argv[i+1:]:
            if t in known:break
            rest.append(t)
        if len(rest)<MINIMUM.get(key,0):raise ValueError(a+' 缺少必要参数')
        if key in ['options','properties'] and rest[0] not in files:raise ValueError(a+' 参数文件必须声明为输入')
        if key=='duplicate':
            for x in rest[:3]:
                if not number(x).is_integer():raise ValueError('扩胞数必须为整数（允许负数和零）')
        if key=='cell' and (rest[0] not in ['add','rm','set'] or rest[2] not in ['H1','H2','H3','x','y','z','xy','xz','yx','yz','zx','zy','xyz']):raise ValueError('cell 操作或方向错误')
        if key=='cell':number(rest[1])
        if key in ['rmd','velocity','disturb'] and number(rest[0])<0:raise ValueError(a+' 不能为负数')
        if key=='deform':
            if rest[0] not in ['x','y','z','xy','xz','yz','yx','zx','zy']:raise ValueError('应变方向错误')
            if rest[0] in ['x','y','z'] and number(rest[1])<=-1:raise ValueError('应变使晶胞长度非正')
            number(rest[1])
        if key in ['cut','mirror']:
            if key=='cut' and rest[0] not in ['above','below']:raise ValueError('切割侧错误')
        if key=='spacegroup' and re.fullmatch(r'\d+',rest[0]) and not 1<=int(rest[0])<=230:raise ValueError('空间群编号范围 1—230')
        if key=='disloc':
            if rest[2] in ['screw','edge','edge_add','edge_rm'] and rest[3]==rest[4]:raise ValueError('位错线与滑移面法向不能相同')
            if rest[2] in ['edge','edge_add','edge_rm']:
                if len(rest)<7:raise ValueError('刃位错缺少泊松比')
                if not -1<number(rest[6])<.5:raise ValueError('各向同性泊松比应在 (-1,0.5)')
        warnings.append({'command':a,'source':entry['doc'],'checks':'minimum arity and implemented semantic rules; native execution still required'})
    return warnings
