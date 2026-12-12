"""NeedleMini CAD dimension ledger in mm. Author-controlled nominal shapes, not supplier models."""
from pathlib import Path
from math import sin,cos,pi,hypot
import json,csv,sys
root=Path(__file__).parent
L=float(sys.argv[1]) if len(sys.argv)>1 else 88.0
assert 84<=L<=92
K,T=84,102
parts={}; items=[]
night='202B42';gray='637992';silver='B1BFC8';brass='DA9C42';red='EE6239';blue='1F62C3';turq='0E958E';black='242632';board='126960';white='F0F6F9';copper='C57D36'
def part(id,label,grams,color):
 global p
 assert id not in parts
 p=parts[id]=dict(id='NM_'+id,label=label,grams=grams,color=color,profiles=[])
def profile(name,z,h,*loops,color=None,merge=False):
 assert all(len(l)==3 or (len(l)%2==0 and len(l)>=6) for l in loops)
 p['profiles'].append(dict(title=name,z=z,h=h,loops=[[round(v,6) for v in l] for l in loops],color=color,merge=merge))
def rect(x,y,a,b,bevel=0):
 x1=x-a/2;x2=x+a/2;y1=y-b/2;y2=y+b/2;r=bevel
 if r<=0:return [x1,y1,x2,y1,x2,y2,x1,y2]
 return [x1+r,y1,x2-r,y1,x2,y1+r,x2,y2-r,x2-r,y2,x1+r,y2,x1,y2-r,x1,y1+r]
def ring(x,y,r,n,rad,a=0):
 return [[x+r*cos(a+i*2*pi/n),y+r*sin(a+i*2*pi/n),rad] for i in range(n)]
def box(name,x,y,a,b,z,h,color=None,bevel=0):profile(name,z,h,rect(x,y,a,b,bevel),color=color)
def cyl(name,x,y,r,z,h,color=None):profile(name,z,h,[x,y,r],color=color)
def row(name,x,y,n,dx,dy,w,d,z,h,c):profile(name,z,h,*[rect(x+i*dx,y+i*dy,w,d) for i in range(n)],color=c)
Z=[1,0,0,0,1,0,0,0,1]
def Y(s):return [1,0,0,0,0,-s,0,s,0]
X=[0,1,0,0,0,1,1,0,0]
def add(pid,id,x=0,y=0,z=0,axis=Z,mode='lock',parent='Base',config=None):
 assert pid in parts and not any(a['id']==id for a in items)
 items.append(dict(part='NM_'+pid,id=id,mode=mode,parent=parent,pose=axis+[x,y,z if pid in {"RearDrive","WheelEncoder","Wheel","Spindle"} else z+3],config=config))
def pair(pid,id,x,ay,z,ax=False):
 for sign,side in [(1,'L'),(-1,'R')]:add(pid,id+side,x,sign*ay,z,Y(sign) if ax else Z)
both=[(1,'L'),(-1,'R')]
# The narrow front portion keeps both tires free over full lock.
part('Floor','抬高底板 · 电机抱箍、风道和安装孔',22.8,night)
holes=[[40,0,13.3]]+[[x,s*y,1.1] for s,_ in both for x,y in [(-13,31),(15,31),(L-28,21),(L+14,21),(40,21)]]
profile('FloorBlank',6,2,[-20,-34,-15,-39,-8.2,-39,-8.2,-5.25,8.2,-5.25,8.2,-39,16,-39,29,-26,L+17,-26,L+22,-21,L+22,21,L+17,26,29,26,16,39,8.2,39,8.2,5.25,-8.2,5.25,-8.2,39,-15,39,-20,34],*holes)
# The deck sits 3 mm higher. The motors drop into U-slots and are retained at the gearbox flats.
for s,side in both:
 for d,sign in both: box('Clamp'+side+sign,8.75*d,32*s,1.5,7,8,13,gray)
 box('Saddle'+side,0,32*s,19,7,21,1.8,blue,.6)
