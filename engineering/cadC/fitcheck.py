"""Independent check of the pitch, duct stroke, moving groups and wiring.
Uses SW world meshes, mm. A mesh gap has no information about fit tolerances.
"""
from sweep import *
from package import cast,csvout,EV
from pathlib import Path
import os
focus=np.array([89.,0.,59.])
def tilt(a):
 c,s=math.cos(rad*a),math.sin(rad*a)
 return np.array([[c,0,s],[0,1,0],[-s,0,c]])
def fitcheck(kind):
 meshes,meta=load(ROOT/(kind+'.glb'))
 # All camera points rotate about the pitch pin. All inlet points translate vertically.
 active='LineCCD' if kind=='CCD_LINE' else 'Analog'
 occ={v['id']:v for v in meta['occurrences']}
 mp=np.asarray(occ[active]['matrix']).reshape(4,4)
 nose=11.66 if active=='LineCCD' else 14.2
 optical=(np.array([0.,0.,nose])@mp[:3,:3]+mp[3,:3]*1000)[[0,2,1]]*[1,-1,1]
 pivot=np.asarray(occ['PitchPin']['matrix']).reshape(4,4)[3,:3][[0,2,1]]*[1000,-1000,1000]
 assert np.linalg.norm(pivot-focus)<1e-4
 adjust=list(csv.DictReader((ROOT/'views_NeedleMini'/'Adjustment.csv').open(encoding='utf-8-sig')))
 fixed={k:Tree(m) for k,m in meshes.items() if k not in ['Intake','Cradle',active]}
 allGaps={}
 for k in ('Cradle',active,'Intake'):
  moving=meshes[k]
  opticalMover=k==active
  values=np.arange(85,101)*.1 if k=='Intake' else np.arange(-20,21)*.25
  for val in values:
   m=moving+np.array([0,0,val-9]) if k=='Intake' else (moving-focus)@tilt(val)+focus
   obj=Tree(m)
   for key,tr in fixed.items():
    dist=obj.gap(tr,5)
    if dist<5 and ((k,key) not in allGaps or allGaps[(k,key)][0]>dist):
     allGaps[(k,key)]=(dist,val)
 known={
 ('Cradle','Saddle'):'机械限位面',
 ('Cradle','PitchPin'):'横轴配合',
 ('Intake','Duct'):'伸缩套筒密封面',
 ('Intake','Base'):'吸口过孔'
 }
 rows=[]
 for pair,(gap,angle) in sorted(allGaps.items(),key=lambda x:x[1]):
  rows.append([*pair,round(gap,6),round(angle,3),'mm' if pair[0]=='Intake' else 'deg',known.get(pair,'独立运动')])
  if pair not in known and gap<1.-.0001:print('Check close pair',rows[-1])
 print(kind,'closest',rows[:8])
 csvout(EV/(kind+'-调节间隙.csv'),'活动件,对面组件,最小间隙_mm,最小时设定,设定单位,说明',rows)
 # Angle/height extremes against motion: vertical clearance suffices for disjoint levels.
 group=roles()[0]
 steeringHeight=max(meshes[k][:,2].max() for k in group.keys())
 movingX=min(meshes[k][:,0].min() for k in group.keys())
 full=np.vstack((meshes[active],meshes['Cradle']))
 hull=[]
 view=[]
 for a in np.arange(-5,5.001,.5):
  R=tilt(a)
  cam=(full-focus)@R+focus
  point=(optical-focus)@R+focus
  assert cam[:,2].min()-steeringHeight>=1
  origin=[r for r in adjust if r['mode']==kind and float(r['angle_deg'])==a and float(r['inlet_mm'])==9][0]
  delta=np.linalg.norm(point[[0,2]]-np.array([float(origin['optical_x_mm']),float(origin['optical_z_mm'])]))
  assert delta<=.001 and abs(float(origin['camera_deg'])-a)<.001
  # Test the CCD scanline or full PAL field at the physical pitch using the independent SW triangles.
  # Any obstruction must lie forward and above the ray bundle's lowest point in the car envelope.
  floor=point[2]-(116-point[0])*math.tan((5+35)*rad)
  candidates=[]
  for k,p in meshes.items():
   if k==active or k=='Cradle':p=(p-focus)@R+focus
   if p[:,0].max()>point[0]-.01 and p[:,2].max()>floor:candidates.append(p)
  x=np.linspace(-1,1,17);edge=math.tan(41*rad)
  blocked=total=0
  if candidates:
   soup=np.vstack(candidates).reshape(-1,3,3)
   soup=soup[(np.max(soup[:,:,0],axis=1)>point[0]-.01)&(np.max(soup[:,:,2],axis=1)>floor)]
  for i,j in itertools.product(x,[0] if active=='LineCCD' else x):
   ray=np.array([1.,i*edge,j*.75*edge])@R
   total+=1
   if candidates and cast(point,ray,soup):blocked+=1
  view.append([a,*np.round(point,6),round(delta,7),total,blocked,round(cam[:,2].max(),5)])
  assert not blocked,(kind,a,blocked)
  hull.append([a,*cam.min(axis=0),*cam.max(axis=0)])
 data=np.array(hull)
 print(kind,'pitch sweep min/max',data[:,1:4].min(axis=0),data[:,4:7].max(axis=0),'steering height',steeringHeight,'raw rays',sum(r[5] for r in view))
 csvout(EV/(kind+'-相机调节视场.csv'),'俯仰角_deg,X_mm,Y_mm,Z_mm,SW位置误差_mm,发射射线数,被遮挡数,总高_mm',view)
 # Independent analytic continuous bounds (tire rotation cannot break a radial bound).
 assert data[:,1].min()>-20 and data[:,4].max()<115.9 and np.max(np.abs(data[:,[2,5]]))<57
 # Steering components nearest the inlet. Derive an X separation independent of steering angle.
 r=math.hypot(16,9.3)
 minJoint=88-r
 assert minJoint-4-53.25>1
 assert 2*(42+math.hypot(16,15))<128 and 88+math.hypot(16,15)<115.9
def verify(kind):
 raw=list(csv.DictReader((ROOT/'views_NeedleMini'/(kind+'_scan.csv')).open(encoding='utf-8-sig')))
 assert len(raw)==137 and all(not int(r['interferences']) for r in raw)
 file=(ROOT/(kind+'_gap.csv'))
 gaps=list(csv.DictReader(file.open(encoding='utf-8-sig')))
 assert min(float(r['mesh_min_mm']) for r in gaps)>.9999
if __name__=='__main__':
 for k in ['CCD_LINE','ANALOG_VIDEO']:
  fitcheck(k);verify(k)

