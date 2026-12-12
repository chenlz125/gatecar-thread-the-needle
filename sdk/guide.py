"""Three-gate corridor demo. The same integer logic is included for C and C++."""
def step(frame,state):
    p=frame['ports']
    if frame['tick']<16:
        return 0,0,.25
    def read(key,i=0,other=0):
        z=p.get(key)
        if z and z.get('kind')=='imu' and z.get('aux',())[:1] in ((2,),[2]):return other
        if z and z['valid'] and z['age_ms']<250 and len(z['data'])>i:
            return int(z['data'][i])
        return other
    eye=p.get('eye')
    speed=340 if eye and eye['valid'] else 165
    steer=0
    if eye and eye['valid']:
        w=eye['width']
        origin=(eye['height']//2)*w+w//2
        image=eye['image']
        span=w//14
        a=sum(v>=160 for v in image[origin-span:origin])
        b=sum(v>=160 for v in image[origin:origin+span])
        if (a+b)*4>span:
            steer=21000 if b>a else -21000
            speed=190
    left,right=read('coilL'),read('coilR')
    steer+=min(1700,max(-1700,2*(left-right)))-43*read('imu',2)
    nearest=9999
    z=p.get('tof')
    if z and z['valid']:
        n=z['width']
        for i,q in enumerate(z['quality']):
            if q==0 and (i//n)*2<n and abs(2*(i%n)+1-n)<=1:
                nearest=min(nearest,int(z['data'][i]))
    if nearest<210: speed-=50
    if min(read('echoL',other=9999),read('echoR',other=9999))<205: speed-=37
    if max(read('ir'+str(j)) for j in range(1,7))>750: speed-=60
    if read('rearL',3)+read('rearR',3)>48:speed-=30
    return max(0,speed)/1000,min(30000,max(-30000,steer))/1000,.50