add('Floor','Base',mode='anchor',parent=None)
part('Wheel','直径32 × 12 轮胎、轮毂与轴承',6.5,black)
# Recessed 6-port hub, separate annular tire and tread ribs with a 3.1 mm journal.
profile('Carcass',.2,11.6,[0,0,15.7],[0,0,10.7])
for j in range(3):profile('Grip_'+str(j),.3+4*j,3.4,[0,0,16],[0,0,15.7])
profile('HubDrum',.5,11,[0,0,10.7],[0,0,9.0],color=blue)
profile('HollowDisk',3,5,[0,0,9],[0,0,3.6],*ring(0,0,6.35,6,1.85),color=silver)
profile('Bearing',0,12,[0,0,3.6],[0,0,1.55],color=brass)
profile('DatumMark',11.5,.3,rect(0,9.8,1.5,1.1),color=white)
part('RearDrive','后桥微型减速电机及输出轴',23.0,gray)
cyl('Motor',0,0,8,7,20)
cyl('Cap',0,0,7.8,5.5,1.5,black)
profile('GearCase',27,10,rect(0,0,16,16,1.5),[0,0,1.55],color=brass)
profile('EncoderRegister',37,1.5,[0,0,5.5],[0,0,1.55],color=night)
cyl('OutputAxle',0,0,1.5,27,30,silver)
profile('Shoulder',43,2,[0,0,3.2],[0,0,1.5],color=silver)
part('WheelEncoder','后轴磁环与轮速编码板',1.4,board)
profile('HallBoard',38.5,1.1,rect(0,0,13,13,1),[0,0,1.7])
profile('EncoderMagnet',39.6,2,[0,0,4],[0,0,1.55],color=gray)
box('HallIC',0,5.3,4,2,39.6,1.2,black)
part('Kingpin','主销与轴向挡肩',1.95,silver)
cyl('Journal',0,0,1.5,10,30)
cyl('LowerSeat',0,0,2,9,1,brass)
cyl('Head',0,0,2.8,40,1.5,brass)
profile('KingpinSpacer',36,2,[0,0,2],[0,0,1.5],color=brass)
part('Spindle','转向节水平轮轴',1.2,silver)
cyl('Spindle',0,0,1.5,2,13)
profile('AxialSeat',2,1,[0,0,2.5],[0,0,1.5],color=brass)
for s,side in both:
 part('Upright'+side,side+' 转向节与梯形臂',3.1,blue)
 profile('LowerJournal',10,12,rect(0,0,6,4,.35),[0,0,1.55])
 loop=[-18.8,-10.3,-17.5,-12.1,-14.5,-12.1,3,-1.8,3,1.8,-2,1.8,-18.8,-7.6]
 profile('SteeringArm',22,3,[v if i%2==0 else s*v for i,v in enumerate(loop)],[0,0,1.55],[-16,-9.3*s,1.08],merge=True)
 profile('UpperJournal',25,11,[0,0,2.0],[0,0,1.55],merge=True)
