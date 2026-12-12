"""Needle SDK 1.0. Python 3, standard library only. SI units, time in seconds."""
import sys, struct
KINDS = ('','mag','camera','photo','tof','imu','sonar','encoder')
def exact(stream,n):
    b=stream.read(n)
    if len(b)!=n: raise EOFError('Incomplete input')
    return b

def frames(stream):
    while header:=stream.read(12):
        magic,tick,count=struct.unpack('<III',header)
        if magic!=0x31464d4e or count>32: raise ValueError('Frame header')
        ports={}
        for _ in range(count):
            k,ni,seq,flags,age,w,h,ns,st,dt,*lens=struct.unpack('<8I2d7I',exact(stream,76))
            if not 1<=k<len(KINDS) or ni>192 or ns>64 or sum(lens)>1000000: raise ValueError('Port length')
            key=exact(stream,ni).decode()
            status=exact(stream,ns).decode()
            d,q,a=lens[:3]
            raw=struct.unpack(f'<{d}d{q}i{a}d',exact(stream,8*d+4*q+8*a))
            image,tiny,rgb,wave=(exact(stream,n) for n in lens[3:])
            ports[key]=dict(kind=KINDS[k],seq=seq,valid=bool(flags&1),fresh=bool(flags&2),age_ms=age,
                width=w,height=h,status=status,sample_s=st,delivery_s=dt,data=raw[:d],
                quality=raw[d:d+q],aux=raw[d+q:],image=image,tiny=tiny,rgb=rgb,wave=wave)
        yield {'tick':tick,'time_s':tick*.005,'ports':ports}

def legacy_view(frame):
    """Compatible sign and 80x60 grayscale view. None identifies a line sensor or lost video."""
    p=frame['ports']
    def value(k,i=0):
        z=p.get(k)
        if z and z.get('kind')=='imu' and z.get('aux',())[:1] in ((2,),[2]):return 0
        return z['data'][i] if z and z['valid'] and len(z['data'])>i else 0
    def delta(k):
        z=p.get(k)
        return int(value(k,1)) if z and z.get('fresh') else 0
    eye=p.get('eye',{})
    gray=eye.get('tiny') if eye.get('valid') and len(eye.get('tiny',b''))==4800 else None
    return dict(dt_s=.005,time_s=frame['time_s'],adc_l=int(value('coilL')),adc_r=int(value('coilR')),
        wheel_l=delta('rearL'),wheel_r=delta('rearR'),gyro_z_deg_s=-value('imu',2),
        camera_gray=gray,frame_new=bool(gray and eye.get('fresh')))

def run(step):
    state={}
    for f in frames(sys.stdin.buffer):
        speed,steer,fan=step(f,state)
        sys.stdout.buffer.write(struct.pack('<II3d',0x31444d43,f['tick'],speed,steer,fan))
        sys.stdout.buffer.flush()
if __name__=='__main__':
    import runpy
    from pathlib import Path
    file=Path(sys.argv[1]).resolve(strict=True)
    sys.modules['needle']=sys.modules[__name__]
    sys.path.append(str(file.parent))
    code=runpy.run_path(str(file),run_name='needle_controller')
    run(code['step'])
