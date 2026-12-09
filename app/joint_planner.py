"""Extract bounded template parameters; code and file paths are not model outputs."""
import re,json
from ai_planner import chat

def choose(query,model,session):
    lower=query.lower()
    mode='wave_surface' if any(x in lower for x in ['波浪','正弦','波状','sinus']) else 'relax_interface' if any(x in lower for x in ['弛豫','最小化','minimiz']) else 'region_geometry' if 'lammps' in lower and any(x in lower for x in ['球','sphere']) else None
    if mode is None:return None
    schema={'type':'object','properties':{'base_request':{'type':'string','maxLength':1500},'amplitude_A':{'type':'number','minimum':0,'maximum':100},'wavelength_A':{'type':'number','minimum':.1,'maximum':10000},'radius_A':{'type':'number','minimum':.1,'maximum':1000}},'required':['base_request','amplitude_A','wavelength_A','radius_A'],'additionalProperties':False}
    instructions={'wave_surface':'Atomsk只创建平面基体，波形由LAMMPS施加。base_request必须保留材料、面内尺寸和层数，去掉波形要求。默认振幅2Å，波长20Å。','region_geometry':'Atomsk只创建足够大的完整单晶块体，LAMMPS负责裁球。base_request需明确不裁剪且母体每个方向至少为2倍半径加4Å；球默认半径10Å。','relax_interface':'Atomsk只创建未弛豫几何结构，去掉弛豫要求。自动LAMMPS弛豫仅支持纯Cu示例EAM；不得更改用户材料。'}[mode]
    spec=chat(model,[{'role':'system','content':instructions+'将nm换算为Å；直径必须除2得到半径。只输出数值和基础建模要求，不输出命令。无关的数值字段使用默认振幅2/波长20/半径10。'},{'role':'user','content':query}],schema,session,max_tokens=1000)
    import jsonschema
    jsonschema.validate(spec,schema);spec['template']=mode
    return spec