part('Bridge','前桥上板与主销孔',5.7,night)
profile('BridgePlate',38,2,rect(0,0,12,94,2),[0,42,1.55],[0,-42,1.55],[0,19,1.1],[0,-19,1.1])
part('Servo','转向舵机与竖直轴',13,blue)
box('ServoHousing',4,0,23,12,8,13,bevel=1)
box('ServoCap',4,0,23,12,21,1,black,.8)
cyl('DriveHub',0,0,3.8,22,2,gray)
cyl('Shaft',0,0,1.5,24,6,silver)
profile('DriveShoulder',27,1.6,[0,0,2.7],[0,0,1.5],color=gray)
part('ServoCrank','舵机摇臂',1.6,red)
profile('Crank',28.6,1.4,[-18.8,-10.3,-17.5,-12.1,-14.5,-12.1,3,-1.8,3,2.2,-2,2.2,-18.8,-7.6],[0,0,1.55],[-16,-9.3,1.08])
part('Tie','前桥横拉杆 · 65.4 mm',2.4,red)
profile('MainTie',25,2,rect(0,0,5,70.4,1.1),[0,32.7,1.08],[0,-32.7,1.08])
part('Push','舵机推杆 · 42 mm',1.7,brass)
profile('Pushrod',30,2,rect(0,0,5,47,1.15),[0,21,1.08],[0,-21,1.08])
for name,lo,hi in [('TieStudL',22,32),('TieStudR',22,27),('CrankStud',28.6,32)]:
 part(name,'连杆销和挡圈',.45,silver)
 cyl('Stem',0,0,1,lo,hi-lo)
 cap=.3 if name=='CrankStud' else .75
 cyl('Bottom',0,0,1.75,lo-cap,cap,night)
 cyl('Top',0,0,1.75,hi,.75,night)
 if name=='TieStudL':profile('Spacer',27,3,[0,0,1.7],[0,0,1.01],color=silver)
for s,side in both:
 add('RearDrive','Drive'+side,0,0,16,Y(s))
 add('WheelEncoder','Encoder'+side,0,0,16,Y(s))
 add('Wheel','Rear'+side,0,45*s,16,Y(s),'wheel','Drive'+side)
add('Bridge','FrontBridge',L)
add('Servo','Servo',L)
for s,side in both:
 add('Kingpin','Pivot'+side,L,42*s,0)
 add('Upright'+side,'Knuckle'+side,L,42*s,0,Z,'pivot','Pivot'+side)
 add('Spindle','Stub'+side,L,42*s,16,Y(s),'lock','Knuckle'+side)
 add('Wheel','Front'+side,L,45*s,16,Y(s),'wheel','Stub'+side)
add('ServoCrank','Horn',L,0,0,Z,'horn','Servo')
add('Tie','Tie',L-16,0,0,Z,'tie','KnuckleL')
add('Push','Push',L-16,11.7,0,Z,'push','Horn')
for s,side in both:add('TieStud'+side,'Stud'+side,L-16,s*32.7,0,Z,'lock','Knuckle'+side)
add('CrankStud','HornStud',L-16,-9.3,0,Z,'lock','Horn')

def emit():
 assert abs(L-88)<.001 or 84<=L<=92
 (root/'assembly.json').write_text(json.dumps(dict(parts=list(parts.values()),items=items,product='NeedleMini'),ensure_ascii=False,indent=1),encoding='utf8')
 print('Parts',len(parts),'Components',len(items),'Nominal mass',round(sum(parts[row['part'][3:]]['grams'] for row in items if row['config']!='ANALOG_VIDEO'),2),'g')
# Fixed front gantry, axle supports and boards.
part('Post30','前桥铝隔柱 30',1.25,silver)
profile('Post',8,30,[0,0,2.4],[0,0,1.1])
part('FrontDeck','前置仪器台',3,night)
profile('InstrumentTable',38,2,rect(0,0,16,52,1.5),[0,21,1.1],[0,-21,1.1])
part('Bolt34','M2 贯穿紧固件 · 无螺纹简化',1.1,gray)
cyl('Body',0,0,.98,6,34)
cyl('Nut',0,0,1.8,4.7,1.3,brass)
profile('Head',40,1.15,[0,0,1.75],[.0,0,.72],color=gray)

