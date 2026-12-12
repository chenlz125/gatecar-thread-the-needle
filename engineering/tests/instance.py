"""M-07: compare CAD centroidal tensor eigenvalues to the measured planar PhysX setup.
The car frame X/Y/Z is forward/left/up. SW and Unity use forward/up/right.
The planar solver intentionally keeps its free inertia axis vertical.
"""
from rig import *
import numpy as np
import hashlib
dest=report/'geometry'
def verify(w):
    details=[]
    for mode in configurations:
        data=plugin/'models'/'NeedleMini'
        blob=(data/(mode+'.glb')).read_bytes()
        gltf=json.loads(blob[20:20+struct.unpack_from('<I',blob,12)[0]])
        meta=gltf['extras']
        c=preset(mode)
        w.load(c)
        record=w.last['instance']
        with zipfile.ZipFile(data.parent/'NeedleMini_SW.zip') as z:
            sha=hashlib.sha256(z.read('NeedleMini.SLDASM')).hexdigest()
            bind=json.loads(z.read(mode+'.bindings.json'))
        assert sha==meta['source']==record['source']==bind['sha256']==c['car']['source']
        assert mode==meta['configuration']==record['configuration']==bind['configuration']
        m=bind['swMass']
        assert abs(m[5]-meta['massSI'][5])<1e-10
        sw=np.array([[m[6],m[9],m[10]],[m[9],m[7],m[11]],[m[10],m[11],m[8]]])
        mat=np.array([[1,0,0],[0,0,-1],[0,1,0]])
        car=mat@sw@mat.T
        target=np.linalg.eigvalsh(car)
        # Robustness: if the product signs use the opposite convention, also bound the deviation.
        other=np.linalg.eigvalsh(2*np.diag(np.diag(car))-car)
        actual=np.array([record[k] for k in ['ix','iy','iz']])
        mass=abs(record['mass']/m[5]-1)
        cg=mat@np.array(m[:3])
        offset=1000*np.linalg.norm(cg-[record[k] for k in ('cg','cgy','cgz')])
        inertia=np.abs(np.sort(actual)/target-1)
        info=dict(configuration=mode,hash=sha,engine=w.last['runner'],readback=record,
                  SW_cg=cg.tolist(),kg=m[5],SW_car_frame=car.tolist(),SW_principal=target.tolist(),
                  SW_alternate_product_sign=other.tolist(),inertia_relative_error=inertia.tolist(),
                  mass_relative_error=mass,cg_error_mm=offset,assumption='yaw-only, centroidal body-axis terms with a vertical free axis')
        print('readback',mode,mass,offset,inertia,record['wheels'],record['shapes'])
        assert record['shapes']==len(c['car']['pads'])+4 and record['wheels']==4
        assert mass<.01 and offset<1.0 and np.max(inertia)<.05 and np.max(abs(np.sort(actual)/other-1))<.05
        assert np.max(np.abs(actual/np.diag(car)-1))<1e-6
        details.append(info)
    (dest/'inertia.json').write_text(json.dumps(details,indent=2))
    cases=json.loads((dest/'poses.json').read_text())
    rows=[]
    for cfg in cases:
        mode=cfg['camera']['kind'];b=cfg['car']
        f=w.load(cfg)
        actual=w.last['instance']
        assert all(abs(actual[k]-b[k])<5e-8 for k in ['mass','cg','cgy','cgz','ix','iy','iz'])
        c=w.ticks(400,0,0,.7)['car']
        assert abs(c['gap']-b['clearance'])<1e-8 and abs(c['floorGap']-.0076)<1e-8
        rows.append(dict(configuration=mode,angle=b['rigTilt'],height=1000*b['clearance'],sha256=b['source'],mass=actual['mass'],cg=actual['cg'],cgy=actual['cgy'],cgz=actual['cgz'],
                 ix=actual['ix'],iy=actual['iy'],iz=actual['iz'],wheel_count=actual['wheels'],shapes=actual['shapes'],actual_height=1000*c['gap'],floor_mm=1000*c['floorGap'],down_N=c['suction']))
    for k in range(0,len(rows),3):
        a,b,c=rows[k:k+3]
        assert a['down_N']>b['down_N']>c['down_N']
    csv_file(dest/'instance.csv',rows)
    print('OK',len(rows),'combinations, moving inlet with fixed deck')
if __name__=='__main__':
 with Client(root/'testout'/'instance') as w:verify(w)

