"""Bind unambiguous typed quantities; semantic actions/objects remain model-owned."""
import re
NUM=r'([+−-]?\d+(?:\.\d+)?)'
def values(op,text):
 out={}
 def length(pattern,key):
  matches=list(re.finditer(pattern+NUM+r'\s*(Å|埃|nm)?',text,re.I))
  if len(matches)==1:
   m=matches[0];out[key]=float(m[1].replace('−','-'))*(10 if m[2]=='nm' else 1)
 if op in ('ase_crystal','atomsk_bulk','pmg_bulk'):
  length(r'晶格常数\s*(?:a\s*[=＝]\s*)?','a')
  m=re.search(r'(?:重复|扩胞)\s*(\d+)\s*[×xX*]\s*(\d+)\s*[×xX*]\s*(\d+)',text)
  if m:out['repeat']=[int(n) for n in m.groups()]
 if op=='ase_nanotube':
  length(r'(?:目标)?长度(?:为)?\s*','length');length(r'键长(?:为)?\s*','bond')
  m=re.search(r'手性(?:指数)?\s*[(（]\s*(\d+)\s*[,，]\s*(\d+)\s*[)）]',text)
  if m:out['chirality']=[int(n) for n in m.groups()]
 if op=='place_relative':length(r'(?:表面)?间距(?:为)?\s*','gap')
 if op=='rotate':
  m=re.search(r'旋转\s*'+NUM+r'\s*(?:°|度)',text)
  if m:out['angle']=float(m[1].replace('−','-'))
 if op=='translate':
  m=re.search(r'沿\s*([xyz])\s*(?:轴|方向)?\s*平移\s*'+NUM+r'\s*(Å|埃|nm)?',text,re.I)
  if m:
   vector=[0.,0.,0.];vector['xyz'.index(m[1].lower())]=float(m[2].replace('−','-'))*(10 if m[3]=='nm' else 1);out['vector']=vector
 return out
