from pathlib import Path
import bpy as b, json, sys,math,bmesh
from mathutils import Vector
w=Path(__file__).resolve().parent
s=json.loads((w/'LY.spec.json').read_text(encoding='utf-8-sig'))
data=json.loads((w/'surface.json').read_text(encoding='utf-8'))
b.ops.wm.read_factory_settings(use_empty=True);sc=b.context.scene
sc.unit_settings.system='METRIC';sc.unit_settings.scale_length=.001
sc.render.engine='CYCLES';sc.cycles.samples=32;sc.cycles.use_denoising=True
try:
 cp=b.context.preferences.addons['cycles'].preferences;cp.compute_device_type='OPTIX';cp.get_devices()
 for dv in cp.devices:dv.use=dv.type=='OPTIX'
 if any(dv.use for dv in cp.devices):sc.cycles.device='GPU'
except:pass
sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Medium High Contrast'
sc.render.film_transparent=True
sc.world=b.data.worlds.new('Studio');sc.world.use_nodes=True
sc.world.node_tree.nodes['Background'].inputs[0].default_value=(.50,.56,.67,1);sc.world.node_tree.nodes['Background'].inputs[1].default_value=.46
def color(h):
 return tuple((int(h[i:i+2],16)/255)**2.2 for i in (0,2,4))+(1,)
mats={}
for key,v in s['palette'].items():
 m=b.data.materials.new(key);m.use_nodes=True
 bs=m.node_tree.nodes.get('Principled BSDF');bs.inputs['Base Color'].default_value=color(v)
 bs.inputs['Metallic'].default_value={'silver':.88,'pale':.52,'glass':.4,'matte':.56,'ivory':.15}.get(key,.15)
 bs.inputs['Roughness'].default_value={'glass':.14,'matte':.33,'silver':.24,'ivory':.28}.get(key,.23)
 if key in ['shine','cyan']:
  bs.inputs['Emission Color'].default_value=color(v);bs.inputs['Emission Strength'].default_value=3 if key=='shine' else 1.6
 mats[key]=m
pts=[]
for name,k,verts,tris in data:
 me=b.data.meshes.new(name);me.from_pydata(verts,[],tris);me.update();ob=b.data.objects.new(name,me);sc.collection.objects.link(ob);me.materials.append(mats[k])
 bm=bmesh.new();bm.from_mesh(me);bmesh.ops.remove_doubles(bm,verts=bm.verts,dist=.0001)
 for f in bm.faces:f.smooth=True
 for e in bm.edges:e.smooth=e.calc_face_angle(0)<.56
 bm.to_mesh(me);bm.free();me.update()
 mod=ob.modifiers.new('Highlights','WEIGHTED_NORMAL');mod.keep_sharp=True;mod.weight=35
 pts.extend(verts)
def aim(o,xyz=(0,0,14)):o.rotation_euler=(Vector(xyz)-o.location).to_track_quat('-Z','Y').to_euler()
def area(p,dims,power,rgb):
 b.ops.object.light_add(type='AREA',location=p);o=b.context.object;aim(o);o.data.shape='RECTANGLE';o.data.size=dims[0];o.data.size_y=dims[1];o.data.energy=power;o.data.color=rgb
area((-100,-145,230),(165,145),640000,(.93,.96,1))
area((182,45,143),(155,31),635000,(.68,.82,1))
area((-165,113,79),(180,50),530000,(.76,.84,1))
area((82,-219,40),(110,18),195000,(1,.94,.82))
b.ops.object.camera_add();cam=b.context.object;sc.camera=cam;cam.data.type='ORTHO';cam.data.clip_end=3000
sc.render.image_settings.file_format='PNG';sc.render.image_settings.color_mode='RGBA'
sc.render.resolution_percentage=100
for filename,p,width in [('shell',(202,-316,260),1560), ('front',(-110,-370,110),1280), ('top',(0,-.01,500),1280)]:
 cam.location=p;aim(cam);b.context.view_layer.update()
 mat=cam.matrix_world.inverted()
 corners=[mat@(ob.matrix_world@Vector(point)) for ob in sc.objects if ob.type=='MESH' for point in ob.bound_box]
 lo=[min(v[i] for v in corners) for i in range(2)];hi=[max(v[i] for v in corners) for i in range(2)]
 dx=hi[0]-lo[0];dy=hi[1]-lo[1]
 cam.location+=cam.rotation_euler.to_matrix()@Vector(((hi[0]+lo[0])/2,(hi[1]+lo[1])/2,0))
 cam.data.ortho_scale=dx*1.03
 sc.render.resolution_x=width;sc.render.resolution_y=round(width*dy/dx)
 sc.render.filepath=str(w/(filename+'.png'))
 b.ops.render.render(write_still=True)
