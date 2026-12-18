import {checkRules} from './rules.js'
// Car coordinates in metres. The interface is forward X, left Y, up Z.
export const rad=Math.PI/180
export const clamp=(a,l,h)=>Math.min(h,Math.max(l,a))
export const finite=(a,l,h,label)=>{if(!Number.isFinite(a)||a<l||a>h)throw new Error(label+' 应在 '+l+' 到 '+h+' 之间');return a}
export function clockOK(hz,ppm=0){return Number.isFinite(hz)&&Number.isFinite(ppm)&&hz>0&&ppm>=0&&hz*(1+ppm*1e-6)<=30000000}
export const powerRange={vmax:[.2,8],fanN:[0,25]}
export function upgradePowerProfile(profile,stock){
 if(profile.powerVersion===1)return
 const {physics,calibration}=profile.cfg
 // Migrate only the paired original values. Imported and calibrated data remain authoritative.
 if(!calibration&&physics.vmax===1.8&&physics.fanN===1.35){
   physics.vmax=stock.physics.vmax
   physics.fanN=stock.physics.fanN
 }
 profile.powerVersion=1
}
export const palWidths=[80,160,320]
export const palSize=width=>width+' × '+(width*3/4)
export function validateCamera(c){
  if(c.kind==='ANALOG_VIDEO'&&c.palWidth!==undefined&&!palWidths.includes(c.palWidth))throw Error('PAL 输出请选择 80 × 60、160 × 120 或 320 × 240')
  finite(c.ppm,0,10000,'时钟公差')
  if(!clockOK(c.clockHz,c.ppm)||!clockOK(c.driveHz,c.ppm))throw new Error('计入正公差后，车端采集时钟不得超过 30 MHz')
  if(c.shortLine!=null&&typeof c.shortLine!=='boolean')throw Error('线阵接口开关格式错误')
  if(c.shortLine){
    const slow=c.clockHz*(1-c.ppm*1e-6)
    if(c.kind!=='CCD_LINE'||Math.abs(c.driveHz-c.clockHz)>.00001||slow<5000||c.clockHz*(1+c.ppm*1e-6)>8e6||129/slow+.00002>.005)throw Error('TSL1401 的 CLK、器件范围或 5 ms 采样窗不匹配')
  }else if(c.kind==='CCD_LINE'){
    if(Math.abs(c.driveHz-2*c.clockHz)>=.00001||c.clockHz*(1+c.ppm/1e6)>2e6||c.driveHz*(1+c.ppm/1e6)>4e6||1600/(c.clockHz*(1-c.ppm/1e6))>.005)throw new Error('CCD 读出率、主时钟或 5 ms 时间窗不匹配')
  }else if(c.kind!=='ANALOG_VIDEO'||c.clockHz!==27e6||c.driveHz!==27e6||c.ppm>50)throw new Error('PAL 预设使用 27 MHz 采样，参考时钟公差应不超过 50 ppm')
}
// Preset follows the operator across optical assemblies. Remember explicit off switches.
export function setCompetition(c,on){
 c.policy.competition=!!on
 if(on)c.policy.legacy=false
 for(const d of c.devices)if(d.kind==='encoder'){
   if(on){
     if(typeof d.beforeCompetition!=='boolean')d.beforeCompetition=d.enabled
     d.enabled=false
   }else if(typeof d.beforeCompetition==='boolean'){
     d.enabled=d.beforeCompetition
     delete d.beforeCompetition
   }
 }
 return c
}
export function validateConfig(c){
 if(!c||!c.camera||!c.policy||!c.map||!c.car||!c.physics||!Array.isArray(c.devices))throw new Error('车模数据不完整')
 c.camera.shortLine??=false
 if(c.camera.kind==='ANALOG_VIDEO'&&c.camera.palWidth===undefined)c.camera.palWidth=320
 validateCamera(c.camera)
 for(const k of ['competition','legacy','training','stopOnContact'])if(typeof c.policy[k]!=='boolean')throw Error('规则开关格式错误 '+k)
 if(c.policy.competition&&c.policy.legacy)throw Error('竞赛预设不能同时启用旧版判罚')
 if(c.devices.length>32||new Set(c.devices.map(x=>x.id)).size!==c.devices.length)throw new Error('设备 ID 重复或超过 32 个')
 if(c.devices.filter(d=>d.kind==='camera'&&d.enabled).length>2)throw Error('最多同时启用两套同类视觉探头')
 if(!c.devices.some(x=>x.kind==='camera'))throw new Error('找不到匹配视觉接口')
 for(const d of c.devices){
  d.acousticGuard??=true
  if(typeof d.id!=='string'||d.id==='__proto__'||!/^[a-zA-Z0-9_-]{1,48}$/.test(d.id)||!['mag','camera','photo','tof','imu','sonar','encoder'].includes(d.kind))throw new Error('设备 ID 或类别无效')
  for(const n of ['x','y','z','yaw','pitch','roll','hz','delayMs','gain','bias','noise'])if(!Number.isFinite(d[n]))throw new Error(d.id+' 的 '+n+' 缺失或格式错误')
  if(d.kind==='mag'){
   d.demod??=false;d.phaseDeg??=0
   if(typeof d.demod!=='boolean')throw Error('线圈相干检测开关无效')
   finite(d.phaseDeg,-360,360,'线圈相移 °')
  }
  if(d.kind==='imu'){
   d.accelOnly??=false;d.magnetometer??=false
   if([d.gyroOnly,d.accelOnly,d.magnetometer].some(x=>typeof x!=='boolean')||[d.gyroOnly,d.accelOnly,d.magnetometer].filter(Boolean).length>1)throw Error('请只选择一种惯性输出模式')
   for(const [k,v] of Object.entries({earthX:24,earthY:0,earthZ:-42,hardX:0,hardY:0,hardZ:0,magNoise:.1,magLimit:1200})){
    d[k]??=v;finite(d[k],k==='magNoise'?0:k==='magLimit'?1:-5000,k==='magNoise'?100:5000,k)
   }
  }
  if(d.kind==='encoder'){
   d.decoder??=0;d.ratio??=1;d.missRate??=0
   finite(d.decoder,0,3,'编码器模式');finite(d.ratio,.01,200,'传动比');finite(d.missRate,0,1,'漏计率')
   if(!Number.isInteger(d.decoder)||d.decoder===3&&d.counts<4)throw Error('磁编码需至少四个码位，模式须为整数')
  }
  if(d.kind==='tof'){
   d.dualReturn??=false
   if(typeof d.dualReturn!=='boolean'||typeof d.rejectMixed!=='boolean'||d.rejectMixed&&d.dualReturn)throw Error('双回波和剔除混合目标只能选一个')
  }
  if(d.kind==='tof'&&![1,4,8].includes(d.zones))throw new Error('ToF 支持单区、4×4 或 8×8')
  finite(d.hz,1,d.kind==='tof'?(d.zones===8?15:60):200,d.id+' 采样率')
  if(d.kind==='camera'&&d.hz!==(c.camera.kind==='CCD_LINE'?200:25))throw new Error('视觉采样率与相机配置不匹配')
  for(const [key,l,h] of [['x',-.5,.5],['y',-.5,.5],['z',-.5,.5],['yaw',-360,360],['pitch',-360,360],['roll',-360,360],['gain',.01,100],['delayMs',0,500],['dropout',0,1],['bias',-5000,5000],['noise',0,500],['drift',-100,100],['range',.02,10000],['near',0,d.range],['beam',1,150],['phaseMs',0,1000],['air',300,380],['tau',0,1],['walk',0,100],['temp',-50,130],['tempCoeff',-50,50],['accelG',1,100],['side',0,1],['threshold',0,4095],['hysteresis',0,4095],['counts',1,100000]])finite(d[key],l,h,d.id+' / '+key)
  if(!['ok','freeze','offline','drop','unlock','disabled','bias','noise','delay','lost_field'].includes(d.fault))throw Error('未知故障状态')
  for(const k of ['side','threshold','hysteresis','counts','zones'])if(!Number.isInteger(d[k]))throw Error(d.id+' / '+k+' 应为整数')
  if(typeof d.enabled!=='boolean')throw Error('启用状态缺失')
  if(d.beforeCompetition!==undefined&&(d.kind!=='encoder'||!c.policy.competition||typeof d.beforeCompetition!=='boolean'))throw Error('编码器状态无效')
  if(c.policy.competition&&d.kind==='encoder'){
    d.beforeCompetition??=d.enabled;d.enabled=false
  }
 }
 for(const [k,l,h] of [['exposure',.1,5],['contrast',.15,4],['blur',0,1],['distort',-.35,.35],['fov',25,135]])finite(c.camera[k],l,h,k)
 c.physics.ampTurns??=5;finite(c.physics.ampTurns,0,100,'门激励安匝数')
 c.physics.zeroDeg??=0;c.physics.leftGain??=1;c.physics.rightGain??=1;c.physics.rollRadius??=0
 if(c.physics.rollRadius!==0)finite(c.physics.rollRadius,.006,.065,'有效滚动半径 m')
 c.physics.driveAxle??='rear'
 if(!['rear','all'].includes(c.physics.driveAxle))throw Error('前轮转向只支持后驱或四驱')
 c.physics.postRoll??=.018
 for(const [k,l,h] of [['zeroDeg',-6,6],['leftGain',.5,1.5],['rightGain',.5,1.5],['mu',.05,3],['meshMu',.05,1.5],['meshLeak',0,1],['fanN',...powerRange.fanN],['fanTau',.005,2],['servoRate',10,1500],['servoTau',.005,1],['deadDeg',0,6],['motorTau',.005,2],['vmax',...powerRange.vmax],['torque',.001,.12],['rolling',0,.4],['corner',.2,20],['postKg',.01,2],['postMu',0,2],['bounce',0,.9],['postDamp',0,10],['postRoll',0,.3]])finite(c.physics[k],l,h,k)
 for(const [k,l,h] of [['minSwitch',.5,60],['maxSwitch',c.policy.minSwitch,120],['hold',0,1],['blackout',0,1],['downMin',.5,2.5],['downMax',c.policy.downMin,2.5],['seed',-2147483648,2147483647]])finite(c.policy[k],l,h,k)
 finite(c.light,.05,4,'环境照度');finite(c.maxSeconds,1,3600,'单次时长')
 const b=c.car
 finite(b.axle,.035,.25,'轴距');finite(b.track,.04,.26,'轮距');finite(b.k,.03,b.track,'主销间距')
 finite(b.limit,5,46,'内轮转角');finite(b.r,.006,.065,'半径');finite(b.arm,.003,.05,'转向臂');finite(b.toe,.0001,b.k*.35,'转向斜臂')
 finite(b.cg,.005,b.axle-.005,'纵向质心');finite(b.mass,.04,5,'质量')
 for(const n of ['ix','iy','iz'])finite(b[n],1e-6,.2,n)
 for(const n of ['cgy','cgz','height','width','xmax','xmin'])if(!Number.isFinite(b[n]))throw new Error('缺少车体参数 '+n)
 finite(b.cgy,-.025,.025,'横向质心');finite(b.cgz,.002,.15,'质心高度')
 finite(b.xmin,-.12,0,'车尾');finite(b.xmax,b.axle,.38,'车头');finite(b.clearance,0,.04,'底隙')
 if(b.revision==='C'){
  finite(b.rigTilt,-5,5,'支架俯仰角 °')
  if(!Number.isInteger(b.rigTilt*2)||b.deck!==.009)throw Error('默认车的支架步长为 0.5°，底板高度固定 9 mm')
  finite(b.clearance*1000,8.5,10,'吸口离地 mm')
 }
 finite(b.width,.035,.38,'静态宽');finite(b.height,.012,.5,'静态高');finite(b.tread,.002,.05,'胎宽')
 finite(c.map.width,2,4,'场宽');finite(c.map.height,2,4,'场高')
 if(typeof c.map.name!=='string'||!Array.isArray(c.map.objects)||c.map.objects.length>96)throw new Error('场地对象无效')
 if(c.map.objects.filter(v=>v.type==='start').length!==1||!c.map.objects.some(v=>v.type==='gate'))throw Error('需要一个起点和至少一扇门')
 if(new Set(c.map.objects.map(v=>v.id)).size!==c.map.objects.length)throw Error('场地编号重复')
 for(const v of c.map.objects){
  if(!['start','gate','cylinder','bump','grid'].includes(v.type))throw Error('仅接受穿针引线开放场地')
  finite(v.x,0,c.map.width,'物体 X');finite(v.y,0,c.map.height,'物体 Y');finite(v.angle,-360,360,'场地方向')
  if(v.type==='gate'){finite(v.width,.24,1.5,'门净宽');finite(v.height,.14,1,'门净高')}
  if(v.type==='grid'){finite(v.length,.05,4,'网格长度');finite(v.width,.05,4,'网格宽度');finite(v.pitch,.002,.05,'网距')}
  if(v.type==='cylinder'){finite(v.radius,.02,.3,'柱半径');finite(v.height,.03,.6,'柱高');finite(v.leanDeg??0,0,90,'圆柱初倾角')}
  if(v.type==='bump'){finite(v.radius,.035,.7,'丘半径');finite(v.height,.001,.09,'丘高')}
 }
 checkRules(c)
 return c
}
export function joint(b,s,a){
 const co=Math.cos(a),si=Math.sin(a)
 return [b.axle-b.arm*co+s*b.toe*si,b.k*.5*s-b.arm*si-s*b.toe*co]
}
export function solve(b,deg){
 const a=Math.abs(deg)*rad,A=joint(b,1,a)
 let lo=0,hi=a
 for(let j=0;j<36;j++){
  const mid=(lo+hi)/2,B=joint(b,-1,mid)
  if(Math.hypot(A[0]-B[0],A[1]-B[1])>b.k-2*b.toe)hi=mid
  else lo=mid
 }
 const B=joint(b,-1,hi)
 if(Math.abs(Math.hypot(A[0]-B[0],A[1]-B[1])-b.k+2*b.toe)>1e-6)throw new Error('转向梯形不能闭合，请检查连杆长度和内偏')
 return deg<0?[-hi,-a]:[a,hi]
}
export function planar(b,l,r){
 const A=joint(b,1,l),B=joint(b,-1,r)
 const id=(a=0,x=0,y=0)=>[a,x,y,0,0]
 return {
  l:id(l,b.axle,b.k/2),r:id(r,b.axle,-b.k/2),horn:id(l,b.axle,0),
  rod:[0,0,0,A[0]-b.axle+b.arm,A[1]-b.k/2+b.toe],
  tie:[Math.atan2(B[0]-A[0],A[1]-B[1]),b.axle-b.arm,0,(A[0]+B[0])/2-b.axle+b.arm,(A[1]+B[1])/2],
  fixed:id()
 }
}
export function hull(v){
 if(v.length<3)return v
 const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
 v.sort((a,b)=>a[0]-b[0]||a[1]-b[1])
 let lower=[],upper=[]
 function push(q,t){while(q.length>1&&cross(q[q.length-2],q[q.length-1],t)<=1e-14)q.pop();q.push(t)}
 for(let i=0;i<v.length;i++){push(lower,v[i]);push(upper,v[v.length-i-1])}
 lower.pop();upper.pop();return lower.concat(upper)
}
const classify=x=>Math.abs(x-.15)<.0000005?'临界':x>.15?'超限':'范围内'
export function sweep(b,parts,interval=.5){
 if(!parts.length)throw new Error('模型没有可测量的活动几何')
 const N=Math.ceil(b.limit/Math.min(1,interval)),all=[Infinity,Infinity,-Infinity,-Infinity],rows=[]
 let worst=-1,angle=0,part='',atZero
 for(let i=-N;i<=N;i++){
   const deg=i*b.limit/N,[l,r]=solve(b,deg),t=planar(b,l,r)
   const p=[Infinity,Infinity,-Infinity,-Infinity],names=['','','','']
   for(const k of parts){
     const [a,x,y,dx,dy]=t[k.role]||t.fixed,cs=Math.cos(a),sn=Math.sin(a)
     for(const v of k.hull){
      const u=(v[0]-x)*cs-(v[1]-y)*sn+x+dx,w=(v[0]-x)*sn+(v[1]-y)*cs+y+dy
      if(u<p[0]){p[0]=u;names[0]=k.name}if(w<p[1]){p[1]=w;names[1]=k.name}
      if(u>p[2]){p[2]=u;names[2]=k.name}if(w>p[3]){p[3]=w;names[3]=k.name}
     }
   }
   for(let j=0;j<4;j++)all[j]=j<2?Math.min(all[j],p[j]):Math.max(all[j],p[j])
   const length=p[2]-p[0],width=p[3]-p[1],size=Math.max(width,length)
   const row={deg,l:l/rad,r:r/rad,length,width,status:classify(size),limits:names}
   if(size>worst){worst=size;angle=deg;part=width>length?names[1]+' / '+names[3]:names[0]+' / '+names[2]}
   if(!i)atZero=row
   rows.push(row)
 }
 const widest=rows.reduce((a,b)=>a.width>=b.width?a:b)
 const L=all[2]-all[0],W=all[3]-all[1]
 return {rows,atZero,length:L,width:W,box:all,worst,part,angle,widest,status:classify(Math.max(L,W)),interval:b.limit/N}
}
export function transformPoint(v,t){
 const [a,x,y,dx,dy]=t,cs=Math.cos(a),sn=Math.sin(a)
 return [(v[0]-x)*cs-(v[1]-y)*sn+x+dx,(v[0]-x)*sn+(v[1]-y)*cs+y+dy]
}
export function fixCourse(map){
 const p=structuredClone(map)
 p.environment='open_field'
 for(const a of p.objects)a.angle??=0
 if(Array.isArray(p.gate_order)){
   const ordered=new Map(p.objects.filter(o=>o.type==='gate').map(o=>[o.id,o]))
   if(p.gate_order.length!==ordered.size||new Set(p.gate_order).size!==ordered.size||!p.gate_order.every(id=>ordered.has(id)))throw Error('场地门编号无效')
   let j=0
   p.objects=p.objects.map(t=>t.type==='gate'?ordered.get(p.gate_order[j++]):t)
 }
 return p
}
export function pushTrack(){
 return {environment:'open_field',name:'推柱与倒车',width:3.6,height:3,objects:[
  {id:'start',type:'start',x:.52,y:1.5,angle:0},
  {id:'gate-1',type:'gate',x:2.93,y:1.5,angle:0,width:.27,height:.27},
  {id:'cylinder-1',type:'cylinder',x:1.12,y:1.5,radius:.1,height:.2,angle:0},
  {id:'grid-1',type:'grid',x:1.95,y:1.5,length:.5,width:.33,pitch:.008,angle:0},
  {id:'bump-1',type:'bump',x:2.38,y:.84,radius:.125,height:.015,angle:0}
 ]}
}

export function toppleTrack(){
 return {environment:'open_field',name:'圆柱倾倒与滚动',width:4,height:3,objects:[
  {id:'start',type:'start',x:.5,y:1.5,angle:0},
  {id:'gate-1',type:'gate',x:3.4,y:1.5,angle:0,width:.27,height:.27},
  {id:'impact',type:'cylinder',x:1.17,y:1.5,radius:.025,height:.29,angle:0},
  {id:'lean',type:'cylinder',x:1.07,y:1.87,radius:.04,height:.26,angle:42,leanDeg:28},
  {id:'balance',type:'cylinder',x:1.07,y:1.13,radius:.04,height:.26,angle:-42,leanDeg:6}
 ]}
}