# Bridge posts are seated on blank floor. Register their own M2 shanks into the plate bores.
pair('Post30','Tower',L+14,21,0)
pair('Post30','BridgePost',L,19,0)
add('FrontDeck','Instruments',L+14)
pair('Bolt34','TowerFastener',L+14,21,0)
part('Bolt32','前桥埋入式 M2 紧固件',.9,gray)
cyl('Body',0,0,.98,8,32)
profile('Head',40,1.15,[0,0,1.75],[0,0,.72],color=gray)
pair('Bolt32','BridgeFastener',L,19,0)
part('Duct','涵道和保护格栅 · 内置伸缩套',5.25,night)
profile('Socket',8,3.1,[0,0,14.4],[0,0,13.25])
profile('DuctWall',11.1,11.9,[0,0,14],[0,0,11.6])
profile('OuterFlange',23,1.4,[0,0,14.8],[0,0,11.6],color=blue)
cyl('MotorPod',0,0,4.1,11,12,gray)
for j in range(6):
 a=2*pi*j/6;u=cos(a);v=sin(a)
 def spoke(rr,ww):return [rr*u-ww*v,rr*v+ww*u]
 profile('Guard_'+str(j),24.4,1,spoke(3,-.75)+spoke(13,-.75)+spoke(13,.75)+spoke(3,.75),color=gray)
cyl('Cap',0,0,4.1,23,1.4,blue)
profile('GrilleOuter',25.4,.45,[0,0,10.2],[0,0,9.55],color=silver)
profile('GrilleInner',25.4,.45,[0,0,6.7],[0,0,6.1],color=silver)
part('Impeller','涵道叶轮 · 防护内',1.15,red)
profile('Hub',12,3,[0,0,4.6],[0,0,4.12])
for j in range(7):
 a=2*pi*j/7;u=cos(a);v=sin(a)
 def blade(x,y):return [x*u-y*v,x*v+y*u]
 profile('Vane_'+str(j),15,1.35,blade(4.25,-.45)+blade(10.25,-.4)+blade(10.4,2.2)+blade(9,3.1)+blade(4.25,.5))
add('Duct','Duct',40)
add('Impeller','Fan',40)
part('Intake','可调吸口 · 高度套筒与摩擦定位环',.68,blue)
profile('Sleeve',0,3.7,[0,0,13.1],[0,0,11.6])
profile('Seal',3.1,.55,[0,0,13.25],[0,0,13.1],color=black)
add('Intake','Intake',40,0,6,Z,'intake','Duct')
part('PowerRail','后舱支柱',1.7,silver)
profile('Post',8,34,[0,0,2.5],[0,0,1.1])
part('RailScrew','后舱 M2 锁紧件',1.2,gray)
cyl('Body',0,0,.97,6,37.6)
cyl('Nut',0,0,1.7,4.6,1.4,brass)
profile('Head',43.6,1.4,[0,0,1.95],[0,0,.8],color=brass)
for i,x in enumerate([-13,15]):
 pair('PowerRail','Post'+str(i),x,31,0)
 pair('RailScrew','Screw'+str(i),x,31,0)
railholes=[[x,s*31,1.1] for x in [-13,15] for s,_ in both]
part('PackTray','电池托板',2.8,gray)
profile('Tray',25,1.6,rect(1,0,38,70,3),*[[x,y,2.55] for x,y,r in railholes])
add('PackTray','Tray')
part('Battery','电池与端子 · 占位质量',39.5,blue)
box('Enclosure',1,0,36,54,26.6,13.4,bevel=1.5)
box('BandA',-10,0,3,52,40,.3,night)
box('BandB',11,0,3,52,40,.3,night)
box('Positive',20,8,2,3,32,3,red)
box('Negative',20,13,2,3,32,3,black)
add('Battery','Cell')
part('Controller','STC32G144K246 控制板 · 器件布置预估',9.8,board)
profile('FR4',42,1.6,rect(1,0,42,72,3),*railholes)
box('STC32G',1,0,14,14,43.6,1.6,black,1)
cyl('PinOne',-4,-5,.7,45.2,.1,white)
for s,side in both:
 row('PinsX'+side,-5.5,7.65*s,23,.59,0,.29,1.15,43.6,.38,silver)
 row('PinsY'+side,8.65*s+1,-6.5,23,0,.59,1.15,.29,43.6,.38,silver)
 row('Drivers'+side,-9,18*s,2,17,0,9,7,43.6,2.1,black)
 row('Bus'+side,-7,29*s,9,2.05,0,1.2,1.2,43.6,3,brass)
 row('Caps'+side,17,10*s,5,0,s*3.4,2,1.6,43.6,1,white)
