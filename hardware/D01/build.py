"""由展陈外观规格生成 FreeCAD 原生 BRep、STEP 及光照渲染网格。"""
from pathlib import Path
import os,sys,json,math,hashlib,itertools
from PySide6.QtWidgets import QApplication
app=QApplication.instance() or QApplication([])
import FreeCAD as A, FreeCADGui as G, Part, Import
G.showMainWindow();G.getMainWindow().hide()
w=Path(__file__).resolve().parent
s=json.loads((w/'LY.spec.json').read_text(encoding='utf-8-sig'))
name=s['name']; col=s['palette']; V=A.Vector
doc=A.newDocument('LyExhibit');doc.Label=name
doc.CreatedBy='Lingyuan Project'
doc.LastModifiedBy='Lingyuan Project'
doc.Company='Lingyuan Project'
groups={}
for i,a in enumerate(['主体造型','饰面与识别条','顶部标志','侧饰与顶盖纹理']):
 g=doc.addObject('App::DocumentObjectGroup',f'Group{i}');g.Label=a;groups[i]=g
objs=[];material={}
def add(sh,gui,mat,group):
 assert sh.isValid() and sh.Volume>0 and len(sh.Solids)==1, (gui,sh.isValid(),len(sh.Solids))
 ob=doc.addObject('Part::Feature','LY%03d'%(len(objs)+1))
 ob.Label=gui;ob.Shape=sh;ob.addProperty('App::PropertyString','Appearance','Exhibit');ob.Appearance=mat
 ob.ViewObject.ShapeColor=tuple(int(col[mat][i:i+2],16)/255 for i in [0,2,4])
 ob.ViewObject.DisplayMode='Shaded';ob.ViewObject.Deviation=.11;ob.ViewObject.AngularDeflection=5
 groups[group].addObject(ob);objs.append(ob);material[ob.Name]=mat
 return ob
def rounded(a,b,z,h,r,rad,x=0,y=0):
 t=Part.makeBox(a,b,h,V(x-a/2,y-b/2,z))
 if r:
  t=t.makeFillet(r,[e for e in t.Edges if e.BoundBox.ZLength>h-.00001])
 if rad:t=t.makeFillet(rad,[e for e in t.Edges if e.BoundBox.ZLength<1e-6])
 return t
for a,b,z,h,r,rad,mat,txt in s['shape_layers']:
 add(rounded(a,b,z,h,r,rad),txt,mat,0)
def face(points,z,h):
 vs=[V(x,y,z) for x,y in points]
 return Part.Face(Part.makePolygon(vs+[vs[0]])).extrude(V(0,0,h))
def front(a,b,y,th,r,rad,x,z):
 t=rounded(a,b,0,th,r,rad,x,z);t.rotate(V(),V(1,0,0),90);t.translate(V(0,y,0));return t
add(front(87,3.5,-47.6,.28,1.65,.08,-6,14.8),'前侧深色嵌带','black',1)
add(front(81,1.45,-47.88,.20,.69,.06,-6,14.8),'冰蓝光饰','cyan',1)
add(front(76,.38,-48.08,.09,.175,.035,-6,14.94),'高光细带','shine',1)
for j in range(3):
 t=face([(0,0),(1.9,0),(3.7,3.35),(1.8,3.35)],0,.33)
 t.rotate(V(),V(1,0,0),90);t.translate(V(41+j*4.2,-47.6,13.25))
 add(t,'前侧斜纹 %02d'%(j+1),'red' if j==2 else 'silver',1)
for side in [-1,1]:
 for j in range(14):
  t=front(2.15,5.35,-69.6,.62,1.04,.23,-23.4+j*3.6,14.8)
  t.rotate(V(),V(0,0,1),90*side);add(t,'左右腰线纹理 %02d %02d'%(side+2,j+1),'matte',3)
# Each stroke is modeled as an individual, non-overlapping part.
scale=s['logo']['scaling']; z=s['logo']['baseline']
def xy(q):
 x,y=q;return ((x-104)*scale+s['logo']['offset'][0],(105-y)*scale+s['logo']['offset'][1])
