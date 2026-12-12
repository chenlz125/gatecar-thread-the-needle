"""Verify the SW motion using independent mesh transforms, closest triangle distances and XY hulls."""
from mesh import *
import math,ctypes,csv,sys,itertools
NATIVE=ctypes.CDLL(str(ROOT/'clearance.dll'))
p=ctypes.c_void_p
NATIVE.mesh_make.argtypes=[p,ctypes.c_int];NATIVE.mesh_make.restype=p
NATIVE.mesh_free.argtypes=[p];NATIVE.mesh_free.restype=None
NATIVE.mesh_gap.argtypes=[p,p,ctypes.c_double];NATIVE.mesh_gap.restype=ctypes.c_double
class Tree:
 def __init__(self,v):
  a=np.ascontiguousarray(v,dtype=np.float64)
  self.t=NATIVE.mesh_make(a.ctypes.data,len(a)//3)
 def __del__(self):NATIVE.mesh_free(self.t)
 def gap(self,b,maxdist=5):return NATIVE.mesh_gap(self.t,b.t,maxdist)
rad=math.pi/180
def rot(a):
 c,s=math.cos(rad*a),math.sin(rad*a)
 return np.array([[c,s,0.],[-s,c,0.],[0.,0.,1.]])
def pose(key,q,l,r):
 def revolve(x,y,a):
  pivot=np.array([x,y,0])
  return (q-pivot)@rot(a)+pivot
 if key in ('Horn','HornStud'):return revolve(88,0,l)
 for sign,side,a in [(1,'L',l),(-1,'R',r)]:
  if key in ['Knuckle'+side,'Stud'+side,'Stub'+side,'Front'+side]:return revolve(88,42*sign,a)
 v=np.array([-16.,-9.3,0])
 if key=='Push':return q+(v@rot(l)-v)
 if key=='Tie':
  A=np.array([88,42,0])+v@rot(l)
  B=np.array([88,-42,0])+(v*np.array([1,-1,1]))@rot(r)
  assert abs(np.linalg.norm(A-B)-65.4)<.0001
  return (q-np.array([72.,0,0]))@rot(math.degrees(math.atan2(B[0]-A[0],A[1]-B[1])))+(A+B)*.5
 return q
def roles():
 groups={k:0 for k in []}
 for i,s in enumerate(['L','R']):
  groups.update({k+s:i+1 for k in ['Knuckle','Stub','Stud','Front']})
 groups.update(dict(Horn=3,HornStud=3,Tie=4,Push=5))
 # Pairs joined by manufactured journals, concentric bearings, rigid attachments or axial seats.
 fits=[('Horn','Servo'),('Push','Horn'),('Push','HornStud'),('Push','StudL'),('Tie','StudL'),('Tie','StudR'),('HornStud','Servo')]
 for side in 'LR':
  fits += [('Knuckle'+side,'Pivot'+side),('Stub'+side,'Pivot'+side),('Tie','Knuckle'+side)]
 return groups,{tuple(sorted(pair)) for pair in fits}
def bounds(mesh):
 a=np.vstack([m.min(axis=0) for m in mesh.values()])
 b=np.vstack([m.max(axis=0) for m in mesh.values()])
 return a.min(axis=0),b.max(axis=0)
def check(glb,csvfile,outfile,inc=1):
 meshes,meta=load(glb)
 samples=list(csv.DictReader(open(csvfile,encoding='utf-8-sig')))[4:133]
 groups,fits=roles();clear={}
 fixed={k:Tree(v) for k,v in meshes.items() if k not in groups}
 pairs=[(a,b) for a,b in itertools.combinations(sorted(meshes),2) if groups.get(a,0)!=groups.get(b,0) and (a,b) not in fits]
 dims=[]
 for s in samples[::inc]:
  angle=float(s['command_inner_deg'])
  left=float(s['wheel_L']);right=float(s['wheel_R'])
  moved={k:pose(k,v,left,right) for k,v in meshes.items()}
  trees={**fixed,**{k:Tree(moved[k]) for k in groups}}
  for a,b in pairs:
   dist=trees[a].gap(trees[b],3.)
   if dist>=3:continue
   if (a,b) not in clear or dist<clear[(a,b)][0]:clear[a,b]=dist,angle
  u,v=bounds(moved);dims.append([angle,left,right,*u,*v,*(v-u)])
 data=np.array(dims)
 print(meta['configuration'],len(samples[::inc]),'poses, width/length max',data[:,-2].max(),data[:,-3].max(),'union',data[:,6:9].max(axis=0)-data[:,3:6].min(axis=0))
 with open(str(outfile)+'_envelope.csv','w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow('inner_deg,left_deg,right_deg,minX_mm,minY_mm,minZ_mm,maxX_mm,maxY_mm,maxZ_mm,length_mm,width_mm,height_mm'.split(','));w.writerows(np.round(data,6))
 with open(str(outfile)+'_gap.csv','w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow(['component_a','component_b','mesh_min_mm','inner_deg'])
  for k in sorted(clear,key=clear.get):
   distance,a=clear[k];w.writerow([*k,round(distance,6),a])
   if distance<1.2:print(k,round(distance,5),a)
if __name__=='__main__':
 key=sys.argv[1]
 check(ROOT/(key+'.glb'),ROOT/'views_NeedleMini'/('ANALOG_VIDEO' if 'ANALOG' in key else 'CCD_LINE').__add__('_scan.csv'),ROOT/key,int(sys.argv[2]) if len(sys.argv)>2 else 1)
