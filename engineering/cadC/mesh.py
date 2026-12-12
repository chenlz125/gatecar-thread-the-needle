"""Read the unindexed SI triangle meshes produced by the SW bridge. Return car-frame mm."""
from pathlib import Path
import struct,json
import numpy as np
ROOT=Path(__file__).resolve().parent
def load(path):
 data=Path(path).read_bytes()
 hdr=struct.unpack_from('<5I',data)
 assert hdr[:3]==(0x46546c67,2,len(data))
 js=json.loads(data[20:20+hdr[3]])
 base=28+hdr[3]
 assert struct.unpack_from('<I',data,base-4)[0]==0x004e4942
 meshes={}
 for node in js['nodes']:
  if 'mesh' not in node:continue
  name=node['name'];m=js['meshes'][node['mesh']]
  trans=np.array(node['matrix']).reshape(4,4)
  parts=[]
  for p in m['primitives']:
   a=js['accessors'][p['attributes']['POSITION']]
   v=js['bufferViews'][a['bufferView']]
   q=np.frombuffer(data,dtype='<f4',count=3*a['count'],offset=base+v['byteOffset']).reshape(-1,3)
   world=q@trans[:3,:3]+trans[3,:3]
   parts.append(world[:,[0,2,1]]*np.array([1000,-1000,1000]))
  meshes[name]=np.round(np.vstack(parts),5)
 return meshes,js['extras']
if __name__=='__main__':
 import sys
 meshes,meta=load(ROOT/(sys.argv[1]+'.glb'))
 print(len(meshes),'component occurrences,',sum(len(m)//3 for m in meshes.values()),'triangles')
 for k in ['Base','FrontL','RearR','Duct','Horn','Tie','Push','KnuckleL','SensorPCB','SonarL','LineCCD','Analog','IMU']:
  if k in meshes:
   m=meshes[k]
   print(k,m.min(axis=0).round(3),m.max(axis=0).round(3))
 q=np.vstack(list(meshes.values()))
 print('bounding box',q.min(axis=0),q.max(axis=0),'size',np.ptp(q,axis=0))
