"""Source-bound lowering of named, explicit tool workflows (not free-form inference).

Returns None unless every active construction sentence is understood. Unmapped
scientific/reporting requirements remain visible for review. Never executes code.
"""
import re,copy
N=r'([+−-]?\d+(?:\.\d+)?)'
NAME=r'([A-Za-z_][A-Za-z0-9_:-]*)'

def compile_workflow(query):
    from explicit_fragment import compile_fragment
    from constructor_normalization import normalize
    if 'polycrystal_cnt' not in query or '使用pymatgen' not in query:return None
    fragments=[x.strip() for x in re.split(r'[。；;\n]+',query) if x.strip()]
    operations=[];sources=[];covered=set();current=None
    def emit(i,op,target,params,name=None):
        item=dict(op=op,target=target,params=params)
        if name:item['name']=name
        operations.append(item);sources.append([i]);covered.add(i)
        return item
    def put(i,**params):
        current['params'].update(params);sources[operations.index(current)].append(i);covered.add(i)
    for i,t in enumerate(fragments):
        if re.search(r'^第.+部分[：:]|^[总]?原则[：:]$',t):continue
        named=re.search(r'(?:名称为|名为)\s*'+NAME,t)
        if '使用polycrystal_cnt' in t and named:
            current=emit(i,'polycrystal_cnt','new',{},named[1]);continue
        interface=re.search(r'([A-Z][a-z]?)\((\d)(\d)(\d)\)/([A-Z][a-z]?)\((\d)(\d)(\d)\)',t)
        if '使用pymatgen' in t and named and interface:
            a=interface.groups();current=emit(i,'pmg_interface','new',dict(material=a[0],film=a[4],miller=list(map(int,a[1:4])),film_miller=list(map(int,a[5:8])),periodic=False),named[1]);continue
        bulk=compile_fragment(t,i)
        if bulk and named:
            current=emit(i,bulk['op'],'new',bulk['params'],named[1]);current['params']['periodic']=False;continue
        if current and current['op']=='polycrystal_cnt':
            m=re.search(r'模拟盒\s*'+N+r'[×x]'+N+r'[×x]'+N+r'\s*Å',t)
            if m:put(i,box=[float(x) for x in m.groups()]);continue
            m=re.search(r'(\d+)个Voronoi晶粒.*?(\d+)个BCC Fe.*?(\d+)个FCC Cu',t)
            if m:
                total,fe,cu=map(int,m.groups())
                if fe!=cu or total!=fe+cu:return None
                put(i,grains=total);continue
            m=re.search(r'随机种子\s*(\d+)',t)
            if m:put(i,seed=int(m[1]));continue
            m=re.search(r'\((\d+),(\d+)\)单壁碳纳米管',t)
            if m:put(i,chirality=list(map(int,m.groups())));continue
            if re.search(r'Fe晶格常数|C—C键长|孔半径|晶界进行',t):
                # Source-bound length/unit bindings shared with the plan normalizer.
                sources[operations.index(current)].append(i);covered.add(i);continue
        if current and current['op']=='pmg_interface':
            m=re.search(r'目标厚度均为\s*'+N+r'\s*Å',t)
            if m:put(i,thickness=float(m[1]),film_thickness=float(m[1]));continue
            m=re.search(r'面内重复\s*(\d+)[×x](\d+)',t)
            if m:put(i,repeat=[int(m[1]),int(m[2]),1]);continue
            m=re.search(r'最大匹配应变\s*'+N+r'%',t)
            if m:put(i,max_strain=float(m[1])/100);continue
            m=re.search(r'(?:界面间距|表面间距)(?:也为|为)?\s*'+N+r'\s*Å',t)
            if m:
                value=float(m[1])
                if 'gap' in current['params'] and current['params']['gap']!=value:return None
                put(i,gap=value);continue
        m=re.search(r'使用atomman，仅在'+NAME+r'中心附近删除一个\w+原子',t)
        if m:emit(i,'am_vacancy',m[1],{});continue
        if current and current['op']=='atomsk_bulk' and '初始表面间距' in t:
            m=re.search(r'初始表面间距\s*'+N+r'\s*Å',t)
            if m and '上方' in t:put(i,gap=float(m[1]),axis='z',side=1);continue
        m=re.search(r'对'+NAME+r'进行球形裁剪.*自身包围盒中心.*仅保留半径'+N+r'\s*Å',t)
        if m:emit(i,'crop_region',m[1],dict(shape='sphere',keep='inside',radius=float(m[2])));continue
        m=re.search(r'仅将'+NAME+r'绕自身中心([xyz])轴旋转'+N+r'°',t)
        if m:emit(i,'rotate',m[1],dict(axis=m[2],angle=float(m[3].replace('−','-'))));continue
        m=re.search(r'将'+NAME+r'放置在'+NAME+r'的([+-])([xyz])侧，表面间距'+N+r'\s*Å',t)
        if m:emit(i,'place_relative',m[1],dict(reference=m[2],side=1 if m[3]=='+' else -1,axis=m[4],gap=float(m[5])));continue
        m=re.search(r'仅将'+NAME+r'沿([xyz])轴平移'+N+r'\s*Å',t)
        if m:
            vector=[0.,0.,0.];vector['xyz'.index(m[2])]=float(m[3].replace('−','-'))
            emit(i,'translate',m[1],dict(vector=vector));continue
        m=re.fullmatch(r'z_new\s*=\s*z_old\s*\+\s*'+N+r'\s*\*\s*sin\(2\*pi\*x/'+N+r'\)',t)
        if m:emit(i,'wave','all',dict(amplitude=float(m[1]),wavelength=float(m[2])));continue
        if re.search(r'导出LAMMPS atomic data和扩展XYZ',t):
            emit(i,'export','all',dict(format='lammps-data'));emit(i,'export','all',dict(format='xyz'));continue
        # Only known non-execution prose is permitted to remain as review.
        if re.search(r'^(?:\d+\.\s*)?(?:请实际构建|不要|不能|不得|不使用|不运行|不重复|不做|未指定|使用对象名称|总原则|所有尺寸|后续操作|保存|报告|验证|逐原子验证|初始界面间距|对不能|发现错误|该对象包含|这个构造器|使用LAMMPS对最终)',t):continue
        if re.fullmatch(r'-?\s*保留base全部原子',t):continue
        return None
    if not operations or not any(o['op']=='wave' for o in operations):return None
    plan=dict(summary='按原文编译明确的分步工具指令；未映射的科学要求单列待核对。',operations=operations)
    repairs=normalize(query,plan)
    from tool_planner import validate
    validate(plan)
    requirements=[]
    for op,indices in zip(operations,sources):
        requirements.append(dict(kind='operation',source_index=indices[0],quote='；'.join(fragments[j] for j in indices),op=op['op'],target=op['target'],params=copy.deepcopy(op['params']),origin='literal_parser'))
    for i,t in enumerate(fragments):
        if i not in covered:requirements.append(dict(kind='review',source_index=i,quote=t,op='',target='',params={}))
    return plan,requirements,repairs

