"""Compile explicitly named ASE solids and geometric edits, retaining review clauses."""
import re,copy
NUM=r'([+−-]?\d+(?:\.\d+)?)';NAME=r'([A-Za-z_][A-Za-z0-9_]*)'
def compile_geometry(query):
 if '使用 ASE' not in query or '创建名称为' not in query:return None
 fragments=[t.strip() for t in re.split(r'[。；;\n]+',query) if t.strip()]
 ops=[];req=[];current=None;shared=None;created={};reviews=[]
 def emit(i,op,target,params,name=None):
  o=dict(op=op,target=target,params=params)
  if name:o['name']=name
  ops.append(o);req.append(dict(kind='operation',source_index=i,quote=fragments[i],op=op,target=target,params=copy.deepcopy(params),origin='literal_parser'))
 for i,t in enumerate(fragments):
  m=re.search(r'使用 ASE (?:独立)?创建名称为\s*'+NAME+r'\s*的\s*(FCC|BCC|diamond)\s+([A-Z][a-z]?)\s*晶体，晶格常数\s*'+NUM+r'\s*Å，重复\s*(\d+)[×x](\d+)[×x](\d+)\s*个常规晶胞',t)
  if m:
   current=m[1];shared=None;created[current]=len(ops)
   emit(i,'ase_crystal','new',dict(element=m[3],lattice=m[2].lower(),a=float(m[4]),repeat=list(map(int,m.groups()[4:])),periodic=False),current);continue
  m=re.search(r'以\s*'+NAME+r'\s*自身包围盒中心为轴心，沿\s*([xyz])\s*方向挖出半径\s*'+NUM+r'\s*Å\s*的贯通圆柱孔',t)
  if m:emit(i,'crop_region',m[1],dict(shape='cylinder',keep='outside',axis=m[2],radius=float(m[3])));continue
  if '裁剪前的包围盒中心' in t and '同一中心' in t:
   if not current:return None
   shared=created[current];reviews.append(i);continue
  m=re.search(r'(保留|删除)半径\s*'+NUM+r'\s*Å\s*圆柱内部',t)
  if m:
   if shared is None:return None
   emit(i,'crop_region',current,dict(shape='cylinder',keep='inside' if m[1]=='保留' else 'outside',radius=float(m[2]),axis='z',center_from_step=shared));continue
  m=re.search(r'以\s*'+NAME+r'\s*自身包围盒中心为球心，仅保留半径\s*'+NUM+r'\s*Å',t)
  if m:emit(i,'crop_region',m[1],dict(shape='sphere',keep='inside',radius=float(m[2])));continue
  m=re.search(r'将\s*'+NAME+r'\s*放置在\s*'+NAME+r'\s*的\s*([+-])([xyz])\s*侧，实际原子表面间距为\s*'+NUM+r'\s*Å',t)
  if m:emit(i,'place_relative',m[1],dict(reference=m[2],axis=m[4],side=1 if m[3]=='+' else -1,gap=float(m[5])));continue
  m=re.search(r'仅将\s*'+NAME+r'\s*沿\s*([xyz])\s*轴平移\s*'+NUM+r'\s*Å',t)
  if m:
   v=[0.,0.,0.];v['xyz'.index(m[2])]=float(m[3].replace('−','-'));emit(i,'translate',m[1],dict(vector=v));continue
  if re.search(r'导出扩展 XYZ 和 LAMMPS atomic data',t):
   emit(i,'export','all',dict(format='xyz'));emit(i,'export','all',dict(format='lammps-data'));continue
  # Unknown active instructions fall back to the model; no silent partial workflow.
  if re.search(r'^(?:\d+\.\s*)?(?:请实际构建|所有长度|不做|按顺序|仅删除孔内|最终得到|保留|不得|最终必须|检查|不能|根据裁剪|报告|在显示|若支持|未指定|组件中心|发生错误|若接口)',t) or re.match(r'^[一二三四五六七八九十]+、',t):reviews.append(i);continue
  return None
 if not ops or not any(o['op']=='export' for o in ops):return None
 for i in reviews:req.append(dict(kind='review',source_index=i,quote=fragments[i],op='',target='',params={}))
 return dict(summary='根据明确几何指令编译；固定裁剪中心引用原始成功结构。',operations=ops),req,[]
