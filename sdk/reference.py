"""NeedleMini 3.2. Export synchronized reference and cylinder data from a paused recording."""
import csv, gzip, json, math, re, struct
from pathlib import Path

UNITS={'mag':'adc','camera':'gray8','imu':'deg/s','photo':'adc','tof':'mm','sonar':'mm','encoder':'pulse'}
STATUS=('ok','no_echo','blind','range','mixed','timeout','oblique','interference')

def posts(folder, out, cfg):
    ids=[p['id'] for p in cfg['map']['objects'] if p['type']=='cylinder']
    if not ids:raise ValueError('当前场地没有圆柱')
    w=csv.writer(out)
    w.writerow('tick,t_s,id,x_m,y_m,z_m,vx_m_s,vy_m_s,vz_m_s,tilt_deg,peak_tilt_deg,fallen,move_mm,peak_mm,wx_rad_s,wy_rad_s,wz_rad_s,qx,qy,qz,qw,charged'.split(','))
    n=0
    frame=struct.Struct('<i272x'+'8fi10fi'*len(ids))
    for path in sorted(folder.glob('*.poses.gz')):
        with gzip.open(path,'rb') as f:
            for row in frame.iter_unpack(f.read()):
                tick=row[0]
                for i,k in enumerate(ids):
                    x,y,u,v,wz,phase,peak,move,charged,z,vz,qx,qy,qz,qw,tilt,maximum,wx,wy,fallen=row[1+20*i:21+20*i]
                    w.writerow([tick,tick*.005,k,x,y,z,u,v,vz,tilt,maximum,fallen,move*1000,peak*1000,wx,wy,wz,qx,qy,qz,qw,charged])
                    n+=1
    return n

def reference(folder,out,cfg,opts,frames):
    session=opts.get('session','')
    scenario=opts.get('scenario','')
    split=opts.get('split')
    if split not in ('fit','verify') or not all(isinstance(x,str) and re.fullmatch(r'[\w][\w.-]{0,79}',x) for x in (session,scenario)):
        raise ValueError('请检查场次、工况和分组')
    writer=csv.writer(out)
    writer.writerow('session,source,config,split,t_s,channel,unit,value,status,latency_ms,scenario,span,resolution,value_y'.split(','))
    last={}
    count=0
    devices={d['id']:d for d in cfg['devices']}
    for path in sorted(folder.glob('*.samples.gz')):
        with gzip.open(path,'rb') as stream:
            for frame in frames(stream):
                for key,s in frame['ports'].items():
                    t=s['sample_s']
                    if s['status'] in ('waiting','disabled') or not math.isfinite(t) or t<0 or t<=last.get(key,-1):continue
                    last[key]=t
                    kind=s['kind']
                    values=s['data']
                    quality=s['quality']
                    def put(k,unit,i=0,pixel=None):
                        nonlocal count
                        status=s['status'] or 'invalid'
                        value=pixel if pixel is not None else values[i] if kind!='camera' and i<len(values) else None
                        if kind=='tof' and i<len(quality) and status in STATUS+('partial',):
                            status=STATUS[quality[i]] if 0<=quality[i]<len(STATUS) else 'invalid'
                        elif kind=='photo' and s['valid'] and len(values)>1:status='high' if values[1] else 'low'
                        elif kind=='imu' and i<len(quality) and quality[i]:status='saturated'
                        elif kind=='mag' and s['valid'] and scenario.split('-')[0] in ('center','left','right'):status=scenario.split('-')[0]
                        if value is None or not math.isfinite(value) or (not s['valid'] and status=='ok'):status='invalid'
                        if status not in ('ok','left','right','center','low','high'):value=''
                        writer.writerow([session,'sim',cfg['camera']['kind'],split,t,k,unit,value,status,round(max(0,s['delivery_s']-t)*1000,6),scenario,'','',''])
                        count+=1
                        if count>250000:raise ValueError('超过 25 万条，缩短录制或减少启用的通道')
                    if kind=='camera':
                        image=s['image']
                        put(key,'gray8',pixel=sum(image)/len(image) if image else None)
                    elif kind=='imu':
                        accel=devices[key].get('accelOnly',False)
                        if not accel:put(key,'deg/s',2)
                        if split=='verify':
                            axes=('ax','ay','az') if accel else ('gx','gy','gz','ax','ay','az')
                            for i,axis in enumerate(axes[:len(values)]):put(key+'.'+axis,'g' if axis[0]=='a' else 'deg/s',i)
                    elif kind=='tof' and split=='verify' and devices[key].get('zones',1)>1:
                        for i in range(devices[key]['zones']**2):put(key+'.zone'+str(i),'mm',i)
                    else:put(key,UNITS[kind])
    return count

def export(folder,dest,opts,frames):
    cfg=json.loads((folder/'config.json').read_text(encoding='utf-8-sig'))
    with Path(dest).open('w',newline='',encoding='utf-8-sig') as f:
        count=posts(folder,f,cfg) if opts['op']=='posts' else reference(folder,f,cfg,opts,frames)
        if not count:raise ValueError('未取得样本，请检查录制和已启用的通道')