box('Socket',-16.5,0,7,9,43.6,3,silver,.5)
box('IO',19,0,4,14,43.6,3,night)
add('Controller','Control')
part('IMUCarrier','惯性测量桥 · 六轴 IMU',3.2,board)
profile('BridgePCB',27,1.2,rect(0,0,12,49,1),[0,-21,1.05],[0,21,1.05],rect(0,0,7,20,1))
box('MEMS',0,15,4,4,28.2,.95,black)
row('Data',-3,-15,4,2,0,1.1,1.1,28.2,1.6,brass)
add('IMUCarrier','IMU',40)
part('IMUPost','惯性板支柱与紧固件',1.25,silver)
cyl('Support',0,0,2.2,8,19)
cyl('Lower',0,0,.98,6,2)
cyl('Upper',0,0,.98,27,1.2)
cyl('Head',0,0,1.75,28.2,1.1,brass)
pair('IMUPost','MP',40,21,0)
# Camera tower. X-axis oriented parts are sketched on local XY = car YZ.
part('SensingBoard','前置感知立板',3.4,board)
box('Board',0,0,49,30,0,1.5,bevel=1)
row('Contacts',-10,-12,11,2,0,1.3,1.3,1.5,.35,brass)
add('SensingBoard','SensorPCB',L+18.5,0,23,X)
part('Ultrasonic','超声波探头',2.35,silver)
cyl('Barrel',0,0,5,0,6.8)
profile('Rim',6.8,1.1,[0,0,5],[0,0,4.15],color=gray)
cyl('Diaphragm',0,0,4.12,6.8,.6,night)
profile('Vent',7.4,.1,[0,0,3.3],[0,0,3],color=gray)
for s,side in both:add('Ultrasonic','Sonar'+side,L+20,s*12,17,X)
part('ToF','多区 ToF · 接收窗与发射窗',.75,black)
box('Sensor',0,0,8,5,0,2,bevel=.5)
box('Rx',1.45,0,3,3,2,.1,turq,.3)
box('Tx',-2,0,1.8,2.4,2,.1,blue)
add('ToF','ToF',L+20,0,25.5,X)
part('Reflectance','六路光电发射接收阵列',1.8,black)
row('Optopairs',-18,0,6,7.2,0,5,4,0,2.4,night)
for t in range(6):
 cyl('Emitter'+str(t),-19.22+7.2*t,0,.94,2.4,.9,red)
 cyl('Detector'+str(t),-16.78+7.2*t,0,.94,2.4,.9,gray)
add('Reflectance','Photo',L+20,0,33,X)
part('MagneticBoard','正交线圈信号板',1.9,board)
profile('Pcb',40,1.2,rect(0,0,16,48,1),[0,-21,1.9],[0,21,1.9])
box('Amplifier',-5,0,3,6,41.2,1.25,black)
add('MagneticBoard','MagPCB',L+14)
part('Receiver','磁信号接收线圈',1.35,copper)
cyl('Core',0,0,2.5,0,12,gray)
profile('Winding',.75,10.5,[0,0,3.7],[0,0,2.5])
for j in range(2):profile('Ferrite'+str(j),j*11.25,.75,[0,0,3.95],[0,0,2.5],color=night)
for s,side in both:add('Receiver','Coil'+side,L+8,s*13,45.15,X)
add('Receiver','CoilQ',L+15,-6,45.15,Y(1))
# Tilt range -5..+5 degrees, transverse clamp pin, stop faces and replaceable contact pads.
# Pitch pivot (89,0,59) mm. Y(1) means sketch X -> world X and sketch Y -> world -Z.
part('VisionSeat','相机底座 · 俯仰双端限位柱与前桥定位脚',3.3,blue)
profile('Saddle',50.55,1.6,rect(0,0,20,46,1))
for s,side in both:
 box('Post'+side,-3,s*15,5,4,40,10.55,gray,.5)
 # contact with the rotating cradle at 5.00 deg, 0.004 mm nominal reserve
 cyl('Stop'+side,6*s,0,.8,52.15,1.243,brass)
