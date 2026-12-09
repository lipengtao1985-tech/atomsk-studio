"""Compile fully specified Atomsk bulk clauses; leave unfamiliar clauses to planning."""
import re

def compile_fragment(text,index):
    from material_operations import MATERIALS
    if not re.search(r'使用\s*Atomsk\s*(?:创建|构建)',text,re.I):return None
    if re.search(r'不要|禁止|若|如果|旋转|平移|删除|裁剪|上方|下方',text):return None
    crystal=re.search(r'(?<![A-Za-z])(FCC|BCC|diamond)\s+([A-Z][a-z]?)\s*晶体',text,re.I)
    a=re.search(r'晶格常数\s*(\d+(?:\.\d+)?)\s*(Å|埃|nm|纳米)',text)
    repeat=re.search(r'重复\s*(\d+)\s*[×xX]\s*(\d+)\s*[×xX]\s*(\d+)\s*个常规晶胞',text)
    if not (crystal and a and repeat):return None
    element=crystal[2].capitalize()
    if element not in MATERIALS or MATERIALS[element][0]!=crystal[1].lower():return None
    return dict(kind='operation',source_index=index,op='atomsk_bulk',target='new',
                params=dict(material=element,a=float(a[1])*(10 if a[2] in ('nm','纳米') else 1),repeat=list(map(int,repeat.groups()))))

