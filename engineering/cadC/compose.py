"""Build the two SI configurations from the measured SW assembly outputs.
Requires only Python 3 standard library. Run after the SW validation sweep.
"""
import hashlib,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CAD=Path(__file__).resolve().parent;VIEWS=CAD/'views_NeedleMini'
DEST=ROOT/'plugin'/'models'/'NeedleMini'
DEST.mkdir(parents=True,exist_ok=True)
def dump(path,content):
 path.write_text(json.dumps(content,ensure_ascii=False,indent=1)+'\n',encoding='utf-8')
def sha(path):
 return hashlib.sha256(path.read_bytes()).hexdigest()
def road():
 return dict(name="三门直线 · 感知闭环",environment='open_field',width=4,height=3.2,
  objects=[dict(type='start',id='start',x=.38,y=1.6,angle=0)]+
    [dict(type='gate',id=f'gate-{n+1}',x=x,y=1.6,width=.36,height=.36,angle=0) for n,x in enumerate([1.24,2.25,3.26])]+
    [dict(type='cylinder',id='cylinder-1',x=1.71,y=2.13,radius=.1,height=.2,angle=0),
     dict(type='cylinder',id='cylinder-2',x=2.61,y=1.16,radius=.1,height=.2,angle=0),
     dict(type='grid',id='grid-1',x=1.75,y=1.6,length=.44,width=.35,pitch=.008,angle=0),
     dict(type='bump',id='bump-1',x=2.77,y=1.6,radius=.125,height=.015,angle=0)])
def prepare(kind):
 line=kind=='CCD_LINE'
 mass=json.loads((VIEWS/f'mass_{kind}.json').read_text(encoding='utf-8-sig'))
 car=dict(name='NeedleMini',source=sha(ROOT/'release'/'SWC'/'NeedleMini.SLDASM'),revision='C',mass=mass[5],ix=mass[6],iy=mass[8],iz=mass[7],
  cg=mass[0],cgy=-mass[2],cgz=mass[1],axle=.088,track=.102,k=.084,r=.016,tread=.012,xmin=-.020,xmax=.1159,width=.114,
  height=.076 if line else .080,rigTilt=0,deck=.009,clearance=.009,limit=32,arm=.016,toe=.0093)
 phy=dict(ampTurns=5,zeroDeg=0,leftGain=1,rightGain=1,rollRadius=0,mu=1.05,meshMu=.63,meshLeak=.84,fanN=1.35,fanTau=.11,servoRate=420,servoTau=.052,deadDeg=.45,
          motorTau=.082,vmax=1.8,torque=.017,rolling=.035,corner=4.2,postKg=.085,postMu=.37,bounce=.12,postDamp=1.0)
 cam=dict(kind=kind,shortLine=False,clockHz=1000000 if line else 27000000,driveHz=2000000 if line else 27000000,ppm=50,exposure=1,contrast=1,blur=1,distort=-.045,fov=82,rgb=False)
 policy=dict(legacy=False,training=True,competition=False,stopOnContact=False,seed=11,first=0,minSwitch=3,maxSwitch=7,blackout=.25,hold=.25,downMin=.5,downMax=2.5)
 cfg=dict(car=car,physics=phy,camera=cam,devices=[],policy=policy,light=1,mode='demo',maxSeconds=180,map=road())
 binds={}
 def add(name,k,part,xyz,dir,hz,delay,**kw):
  if k!='encoder': xyz=[xyz[0],xyz[1],round(xyz[2]+3,6)]
  x,y,z=[round(v*.001,8) for v in xyz]
  d=dict(id=name,kind=k,fault="ok",enabled=True,x=x,y=y,z=z,yaw=dir,pitch=0,roll=0,hz=hz,delayMs=delay,bias=0,noise=0,drift=0,gain=1,dropout=0,range=4,near=.025,beam=26,
         zones=8,threshold=1250,hysteresis=110,counts=512,air=343.2,accelG=16,walk=0,temp=25,tempCoeff=0,tau=.012,phaseMs=0,emitter=True,gyroOnly=False,rejectMixed=False,acousticGuard=True,side=0)
  if k=='encoder':d.update(decoder=0,ratio=1,missRate=0)
  if k=='mag':d.update(demod=False,phaseDeg=0)
  if k=='tof':d.update(dualReturn=False)
  if k=='imu':d.update(accelOnly=False,magnetometer=False,earthX=24,earthY=0,earthZ=-42,magLimit=1200,magNoise=.1,hardX=0,hardY=0,hardZ=0)
  d.update(kw);cfg['devices'].append(d)
  binds[name]=dict(occurrence=part,origin_mm=xyz,axis_deg=[dir,0,0])
 add('eye','camera','LineCCD' if line else 'Analog',[100.66,0,65.5] if line else [103.2,0,67.5],0,200 if line else 25,5 if line else 15,beam=82,range=8)
 for s,side in [(1,'L'),(-1,'R')]:
  add('coil'+side,'mag','Coil'+side,[102,13*s,45.15],0,200,5,noise=.18,near=0)
 add('coilQ','mag','CoilQ',[103,0,45.15],90,200,5,noise=.18,near=0)
 for j in range(6):
  add(f'ir{j+1}','photo','Photo',[111.3,round(19.22-7.2*j,3),33],0,100,5,beam=13,range=.45,near=.003,noise=1)
 add('tof','tof','ToF',[110.1,1.45,25.5],0,15,25,beam=45,near=.02,noise=1.25)
 add('imu','imu','IMU',[40,15,28.675],0,200,5,range=2000,noise=.021,near=0,walk=.0005)
 for s,side in [(1,'L'),(-1,'R')]:
  add('echo'+side,'sonar','Sonar'+side,[115.4,12*s,17],0,15,25,beam=22,near=.028,range=3.6,phaseMs=0 if s==1 else 33.333,noise=.4)
 for s,side in [(1,'L'),(-1,'R')]:
  add('rear'+side,'encoder','Encoder'+side,[0,39.05*s,16],90*s,200,0,side=0 if s==1 else 1,near=0)
 dump(DEST/f'{kind}.json',cfg)
 dump(DEST/f'{kind}.bindings.json',dict(configuration=kind,sha256=car['source'],swMass=mass,sensors=binds,wheels=['FrontL','FrontR','RearL','RearR'],coordinates='SI car frame, rear axle midpoint ground projection, x forward y left z up, SW=(x,z,-y)'))
 return cfg
if __name__=='__main__':
 for kind in ['CCD_LINE','ANALOG_VIDEO']:
  cfg=prepare(kind);print(kind, len(cfg['devices']),cfg['car']['mass'])