add('VisionSeat','Saddle',L+1)
part('PitchCheek','相机支耳 · 厚 3 mm',.58,blue)
profile('Clevis',0,3,[-4,3.85,-4,-1.6,-2,-3.4,2,-3.4,4,-1.6,4,3.85],[0,0,1.07])
for s,side in both:add('PitchCheek','Cheek'+side,L+1,19.5*s,56,Y(s),'lock','Saddle') if s>0 else add('PitchCheek','Cheek'+side,L+1,-22.5,56,Y(1),'lock','Saddle')
part('PitchPin','相机横向夹紧轴 · 垫圈与无螺纹简化锁紧螺母',1.39,silver)
cyl('Pin',0,0,1,-22.5,45)
cyl('Cap',0,0,2.4,-24.2,1.7,gray)
profile('ClampNut',22.5,1.55,[0,0,2.4],[0,0,.78],color=brass)
for s,z in [('L',18),('R',-19.5)]:profile('Washer'+s,z,1.5,[0,0,1.68],[0,0,1.04],color=brass)
add('PitchPin','PitchPin',L+1,0,56,Y(1),'lock','Saddle')
part('Cradle','相机俯仰托架 · 两条可更换定位垫',2.5,gray)
profile('Cradle',-18,36,rect(0,.125,16,3.75,.4),[0,0,1.06],color=blue)
for s,side in both:box('Bond'+side,5*s,-1.875,3,.25,-11.5,23,black)
add('Cradle','Cradle',L+1,0,56,Y(1),'pitch','PitchPin')
for name,config,hf,bw in [('LineCCD','CCD_LINE',15,36),('Analog','ANALOG_VIDEO',19,26)]:
 part(name,'可替换视觉组件 · '+config,8.5 if name=='LineCCD' else 11.25,night)
 box('Enclosure',0,0,bw,hf,-8,13,night,1.6)
 box('Front',0,0,bw-2,hf-2,5,1.5,gray,.8)
 if name=='LineCCD':
  box('Shade',0,0,29,8,6.5,5,black,.8)
  box('Slit',0,0,25,1.25,11.5,.16,turq)
  row('Contacts',-11,0,12,2,0,1.0,1.3,-9,1,brass)
 else:
  cyl('LensBoss',0,0,7,6.5,4,black)
  cyl('LensBarrel',0,0,5.5,10.5,3,gray)
  profile('Ring',13.5,.9,[0,0,5.5],[0,0,4],color=brass)
  cyl('Optic',0,0,3.95,13.5,.7,turq)
  row('VideoPins',-7,0,8,2,0,1,1.2,-9,1.0,brass)
 add(name,name,L+1,0,58+hf/2,X,'lock','Cradle',config=config)
# Wire guides and separate low-voltage harness paths running on side of tray.
part('BusLoom','板间线束护套及两个定位支脚',1.55,gray)
box('Guide',0,0,L-24,2.2,35,1.8,red,.25)
box('RearBend',-(L-24)/2+1,0,2,2.2,36.8,6.8,black)
box('BridgeTab',(L-24)/2-1.5,0,3,2.2,36.8,1.2,black)
pair('BusLoom','Harness',(L-24)/2+22,23,0)
part('Clip','线束支承',1.35,gray)
cyl('Leg',0,0,1.8,8,26)
cyl('Key',0,0,1,6,2)
box('Pad',0,0,4,7,34,1,black,.5)
pair('Clip','WireClip',L-28,21,0)
# Route checked in the assembly after installation. No separate environment required.
emit()

