"""Small, executable adaptations; original tutorials remain on the official site."""
import copy

def register(models, seed, orientation, expand, stage, field, model):
    sources={}
    def add(key,title,steps,url,note):
        model(key,title,'官网教程 · 分步实例',note,steps,'官网方法的缩小尺寸改编；参数不是材料数据库，输出需进一步弛豫与结构分析。')
        m=models[-1];m['source_url']='https://atomsk.univ-lille.fr/'+url;m['adaptation']=note;m['reviewed']='2026-11-16'
        for s in m['steps']:s['source_url']=m['source_url']
    add('official_twin','Al (111) 孪晶界',[seed('fcc','Al',4.02,fixed=True),orientation('[11-2] [111] [1-10]',True),expand(nx=3,ny=8,nz=3),stage('official_mirror','镜像第二晶体','绕 Y=0 镜像并包裹回盒子。',source='option_mirror.html'),stage('official_twin_merge','拼接孪晶','沿 Y 拼接原晶体和镜像晶体；周期边界处还有一个界面。',source='mode_merge.html')],'tutorial_twin.php','晶胞 → {111} 定向 → 扩胞 → 镜像 → 拼接。Z 轴采用右手系等价方向。')
    for shape,label in [('box','方柱'),('cylinder','圆柱')]:
        for array in [False,True]:
            steps=[seed('fcc','Au',4.08,fixed=True),expand(),stage('official_pillar','雕刻纳米柱并保留基底','只裁掉柱外且高于基底的原子；柱轴为 Y。',[field('shape','截面',shape,'choice',choices=[shape]),field('radius','圆柱半径 / Å',9),field('base','基底厚度 / Å',6)],source='option_cut.html')]
            if array:steps.append(stage('official_array','复制纳米柱阵列','沿 X、Z 各复制两次，基底保持连续。',source='option_duplicate.html'))
            add('official_'+shape+('_array' if array else '_pillar'),'Au 基底'+label+('阵列' if array else ''),steps,'tutorial_nanopillars.php','从 Au 晶胞扩展、组合选择与切割；将教程尺寸缩小以便逐步学习。')
    add('official_boolean','双球组合纳米颗粒',[seed('fcc','Al',4.046,fixed=True),expand(),stage('official_boolean','组合两个球形区域','以并集、交集、差集或异或定义保留区域，再删除其余原子。',[field('operation','区域运算','add','choice',choices=['add','intersect','rm','xor']),field('radius','两球半径 / Å',12)],source='option_select.html')],'tutorial_select.php','两个球心分别位于 X=0.35L 与 0.65L；可比较四种布尔选择结果。')

def command(key,p,previous,out,summary):
    if key=='official_mirror':return [previous,'-mirror',0,'Y','-wrap',out]
    if key=='official_twin_merge':return ['--merge','Y',2,summary('expand'),previous,out]
    if key=='official_array':return [previous,'-duplicate',2,1,2,out]
    if key=='official_pillar':
        dims=summary('dimensions')
        if p['base']>=dims[1] or p['radius']>=min(dims[0],dims[2])/2:raise ValueError('基底厚度或柱半径超出当前晶胞。')
        shape=['box','0.2*box','-INF','0.2*box','0.8*box','INF','0.8*box'] if p['shape']=='box' else ['cylinder','Y','0.5*box','0.5*box',p['radius']]
        return [previous,'-select','out',*shape,'-cut','above',p['base'],'Y','-select','all',out]
    if key=='official_boolean':
        dims=summary('dimensions')
        if p['radius']>=min(dims)*.5:raise ValueError('球半径应小于半个盒子边长。')
        return [previous,'-select','in','sphere','0.35*box','0.5*box','0.5*box',p['radius'],'-select',p['operation'],'in','sphere','0.65*box','0.5*box','0.5*box',p['radius'],'-select','invert','-rmatom','select',out]
    raise ValueError('未知官网步骤')