for n,(pts,mat) in enumerate([([(69,59),(92,59),(70,134),(103,134),(96,155),(42,155)],'black'), ([(95,59),(119,59),(127,89),(150,59),(168,59),(132,115),(120,155),(99,155),(111,113)],'blue'), ([(138,134),(161,134),(149,155),(131,155)],'red')]):
 add(face([xy(p) for p in pts],z,.14),['凌渊 L','凌渊 Y','标志红色识别角'][n],mat,2)
vs=[xy(v) for v in [(104,13),(183,59),(183,151),(104,197),(25,151),(25,59)]]
for j,((x,y),(u,v)) in enumerate(zip(vs,vs[1:]+vs[:1])):
 add(Part.makeCylinder(9.1*scale,.15,V(x,y,z)),f'标志节点 {j+1}','blue' if j else 'red',2)
 a=math.atan2(v-y,u-x)
 t=rounded(math.hypot(u-x,v-y)-6.7,.92,z,.1,.44,0);t.rotate(V(),V(0,0,1),math.degrees(a));t.translate(V((x+u)/2,(y+v)/2,0))
 add(t,f'标志轮廓 {j+1}','blue',2)
for j in range(3):
 add(face([(40+j*4,29),(42+j*4,29),(45+j*4,34),(43+j*4,34)],z,.12),f'轴向识别纹 {j+1}','red' if j==2 else 'pale',3)
for j in range(8):
 t=rounded(14.5,.68,z,.17,.33,.06,-50,-30.5+1.7*j)
 add(t,f'顶面压纹 {j+1}','pale',3)
doc.recompute()
# Origin and all dimensions of the FreeCAD object and STEP are independently re-read.
pass
cad=w/(name+'.FCStd');step=w/(name+'.step')
doc.saveAs(str(cad));Import.export(objs,str(step))
# Do not publish workstation names or paths in an exchange header.
import re
body=step.read_bytes()
body,n=re.subn(rb"FILE_NAME\(.*?\);",b"FILE_NAME('LY-D01.step','2026-12-17T00:00:00',('Lingyuan'),('Lingyuan'),'Open CASCADE','FreeCAD','');",body,count=1,flags=re.S)
assert n==1
step.write_bytes(body)
count=len(objs)
A.closeDocument(doc.Name)
doc=A.openDocument(str(cad))
parts=[v for v in doc.Objects if hasattr(v,'Appearance') and hasattr(v,'Shape') and not v.Shape.isNull()]
print('PARTS',len(parts),count,flush=True); assert len(parts)==count and all(o.Shape.isValid() for o in parts)
shape=Part.makeCompound([o.Shape for o in parts])
def dim(sh):
 b=sh.optimalBoundingBox(False,False);return [round(a,5) for a in [b.XLength,b.YLength,b.ZLength]]
def ends(sh):
 b=sh.optimalBoundingBox(False,False);return [b.XMin,b.YMin,b.ZMin,b.XMax,b.YMax,b.ZMax]
read=Part.read(str(step))
assert read.isValid() and len(read.Solids)==count,(read.isValid(),len(read.Solids),count)
print('BOUNDS',ends(shape),ends(read),flush=True);assert max(abs(x-y) for x,y in zip(ends(shape),ends(read)))<.001
collisions=[]
for a,b in itertools.combinations(parts,2):
 ba,bb=a.Shape.BoundBox,b.Shape.BoundBox
 if all(min(getattr(ba,d+'Max'),getattr(bb,d+'Max'))-max(getattr(ba,d+'Min'),getattr(bb,d+'Min'))>1e-4 for d in 'XYZ'):
  vol=a.Shape.common(b.Shape).Volume
  if vol>1e-5:collisions.append([a.Name,b.Name,vol])
meshes=[]
for ob in parts:
 v,t=ob.Shape.tessellate(.06)
 meshes.append([ob.Label,ob.Appearance,[[i.x,i.y,i.z] for i in v],t])
(w/'surface.json').write_text(json.dumps(meshes,ensure_ascii=False),encoding='utf8')
r={'scope':s['scope'],'FCStd 部件数':len(parts),'STEP Solid 数':len(read.Solids),'FCStd XYZ mm':dim(shape),'STEP XYZ mm':dim(read),'体积重叠':collisions,'SHA256':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in [cad,step]}}
(w/'复开核查.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
print(r,flush=True)
A.closeDocument(doc.Name)
assert not collisions,collisions
os._exit(0)




