"""M-04. Bound the whole planar projection and check an explicit design allocation.
No observed manufacturing distributions are assumed. Uses source SW meshes and the nominal feature axes."""
from pathlib import Path
import csv,itertools,json,math
from mesh import *
OUT=ROOT.parent/'reports'/'geometry';OUT.mkdir(exist_ok=True,parents=True)
allowances=[
 ('外轮廓成形误差',.30,.30,'单边轮廓相对零件基准的最大偏差'),
 ('安装孔、轴心与支座定位',.50,.50,'安装后合成位置误差，含锁止后游隙'),
 ('转向止挡与前桥弹性偏移',.50,.50,'限位角超差不超过 0.5°，轮缘等效横移不大于 0.2 mm，余量给桥座'),
 ('轮毂和轴端外伸',.30,.50,'含端部紧固件，按外侧最大值'),
 ('胎径、侧鼓和径向跳动',.60,.60,'在预计最大轮荷下检验，按各方向的单边外伸'),
 ('插接件与护罩预留',1.20,1.20,'含热缩套及接头超出刚性占位的部分'),
 ('线束和软管摆幅',2.50,2.50,'扎紧后相对名义扫掠体的额外外伸，禁止压入轮组或连杆区'),
 ('三角化和数值余量',.10,.10,'含未采样的圆弧顶点，轮胎另用精确圆柱包络'),
]
def span(a,b,limit):
    # extrema of a*cos(t)+b*sin(t) over -limit<=t<=limit.
    ang=math.radians(limit);c=math.cos(ang);s=math.sin(ang)
    v=np.hypot(a,b)
    upper=np.where(np.abs(np.arctan2(b,a))<=ang,v,a*c+np.abs(b)*s)
    lower=np.where(np.abs(np.arctan2(-b,-a))<=ang,-v,a*c-np.abs(b)*s)
    return np.array([lower.min(),upper.max()])
def inplane(q,x,y):
    u,v=q[:,0]-x,q[:,1]-y
    return np.vstack((x+span(u,-v,32),y+span(v,u,32)))
def box(q):return np.stack([q.min(axis=0),q.max(axis=0)],axis=1).astype(float)
def bounds(k,q):
    m=box(q)
    side=1 if k.endswith('L') else -1
    x,y=88,42*side
    if k in ('FrontL','FrontR','RearL','RearR'):
        x=88 if k.startswith('Front') else 0
        radius=np.hypot(q[:,0]-x,q[:,2]-16).max()
        assert radius<=16.00003 and np.abs(q[:,1]-51*side).max()<=6.00002
        tire=np.array(list(itertools.product([x-16,x+16],[51*side-6,51*side+6],[0,32])))
        m=box(tire)
        if k.startswith('Front'):m[:2]=inplane(tire,x,y)
        return m,'整圆柱包络并绕主销转动' if x else '整圆柱包络'
    if k in ('KnuckleL','KnuckleR','StubL','StubR','StudL','StudR','Horn','HornStud'):
        m[:2]=inplane(q,x,0 if k.startswith('Horn') else y)
        return m,'绕固定轴转动'
    if k=='Push':
        m[:2]+=inplane(np.array([[-16,-9.3]]),0,0)+np.array([[16],[9.3]])
        return m,'相同臂长平行四边形平动'
    if k=='Tie':
        # Centerline joins the studs. A 5 mm wide rectangular envelope with 2.5 mm end extensions has a sqrt(2)*2.5 mm bound.
        a,b=[inplane(np.array([[72,32.7*i]]),88,42*i) for i in [1,-1]]
        radii=np.hypot(q[:,0]-72,np.maximum(np.abs(q[:,1])-32.7,0))
        assert radii.max()<=3.536,radii.max()
        m[:2]=np.stack([np.minimum(a[:,0],b[:,0])-3.536,np.maximum(a[:,1],b[:,1])+3.536],axis=1)
        return m,'两球心连线的 3.536 mm 外扩'
    if k in ('Cradle','LineCCD','Analog'):
        u,v=q[:,0]-89,q[:,2]-59
        m[0]=89+span(u,-v,5)
        m[2]=59+span(v,u,5)
        return m,'绕俯仰轴 ±5°'
    if k=='Intake':
        m[2]+=np.array([-.5,1])
        return m,'吸口升降 8.5 至 10 mm'
    if k=='Fan':
        r=np.hypot(q[:,0]-40,q[:,1]).max()
        m[:2]=np.array([[40-r,40+r],[-r,r]])
        return m,'涵道叶轮整周旋转'
    return m,'固定包络'
def table(name,header,rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(header.split(','));w.writerows(rows)
def calculate(kind):
    parts,meta=load(ROOT/(kind+'.glb'))
    rows=[];boxes=[]
    for k,q in parts.items():
        m,method=bounds(k,q)
        assert (m[:,0]<=q.min(axis=0)+.0001).all() and (m[:,1]>=q.max(axis=0)-.0001).all(),(k,m)
        boxes.append(m)
        rows.append([k,method,*np.round(m.ravel(),6)])
    a=np.array(boxes)
    lo=a[:,:,0].min(axis=0);hi=a[:,:,1].max(axis=0)
    perSide=np.sum([v[1:3] for v in allowances],axis=0)
    total=(hi-lo)[:2]+2*perSide
    amax=42+15*math.cos(math.radians(32))+16*math.sin(math.radians(32))
    assert abs(hi[1]-amax)<1e-6 and abs(lo[1]+amax)<1e-6
    assert len(rows)==68 and (total<150).all() and ((hi-lo)[:2]<=140).all()
    scan=np.genfromtxt(ROOT/(kind+'_envelope.csv'),delimiter=',',skip_header=1,encoding='utf-8-sig')
    assert len(scan)==129 and (np.abs(np.diff(scan[:,0]))<=.5).all()
    assert (scan[:,3:6]>=lo-.0001).all() and (scan[:,6:9]<=hi+.0001).all()
    table(kind+'-continuous.csv','实例,计算方法,X负界_mm,X正界_mm,Y负界_mm,Y正界_mm,Z负界_mm,Z正界_mm',rows)
    data=dict(count=len(rows),sweep_poses=len(scan),low_mm=lo.tolist(),high_mm=hi.tolist(),nominal_mm=(hi-lo).tolist(),
              max_instant_mm=scan[:,9:11].max(axis=0).tolist(),union_mm=(scan[:,6:8].max(axis=0)-scan[:,3:5].min(axis=0)).tolist(),
              per_side_allowance_mm=np.round(perSide,6).tolist(),allocated_mm=np.round(total,6).tolist(),remaining_mm=np.round(150-total,6).tolist(),
              physical_verification=False)
    print(kind,json.dumps(data))
    return data
if __name__=='__main__':
    table('allowances.csv','尺寸链,每端X_mm,每侧Y_mm,拟定分配依据',allowances)
    data={k:calculate(k) for k in ('CCD_LINE','ANALOG_VIDEO')}
    (OUT/'allowances.json').write_text(json.dumps(data,indent=2)+'\n','utf8')
