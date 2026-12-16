"""Check contact and clearance against 200 Hz pose records, without calling the simulation's referee."""
from world import *
from math import cos,sin,hypot,pi,atan2
class State:
    def __init__(self,b):
        self.tick,*values=b
        (self.x,self.y,self.a,self.vx,self.vy,self.w,self.pitch,self.roll,_,_,self.z,_,_,_,_,self.speed,self.steer,self.fan,
         self.suction,self.cover,self.gap,self.floor,self.skid,self.dist,self.target,self.input,self.fan_cmd,self.contact)=values[:28]
        self.wheels=[values[i:i+10] for i in range(28,68,10)]
        self.posts=[values[i:i+20] for i in range(68,len(values),20)]
def poses(w,c):
    count=sum(x['type']=='cylinder' for x in c['map']['objects'])
    s=struct.Struct('<i27fi'+'9fi'*4+'8fi10fi'*count)
    for path in sorted(w._current().glob('*.poses.gz')):
        with gzip.open(path) as f:
            for row in s.iter_unpack(f.read()):yield State(row)
def shapes(body,q):
    aa=[w[3] for w in q.wheels]
    for pad in body['pads']:
        x,y=pad['x'],pad['y']
        p=pad['pivot'];ang=0
        if p:
            bx=body['axle'];by=.5*body['k']*p;ang=aa[0 if p>0 else 1]
            x,y=bx+(x-bx)*cos(ang)-(y-by)*sin(ang),by+(y-by)*cos(ang)+(x-bx)*sin(ang)
        yield x-body['cg'],y-body['cgy'],pad['z']-body['cgz'],ang,pad['l']*.5,pad['w']*.5,pad['h']*.5
    for i,ang in enumerate(aa):
        s=1 if i%2==0 else -1
        if i<2:x,y=body['axle']-s*(body['track']-body['k'])*.5*sin(ang),s*.5*(body['k']+(body['track']-body['k'])*cos(ang))
        else:x,y=0,s*body['track']*.5
        yield x-body['cg'],y-body['cgy'],body['r']-body['cgz'],ang,body['r'],body['tread']*.5,body['r']
def gapGate(q,body,gate):
    gx,gy,a=gate
    a=math.radians(a)
    along=(q.x-gx)*cos(a)+(q.y-gy)*sin(a)
    across=-(q.x-gx)*sin(a)+(q.y-gy)*cos(a)
    if abs(along)>.15:return None
    d=q.a-a
    # Body-to-gate orthonormal basis. Check all eight box vertices, including body tilt.
    A,B,C,S,T,U=cos(d),sin(d),cos(q.pitch),sin(q.pitch),cos(q.roll),sin(q.roll)
    ex=(C*A,C*B,S);ey=(-B*T-A*S*U,A*T-B*S*U,C*U);ez=(B*U-A*S*T,-A*U-B*S*T,C*T)
    left=right=ceil=math.inf
    for x,y,z,r,l,w,h in shapes(body,q):
        margin=[]
        for j,v in enumerate([along,across,q.z+body['cgz']]):
            center=v+ex[j]*x+ey[j]*y+ez[j]*z
            half=l*abs(ex[j]*cos(r)+ey[j]*sin(r))+w*abs(-ex[j]*sin(r)+ey[j]*cos(r))+h*abs(ez[j])
            margin.append((center,half))
        if abs(margin[0][0])>margin[0][1]+.032:continue
        half=.180
        left=min(left,half-margin[1][0]-margin[1][1])
        right=min(right,half+margin[1][0]-margin[1][1])
        ceil=min(ceil,.364-margin[2][0]-margin[2][1])
    return min(left,right),ceil
def pole(q,body,x,y,opening=.36):
    # Independent box-vs-box SAT, checking all three shoe levels, channel,
    # and all 19 vehicle volumes. The two contact fixtures put the gate at 0°.
    dx=q.x-x;dy=q.y-y
    if abs(dx)>.19 or abs(dy)>.19:return math.inf
    A,B,C,S,T,U=cos(q.a),sin(q.a),cos(q.pitch),sin(q.pitch),cos(q.roll),sin(q.roll)
    ex=(C*A,C*B,S);ey=(-B*T-A*S*U,A*T-B*S*U,C*U);ez=(B*U-A*S*T,-A*U-B*S*T,C*T)
    margin=math.inf
    for u,v,k,t,l,w,h in shapes(body,q):
        a,b=cos(t),sin(t)
        axes=tuple((a*i+b*j,-b*i+a*j,n) for i,j,n in zip(ex,ey,ez))
        X=dx+ex[0]*u+ey[0]*v+ez[0]*k
        Y=dy+ex[1]*u+ey[1]*v+ez[1]*k
        Z=q.z+body['cgz']+ex[2]*u+ey[2]*v+ez[2]*k
        # Fast reject against the union of all four boxes.
        ext=tuple(abs(i)*l+abs(j)*w+abs(n)*h for i,j,n in axes)
        early=max(abs(X)-ext[0]-.032,abs(Y)-ext[1]-.0095)
        if early>.001:margin=min(margin,early);continue
        R=tuple(zip(*axes))
        for rx,ry,low,high in [(.032,.0095,0,.012),(.024,.0095,.012,.025),(.018,.0095,.025,.051),(.012,.007,.051,opening+.004-.030)]:
            # In these two 0 degree fixtures the pole is on the lower Y side.
            Yp=Y-(.0025 if low==.051 else 0)
            z=Z-(low+high)*.5
            rz=(high-low)*.5
            gap=max(abs(X)-rx-ext[0],abs(Yp)-ry-ext[1],abs(z)-rz-ext[2])
            if gap<=.001:
                # vehicle normals and normalized cross products with reference axes
                for axis in R:
                    i,j,n=axis
                    for a0,b0,c0 in (axis,(0,n,-j),(-n,0,i),(j,-i,0)):
                        length=math.sqrt(a0*a0+b0*b0+c0*c0)
                        if length<1e-9:continue
                        sep=abs(a0*X+b0*Yp+c0*z)-abs(a0)*rx-abs(b0)*ry-abs(c0)*rz
                        for m,(a1,b1,c1) in zip((l,w,h),R):sep-=m*abs(a0*a1+b0*b1+c0*c1)
                        gap=max(gap,sep/length)
                    if gap>.001:break
            margin=min(margin,gap)
    return margin
def snapshot(path,w,cfg,r):
    d=dict(config=cfg['camera']['kind'],source=cfg['car']['source'],time=r['t'],ticks=r['tick'],race=r['race'],events=r['events'])
    path.with_suffix('.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),'utf8')
    w.archive(path.with_suffix('.nmr'))
def csv_file(path,rows):
    rows=list(rows)
    with path.open('w',encoding='utf8',newline='') as fp:
        writer=csv.DictWriter(fp,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

