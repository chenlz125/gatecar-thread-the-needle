"""Recover only the dimensions from a separate licensed reference assembly. No supplier geometry goes in any release."""
from pathlib import Path
from zipfile import ZipFile
import hashlib,json,sys
work=Path(__file__).resolve().parents[1]
fromfile=work/'testout'/'gate-ref'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
if len(sys.argv)>1 and sys.argv[1]=='unpack':
    file=Path(sys.argv[2])
    fromfile.mkdir(parents=True,exist_ok=False)
    records={}
    with ZipFile(file) as z:
        for name in ('地脚.SLDPRT','线槽主体.SLDPRT','线槽转角连接件.SLDPRT','电磁导航门 装配体.SLDASM'):
            dest=fromfile/name
            dest.write_bytes(z.read('结构件3D文件/'+name))
            records[name]=sha(dest)
    (fromfile/'hash.json').write_text(json.dumps(records,ensure_ascii=False),'utf8')
    print('reference archive',file.name,sha(file))
    print(records)
else:
    sys.path.insert(0,str(work/'cadC'))
    from mesh import load,np
    records=json.loads((fromfile/'hash.json').read_text('utf8'))
    for name,h in records.items():assert sha(fromfile/name)==h
    meshes,meta=load(fromfile/'gate.glb')
    a={}
    for k,q in meshes.items():
        p=q[:,[0,2,1]]*[1,1,-1]
        a[k]=np.round([p.min(axis=0),p.max(axis=0),p.max(axis=0)-p.min(axis=0)],4).tolist()
        print(k,a[k])
    # Four sections normal to the long axis of the ground bridge.
    ramp=[]
    for name in ('地脚-1','地脚-2'):
        p=meshes[name][:,[0,2,1]]*[1,1,-1]
        p-=np.array([(p[:,0].max()+p[:,0].min())*.5,p[:,1].min(),0])
        if name.endswith('2'):p[:,2]=361.5-p[:,2]
        faces=p.reshape(-1,3,3);other=np.roll(faces,-1,axis=1)
        for j in (35,68,106,155):
            test=(faces[:,:,2]-j)*(other[:,:,2]-j)<0
            u,v=faces[test],other[test]
            pts=u+(v-u)*((j-u[:,2])/(v[:,2]-u[:,2]))[:,None]
            for sign in [-1,1]:
                q=pts[pts[:,0]*sign>0]
                x,h=abs(q[:,0]),q[:,1]
                run=x.max();top=h.max()
                flat=x[abs(h-top)<.001].max()
                edge=h[abs(x-run)<.001].max()
                ang=np.degrees(np.arctan2(top-edge,run-flat))
                assert abs(top-6)<.01 and abs(edge-1)<.01 and abs(flat-22.91)<.01 and abs(run-70.49)<.01
                ramp.append(dict(part=name,section=j,side=sign,run=round(float(run),5),top=round(float(top),5),edge=round(float(edge),5),flat=round(float(flat),5),slope_deg=round(float(ang),5)))
    print('ramp sections',len(ramp),ramp[0])
    out=dict(units='mm',ramp=ramp,reference=meta['file'],sha256=meta['source'],sw=meta['sw'],read_only=meta['readOnly'],occurrences=a)
    (work/'reports'/'geometry'/'gate-dims.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),'utf8')
