"""Real Unity end-to-end SDK tests with the three shipped binary/embedded languages."""
from world import *
import hashlib
from needle import legacy_view
out=report/'control'
out.mkdir(exist_ok=True)
def run():
    results=[]
    def log(kind,label,f,**fields):
        entry=dict(kind=kind,label=label,completed=f['race']['completed'],penalty=f['race']['penalty'],steps=f['tick'],t=f['t'],contacts=[e for e in f['events'] if e['type']=='contact'],**fields)
        print(kind,label,{k:v for k,v in entry.items() if k not in ('kind','label','contacts','digest')},flush=True)
        results.append(entry)
        (out/'summary.json').write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding='utf8')
    with Client(root/'testout'/'unity-controller') as w:
        for kind in configurations:
            traces=[]
            for lang in ['py','c','cpp']:
                c=preset(kind,'external')
                c['camera']['rgb']=kind=='ANALOG_VIDEO'
                w.load(c,True,lang)
                mark=time.perf_counter()
                f=w.ticks(3000)
                elapsed=time.perf_counter()-mark
                commands=[]
                for t,row in enumerate(w.telemetry()):
                    assert row['tick']==t
                    commands.append([round(row[k]*1000) for k in ('velocity_cmd_m_s','steer_cmd_deg','fan')])
                assert len(commands)==f['tick']+1
                assert w.last['decisions']==f['tick']
                digest=hashlib.sha256(json.dumps(commands,separators=(',',':')).encode()).hexdigest()
                traces.append(commands)
                log(kind,lang,f,digest=digest,decisions=w.last['decisions'],elapsed=round(elapsed,3),first_difference=next((k for k,(a,b) in enumerate(zip(commands,traces[0])) if a!=b),None))
                assert f['race']['completed']==3 and not f['race']['penalty']
                assert len(ports(f))==16 and len({s['kind'] for s in f['sensors']})==7
                if lang=='py':
                    compared=0;last=0;camera=0;imu=0;prev={}
                    for frame in w.samples():
                        p=frame['ports'];tick=frame['tick']
                        if tick==0:assert len(p)==16
                        for dev,v in p.items():
                            assert not set(v)&{'x','y','gate','position','yaw','target','penalty','car','distance_next','route','truth','map'}
                            if not v['fresh']:continue
                            assert v['seq']==prev.get(dev,0)+1,(dev,v['seq'])
                            prev[dev]=v['seq']
                            assert v['delivery_s']>=v['sample_s']-1e-9
                        old=legacy_view(frame)
                        for channel,alias in [('rearL','wheel_l'),('rearR','wheel_r')]:
                            v=p.get(channel)
                            if v and v['valid'] and v['fresh']:
                                assert old[alias]==int(v['data'][1])
                            else:assert old[alias]==0
                        assert old['dt_s']==.005
                        z=p.get('eye')
                        if z and z['fresh']:
                            assert z['seq']==last+1;last=z['seq']
                            assert len(z['image'])==z['height']*z['width']
                            if kind=='CCD_LINE':
                                assert old['camera_gray'] is None and z['height']==1 and z['width']==1500
                            else:
                                assert len(old['camera_gray'])==4800 and len(z['rgb'])==230400
                                assert old['frame_new']
                            camera+=1
                        v=p.get('imu')
                        if v and v['valid']:
                            assert old['gyro_z_deg_s']==-v['data'][2]
                            imu+=1
                        compared+=1
                    assert compared==f['tick']+1 and imu>1000 and camera>230 and len(prev)==16
                    print('signal continuity',kind,compared,'ticks',imu,'legacy gyro,',camera,'camera,',len(prev),'devices')
                    results[-1].update(legacy_gyro=imu,actual_samples=prev,legacy_eye=camera)
                    w.archive(out/(kind+'-python.nmr'))
                    print('wrote',kind,flush=True)
            assert traces[0]==traces[1]==traces[2]
            with (out/(kind+'-command.csv')).open('w',newline='') as sink:
                a=csv.writer(sink);a.writerow(['tick','py_mm_s','py_mdeg','py_fan1000','c_mm_s','c_mdeg','c_fan1000','cpp_mm_s','cpp_mdeg','cpp_fan1000'])
                for t,(u,v,z) in enumerate(zip(*traces)):a.writerow([t]+u+v+z)
            for seed in [11,20261212,735]:
                c=preset(kind,'demo');c['policy']['seed']=seed
                w.load(c,True)
                f=w.ticks(3000)
                log(kind,'seed-'+str(seed),f,gates=f['race']['passed'],finish=f['race']['finish'])
                assert f['race']['completed']==3 and not f['race']['penalty']
                w.archive(out/(kind+'-lane-'+str(seed)+'.nmr'))
            c=scene(preset(kind,'demo'),[],gates=[(1.26,1.5,0)])
            c['policy']['competition']=True
            w.load(c,True);f=w.ticks(2000)
            enc=[(z['id'],z['seq'],z['valid'],z['status']) for z in f['sensors'] if z['kind']=='encoder']
            log(kind,'without-encoders',f,encoders=enc)
            assert f['race']['completed']==1 and len(enc)==2 and not any(z[1] or z[2] for z in enc)
            w.archive(out/(kind+'-no-encoder.nmr'))
            changes=[]
            for enable in [True,False]:
                c=scene(preset(kind,'demo'),[column(.93,1.535)],gates=[(1.83,1.5,0)])
                next(z for z in c['devices'] if z['kind']=='camera')['enabled']=enable
                w.load(c,True);f=w.ticks(23)
                log(kind,'vision-'+str(enable),f,decision=f['drive'],seq=ports(f)['eye']['seq'])
                changes.append(f['drive'])
            assert abs(changes[1]['steer']-changes[0]['steer'])>10,changes
if __name__=='__main__':run()
