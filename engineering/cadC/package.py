"""Assemble an independently verified Pack and Go export. The source archive contains only distributable design files."""
from collections import Counter
from pathlib import Path
from itertools import product
import hashlib,csv,math,zipfile,json,shutil,sys
from mesh import load,np
from compose import ROOT,CAD,DEST,prepare,sha,dump
RELEASE=ROOT/'release'/'SWC'
OUT=ROOT.parent/'outputs'
EV=OUT/'验收证据'
BACK=ROOT/'testout'/(sys.argv[1] if len(sys.argv)>1 else 'SW-C-01')
def csvout(path,head,rows):
 with path.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow(head.split(','));w.writerows(rows)
def cast(o,v,soup):
 # Independent check on SW triangles. Skip the aperture plane itself within 0.02 mm.
 a=soup[:,0];e=soup[:,1]-a;f=soup[:,2]-a
 h=np.cross(v,f);det=np.sum(h*e,axis=1)
 ok=np.abs(det)>1e-13
 r=np.where(ok,1./np.where(ok,det,1.),0)
 s=o-a
 u=r*np.sum(s*h,axis=1)
 q=np.cross(s,e)
 b=r*(q@v)
 d=r*np.sum(q*f,axis=1)
 return np.any(ok&(u>=0)&(b>=0)&(u+b<=1)&(d>.02))
def verify(kind,config,meshes,meta):
 sl=kind=='CCD_LINE'
 assert len(meta['occurrences'])==len(meshes)==68
 mats={e['id']:np.array(e['matrix']).reshape(4,4) for e in meta['occurrences']}
 bind=json.loads((DEST/(kind+'.bindings.json')).read_text())['sensors']
 anchors={'LineCCD':(0,0,11.66),'Analog':(0,0,14.2),'ToF':(1.45,0,2.1),'IMU':(0,15,28.675)}
 rows=[]
 for dev in config['devices']:
  id=dev['id'];key=bind[id]['occurrence'];M=mats[key];tag=dev['kind']
  if tag=='encoder':local=(0,0,39.05)
  elif tag=='mag':local=(0,0,6)
  elif tag=='photo':local=(-16.78+7.2*(6-int(id[-1])),0,3.3)
  elif tag=='sonar':local=(0,0,7.4)
  else:local=anchors[key]
  point=(np.array(local)@M[:3,:3]+1000*M[3,:3])[[0,2,1]]*[1,-1,1]
  axis=M[0 if key=='IMU' else 2,:3][[0,2,1]]*[1,-1,1]
  error=np.linalg.norm(point-np.array(bind[id]['origin_mm']))
  angle=math.radians(dev['yaw'])
  angleError=math.degrees(math.acos(min(1,float(np.dot(axis,[math.cos(angle),math.sin(angle),0])))))
  rays=hits=0
  if tag in ('camera','photo','sonar','tof'):
   edge=math.tan(math.radians(dev['beam']/2))
   # Geometry behind the physical aperture cannot block its forward hemisphere.
   soup=np.vstack([m for m in meshes.values() if m[:,0].max()>point[0]+.01]).reshape(-1,3,3)
   v=np.linspace(-1,1,17)
   for du,dv in product(v,[0] if tag=='camera' and sl else v):
    if tag in ('photo','sonar') and du**2+dv**2>1:continue
    direction=np.array([1.,edge*du,edge*dv*(.75 if tag=='camera' else 1.)])
    rays+=1;hits+=int(cast(point,direction,soup))
  rows.append([id,tag,key,*np.round(point,7),*np.round(axis,7),round(error,7),round(angleError,7),rays,hits])
  assert error<1e-3 and angleError<1e-3,(id,error,angleError)
  assert not hits,('OCCLUDED',key,hits,rays)
 csvout(EV/(kind+'-传感器位姿与视锥.csv'),'通道,类型,组件,X_mm,Y_mm,Z_mm,轴X,轴Y,轴Z,位置误差_mm,角误差_deg,视场自遮挡采样数,遮挡数',rows)
 print(kind,len(rows),'mounts, sampled rays',sum(r[-2] for r in rows),'blocked',sum(r[-1] for r in rows))
 spec=config['car']
 assert all(abs(a-b)<1e-8 for a,b in zip([spec['mass'],spec['cg'],spec['cgy'],spec['cgz'],spec['ix'],spec['iy'],spec['iz']],[meta['massSI'][k]*(-1 if k==2 else 1) for k in [5,0,2,1,6,8,7]]))
