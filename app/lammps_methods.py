"""Auditable LAMMPS method templates; not an unrestricted script executor."""
import json
from pathlib import Path
ROOT=Path(__file__).parent/'lammps-knowledge'
TEMPLATES=[
 {'id':'region_geometry','title':'用晶格和几何区域生成原子','when':'球 颗粒 region 几何','method':'units/atom_style/boundary → lattice → region → create_box → create_atoms → mass → write_data。区分units box和lattice。','requires':['元素晶格常数','质量','盒边界能容纳几何'],'sources':['lattice','region','create_box','create_atoms','write_data'],'script':'units metal\natom_style atomic\nboundary f f f\nlattice fcc 3.615\nregion sim block 0 40 0 40 0 40 units box\ncreate_box 1 sim\nregion particle sphere 20 20 20 10 units box\ncreate_atoms 1 region particle\nmass 1 63.546\nwrite_data copper_sphere.data nocoeff\n','status':'可执行：Atomsk母体 → LAMMPS区域裁剪；保留模板中的create_atoms参考示例'},
 {'id':'append_component','title':'保留已有模型并追加第二组件','when':'添加 组合 基底 表面 merge','method':'先统一盒和单位→首次read_data预留类型→第二次read_data add append并设置type offset和shift→核对旧坐标/原子数→write_data。每个组件的type映射必须单独记录。','requires':['两个atomic风格data文件','类型数和质量一致映射','公共盒和定位量'],'sources':['read_data','write_data','change_box'],'script':'units metal\natom_style atomic\nboundary f f f\nread_data base.data extra/atom/types 1 group original\nread_data component.data add append offset 1 0 0 0 0 shift 0 0 ${dz} group added\nwrite_data combined.data nocoeff\n','status':'可执行：自动计算类型offset和实际间距；保留旧原子坐标'},
 {'id':'wave_surface','title':'对已有片层施加正弦位移','when':'波浪 正弦 曲面 波状 sine','method':'Atomsk先生成平面片层并导出data；LAMMPS read_data→atom-style位移变量→displace_atoms→write_data。振幅和波长用Å；先扩大Z盒容纳位移。几何波纹不等于平衡构型。','requires':['片层data','振幅A','波长lambda','Z盒边界'],'sources':['variable','displace_atoms','change_box','read_data'],'script':'units metal\natom_style atomic\nboundary p p f\nread_data sheet.data\nvariable amp equal ${amplitude}\nvariable wavelength equal ${wavelength_A}\nvariable wave atom "v_amp*sin(2*PI*x/v_wavelength)"\ndisplace_atoms all move 0 0 v_wave units box\nwrite_data waved.data nocoeff\n','status':'可执行：自动扩大盒、按坐标公式逐原子验收；不代表弛豫'},
 {'id':'relax_interface','title':'几何建模后的能量最小化','when':'弛豫 能量 优化 minimize','method':'Atomsk创建/合并→LAMMPS读取→确认units、atom_style和全体系势函数/交互项→设置约束→minimize→检查能量、力、停止原因及结构。缺少适配势不能用虚构势或删除原子代替。','requires':['覆盖全部元素及交互的势','类型到元素映射','固定区域/边界','收敛阈值'],'sources':['Howto_FFgeneral','pair_style','pair_coeff','minimize','min_style','fix_box_relax'],'script':'units metal\natom_style atomic\nread_data geometry.data\n# REQUIRED: validated pair_style and pair_coeff for every type\n# REQUIRED: explicit boundary and fixed-group policy\nmin_style cg\nminimize 1.0e-8 1.0e-6 1000 10000\nwrite_data relaxed.data\n','status':'可执行范围：纯Cu、随LAMMPS分发的Cu_u3.eam示例；其他体系未开放自动弛豫。实际收敛指标写入报告'}]

def retrieve(query):
    q=query.lower();selected=[t for t in TEMPLATES if any(w in q for w in t['when'].split())]
    if not selected:selected=TEMPLATES[:1]
    return {'execution_status':'本机已接入项目专用LAMMPS 22Jul2025。通过受控模板执行，禁止模型输出任意脚本；成功以运行检查记录为准。','division':'Atomsk:晶胞、定向、缺陷、多晶和格式转换；LAMMPS:区域生成、按变量位移、数据追加、在有效势下弛豫。两者交换data时核对units、atom_style、type/element、盒和边界。','templates':[{**t,'sources':['https://docs.lammps.org/'+x+'.html' for x in t['sources']]} for t in selected]}
if __name__=='__main__':
 ROOT.mkdir(exist_ok=True)
 (ROOT/'templates.json').write_text(json.dumps(TEMPLATES,ensure_ascii=False,indent=2),encoding='utf-8')
 for t in TEMPLATES:(ROOT/(t['id']+'.in')).write_text(t['script'],encoding='utf-8')
 (ROOT/'methods.md').write_text('# Atomsk 与 LAMMPS 联合建模\n\n'+retrieve('')['division']+'\n\n本机已通过四类执行器验收；本目录.in是方法参考，实际执行脚本由软件按核验参数生成在每个项目中。纯Cu弛豫采用示例EAM，不保证满足任意研究需求或全部收敛阈值。\n\n'+'\n\n'.join('## '+t['title']+'\n'+t['method']+'\n\n前提：'+'；'.join(t['requires'])+'\n\n'+t['status'] for t in TEMPLATES),encoding='utf-8')