def main():
 parts=json.loads((CAD/'assembly.json').read_text(encoding='utf-8-sig'))
 match={e['id']:e for e in parts['items']}
 data={p['id']:p for p in parts['parts']}
 step_index={}
 assert len(list(RELEASE.glob('*.SLDPRT')))==44
 for k,suffix in [('CCD_LINE','CCD'),('ANALOG_VIDEO','PAL')]:
  cfg=prepare(k)
  glb=BACK/(k+'.glb')
  meshes,metadata=load(glb)
  assert metadata['source']==sha(RELEASE/'NeedleMini.SLDASM')==cfg['car']['source']
  assert metadata['configuration']==k and metadata['massStatus']==0
  baseline,_=load(CAD/(k+'.glb'))
  assert set(baseline)==set(meshes)
  for name,m in baseline.items():
   assert np.allclose(m.min(axis=0),meshes[name].min(axis=0),atol=.001)
   assert np.allclose(m.max(axis=0),meshes[name].max(axis=0),atol=.001)
  verify(k,cfg,meshes,metadata)
  active=[[e['part'],e['id']] for e in parts['items'] if e.get('config') in [None,'',k]]
  assert len(active)==68 and set(key for part,key in active)==set(meshes)
  step_index[sha(CAD/(k+'.step'))]=dict(configuration=k,source=metadata['source'],massSI=metadata['massSI'],order=active)
  shutil.copyfile(glb,DEST/glb.name)
  shutil.copyfile(DEST/(k+'.bindings.json'),RELEASE/(k+'.bindings.json'))
  shutil.copyfile(CAD/(k+'.step'),RELEASE/('NeedleMini_'+k+'.step'))
  pdf='NeedleMini_'+suffix+'.pdf'
  shutil.copyfile(CAD/'model'/pdf,RELEASE/pdf)
  shutil.copyfile(CAD/'model'/pdf,EV/pdf)
  counts=Counter()
  occ=[]
  for e in metadata['occurrences']:
   pid=match[e['id']]['part']
   assert pid+'.SLDPRT'==e['part']
   counts[pid]+=1
   axis=np.array(e['matrix']).reshape(4,4)
   pos=1000*axis[-1,:3][[0,2,1]]*np.array([1,-1,1])
   occ.append([e['id'],e['name'],pid+'.SLDPRT',match[e['id']]['mode'],*np.round(pos,6),*np.round(axis[:3,:3].ravel(),7)])
  csvout(RELEASE/(k+'.instances.csv'),'绑定名,SW 实例,零件,组装方式,X向前_mm,Y向左_mm,Z向上_mm,Ux,Uy,Uz,Vx,Vy,Vz,Wx,Wy,Wz',occ)
  bom=[[pid+'.SLDPRT',data[pid]['label'],cnt,data[pid]['grams'],round(cnt*data[pid]['grams'],4),'设计估算，按零件等效密度分配'] for pid,cnt in sorted(counts.items())]
  total=sum(a[4] for a in bom)
  assert abs(total-1000*cfg['car']['mass'])<.001
  csvout(RELEASE/(k+'.BOM.csv'),'零件文件,说明,用量,单件估算_g,合计_g,物性来源',bom+[['总计',k,sum(counts.values()),'',round(total,3),'未经实物称重']])
 (ROOT/'plugin'/'studio'/'step-data.js').write_text('// Generated from the two checked SW exports. SHA-256 keys, no filename matching.\nexport const designs='+json.dumps(step_index,separators=(',',':'))+'\n',encoding='utf-8')
 dump(RELEASE/'component-map.json',json.loads((CAD/'views_NeedleMini'/'occurrences.json').read_text(encoding='utf-8-sig')))
 shutil.copyfile(RELEASE/'component-map.json',DEST/'component-map.json')
 shutil.copyfile(CAD/'views_NeedleMini'/'Adjustment.csv',RELEASE/'支架与吸口校核.csv')
 shutil.copyfile(CAD/'views_NeedleMini'/'Adjustment.csv',EV/'SW-支架与吸口校核.csv')
 shutil.copyfile(CAD/'SW说明.md',RELEASE/'使用说明.md')
 manifest={q.name:sha(q) for q in RELEASE.iterdir() if q.is_file() and not q.name.startswith('~') and q.name!='SHA256.txt'}
 (RELEASE/'SHA256.txt').write_text(''.join(val+'  '+key+'\n' for key,val in sorted(manifest.items())),encoding='utf-8')
 out=OUT/'NeedleMini_SW.zip'
 with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=7) as z:
  for name in sorted(list(manifest)+['SHA256.txt']):
   z.write(RELEASE/name,name)
 shutil.copyfile(out,ROOT/'plugin'/'models'/out.name)
 print('SW',out.stat().st_size,sha(out))
if __name__=='__main__':main()
